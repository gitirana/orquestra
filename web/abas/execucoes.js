import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, rodando } from "../nucleo/estado.js";
import { duracao, numero, tempoRelativo } from "../nucleo/formato.js";
import { aviso } from "../nucleo/aviso.js";
import { abaGithubAberta } from "../nucleo/github.js";
import { abrirExecucao, renderAbaAtual, renderLateral } from "../nucleo/navegacao.js";
import { carregarResumos, cartaoResumo, resumoDaExecucao } from "../componentes/resumo.js";

const MARGEM_ROLAGEM = 30;

export function resumoUso(uso) {
  if (!uso) return "";
  if (uso.entrada !== undefined) {
    const total = (uso.entrada || 0) + (uso.cache_lido || 0) + (uso.cache_criado || 0);
    return `${numero(total)} entrada · ${numero(uso.saida)} saída${uso.custo ? ` · US$ ${Number(uso.custo).toFixed(3)}` : ""}`;
  }
  return uso.prompt_caracteres ? `prompt de ${numero(uso.prompt_caracteres)} caracteres` : "";
}

const STATUS_EXECUCAO = {
  "sem confirmação": ["sem confirmação", "alerta"],
  pendente: ["revisão pendente", "alerta"],
  rodando: ["rodando", "info"],
  ok: ["concluída", "ok"],
  erro: ["falhou", "erro"],
  "sem executor": ["sem executor", "erro"],
  cancelada: ["cancelada", "alerta"],
};

export function seloStatus(status) {
  const [rotulo, classe] = STATUS_EXECUCAO[status] || [status, ""];
  return `<span class="selo status-exec ${classe}">${esc(rotulo)}</span>`;
}

function itemExecucao(e) {
  return `
    <button class="item-exec ${e.id === estado.aberta ? "aberta" : ""}" data-acao="abrir-execucao" data-id="${e.id}">
      <div class="item-exec-topo"><strong>${esc(e.titulo)}</strong>${seloStatus(e.status)}</div>
      <div class="meta"><span>${esc(e.agente)}</span><span>${duracao(e.inicio, e.fim)}</span><span>${tempoRelativo(e.inicio)}</span></div>
    </button>`;
}

const htmlListaExecucoes = () => estado.execucoes.map(itemExecucao).join("") || `<div class="vazio">Nenhuma execução ainda</div>`;

function atualizarListaExecucoes() {
  const lista = $(".lista-exec");
  if (!lista) return renderExecucoes();
  lista.innerHTML = htmlListaExecucoes();
}

function painelLog(aberta) {
  if (!aberta) return `<div class="vazio com-margem">Selecione uma execução para ver o log</div>`;
  return `
    <div class="log-topo">
      <div><strong>${esc(aberta.titulo)}</strong><div class="meta"><span>${esc(aberta.agente)}</span><span id="status-aberta">${esc(aberta.status)}</span><span id="uso-aberta">${esc(resumoUso(aberta.uso))}</span></div></div>
      ${aberta.status === "rodando" ? `<button class="mini perigo" data-acao="cancelar-execucao" data-id="${aberta.id}">Cancelar</button>` : ""}
    </div>
    ${resumoDaExecucao(aberta.id) ? cartaoResumo(resumoDaExecucao(aberta.id)) : ""}
    <pre id="log"></pre>`;
}

export function renderExecucoes() {
  const lista = estado.execucoes;
  const aberta = lista.find((e) => e.id === estado.aberta);
  $("#conteudo").innerHTML = `
    <div class="execucoes">
      <div class="lista-exec">${htmlListaExecucoes()}</div>
      <div class="log-painel">${painelLog(aberta)}</div>
    </div>`;
  if (aberta) {
    estado.cursor = 0;
    acompanharExecucao();
  }
}

async function acompanharExecucao() {
  const id = estado.aberta;
  const log = $("#log");
  if (!id || !log) return;
  const dados = await api(`/api/execucoes/${id}?desde=${estado.cursor}`);
  if (id !== estado.aberta || !$("#log")) return;
  const noFim = log.scrollTop + log.clientHeight >= log.scrollHeight - MARGEM_ROLAGEM;
  if (dados.linhas.length) log.textContent += (estado.cursor ? "\n" : "") + dados.linhas.join("\n");
  estado.cursor = dados.proximo;
  if (noFim) log.scrollTop = log.scrollHeight;
  $("#status-aberta").textContent = dados.status;
  $("#uso-aberta").textContent = resumoUso(dados.uso);
  const indice = estado.execucoes.findIndex((e) => e.id === id);
  if (indice >= 0 && estado.execucoes[indice].status !== dados.status) {
    estado.execucoes[indice] = { ...estado.execucoes[indice], ...dados, linhas: undefined };
    await carregarResumos(estado.atual).catch((erro) => aviso(`Resumo indisponível: ${erro.message}`, true));
    renderLateral();
    renderExecucoes();
  }
}

export async function acompanharRodando() {
  if (!estado.atual || document.hidden) return;
  const aberta = estado.execucoes.find((e) => e.id === estado.aberta);
  if (estado.aba === "execucoes" && aberta?.status === "rodando") await acompanharExecucao();
  if (!rodando().length) return;
  estado.execucoes = await api(`/api/execucoes?projeto=${estado.atual}`);
  renderLateral();
  if (estado.aba === "central" || (abaGithubAberta() && estado.github)) renderAbaAtual();
  if (estado.aba === "execucoes" && aberta?.status === "rodando" && !rodando().some((e) => e.id === estado.aberta)) renderExecucoes();
}

export const ABA_EXECUCOES = { id: "execucoes", rotulo: "Execuções", carregar: carregarResumos, render: renderExecucoes, atualizar: atualizarListaExecucoes };

export const ACOES_EXECUCOES = {
  "ir-execucao": (d) => abrirExecucao(d.id),
  "abrir-execucao": (d) => {
    estado.aberta = d.id;
    renderExecucoes();
  },
  "cancelar-execucao": async (d) => {
    await api(`/api/execucoes/${d.id}/cancelar`, { metodo: "POST" });
    aviso("Cancelando…");
  },
};
