import { $, esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { duracao, tempoRelativo } from "../nucleo/formato.js";

const filtros = {tudo: "Todas", atencao: "Exigem atenção", curso: "Em curso", fim: "Encerradas"};
const nomes = {aprovada: "Aprovada", corrigir: "Corrigir", bloqueada: "Bloqueada", invalida: "Resposta inválida", rodando: "Em curso", erro: "Falhou", ok: "Concluída", cancelada: "Cancelada"};
let filtro = "tudo";
let projeto;
let limite = 30;

export function grupo(e) {
  if (e.status === "rodando") return "curso";
  return ["erro", "pendente", "sem executor"].includes(e.status) ? "atencao" : "fim";
}

function evidencias(r) {
  if (!r) return "";
  const itens = r.achados.map(a => `<p><code>${esc(a.arquivo)}:${esc(a.linha)}</code> ${esc(a.problema)}</p>`);
  return `<details><summary>${esc(r.motivo)} · ${itens.length} apontamento(s)</summary>
    ${itens.join("") || "<p>Consulte o log para conferir a execução.</p>"}</details>`;
}

export function linha(e) {
  const r = e.tentativas?.slice().reverse().find(t => t.revisao)?.revisao;
  const status = ["pendente", "ok"].includes(e.status) && r ? r.decisao : e.status;
  return `<article class="sessao ${grupo(e)}">
    <button data-acao="ir-execucao" data-id="${esc(e.id)}">
      <span class="luz"></span>
      <span><b>${esc(e.titulo)}</b><small>${esc(e.agente || "Motor local")} · ${tempoRelativo(e.inicio)}${e.simulada ? " · Simulação" : ""}</small></span>
      <span class="tempo">${duracao(e.inicio, e.fim)}</span>
      <strong>${esc(nomes[status] || status)}</strong><span aria-hidden="true">↗</span>
    </button>${evidencias(r)}</article>`;
}

function vazio(total) {
  return total ? '<div class="vazio">Nenhuma execução neste filtro.</div>' :
    '<div class="vazio"><h3>Pronto para a primeira tarefa</h3><p>Escolha uma issue para iniciar o trabalho dos agentes.</p><br><button data-acao="aba" data-aba="issues">Ver issues →</button></div>';
}

function render() {
  if (projeto !== estado.atual) {
    projeto = estado.atual;
    filtro = "tudo";
    limite = 30;
  }
  const lista = estado.execucoes.filter(e => e.projeto === projeto).sort((a,b) => b.inicio - a.inicio);
  const contagem = {tudo: lista.length, curso: 0, atencao: 0, fim: 0};
  for (const e of lista) contagem[grupo(e)]++;
  const visiveis = filtro === "tudo" ? lista : lista.filter(e => grupo(e) === filtro);
  const alvo = $("#conteudo");
  const abertos = new Set([...alvo.querySelectorAll("details[open]")].map(d => d.previousElementSibling.dataset.id));
  const foco = alvo.contains(document.activeElement) ? document.activeElement.dataset : null;
  alvo.innerHTML = `<div class="central">
    <div class="cab-central"><div><h1>Operações</h1><p>Execuções recentes deste projeto</p></div>
    <button class="primario" data-acao="aba" data-aba="fluxo">Abrir fluxo ↗</button></div>
    <div class="contadores">${Object.entries(filtros).map(([key,label]) => `<button data-acao="filtrar-central" data-chave="${key}" aria-pressed="${key === filtro}"><span>${label}</span><b>${contagem[key]}</b></button>`).join("")}</div>
    <div class="fila">${visiveis.slice(0, limite).map(linha).join("") || vazio(lista.length)}</div>
    ${visiveis.length > limite ? '<button data-acao="mais-central">Mostrar mais</button>' : ""}</div>`;
  for (const d of alvo.querySelectorAll("details")) d.open = abertos.has(d.previousElementSibling.dataset.id);
  if (foco) [...alvo.querySelectorAll("button")].find(b => b.dataset.acao === foco.acao && b.dataset.chave === foco.chave && b.dataset.id === foco.id)?.focus({preventScroll:true});
}

export const ABA_CENTRAL = {id:"central", rotulo:"Central", render};
export const ACOES_CENTRAL = {
  "filtrar-central": d => { filtro = d.chave; limite = 30; render(); },
  "mais-central": () => { limite += 30; render(); },
};
