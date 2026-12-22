import { $, esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { duracao, normalizar, tempoRelativo } from "../nucleo/formato.js";

const filtros = {tudo: "Tudo", atencao: "Pendências", curso: "Em curso", fim: "Histórico"};
const nomes = {aprovada: "Aprovada", corrigir: "Corrigir", bloqueada: "Bloqueada", invalida: "Resposta inválida", rodando: "Em curso", erro: "Falhou", ok: "Concluída", cancelada: "Cancelada", "sem confirmação": "Sem confirmação", "sem executor": "Sem executor"};
const ordem = {atencao: 0, curso: 1, fim: 2};
let filtro = "tudo";
let busca = "";
let projeto;
let limite = 30;

export function grupo(e) {
  if (e.status === "rodando") return "curso";
  return ["erro", "pendente", "sem executor", "sem confirmação"].includes(e.status) ? "atencao" : "fim";
}

function revisao(e) {
  return e.tentativas?.slice().reverse().find(t => t.revisao)?.revisao;
}

function evidencias(r) {
  if (!r) return "";
  const itens = r.achados.map(a => `<p><code>${esc(a.arquivo)}:${esc(a.linha)}</code> ${esc(a.problema)}</p>`);
  if (!itens.length) return `<p class="motivo">${esc(r.motivo)}</p>`;
  return `<details><summary>${esc(r.motivo)}</summary>${itens.join("")}</details>`;
}

export function linha(e) {
  const r = revisao(e);
  const status = ["pendente", "ok"].includes(e.status) && r ? r.decisao : e.status;
  const numero = e.alvo?.numero;
  const tempo = e.status === "sem confirmação" ? "—" : duracao(e.inicio, e.fim);
  const aviso = e.status === "sem confirmação" ? '<p class="motivo">Verifique o processo antes de repetir a tarefa.</p>' : "";
  return `<article class="sessao ${grupo(e)}">
    <button data-acao="ir-execucao" data-id="${esc(e.id)}" title="Ver log">
      <span class="situacao">${esc(nomes[status] || status)}</span>
      <span class="assunto">${numero ? `<code>#${esc(numero)}</code> ` : ""}${esc(e.titulo)}${e.simulada ? " (simulação)" : ""}</span>
      <span class="executor">${esc(e.agente || "Motor local")}</span>
      <span class="tempo">${tempo}</span>
      <span class="quando">${tempoRelativo(e.inicio)}</span>
    </button>${aviso}${evidencias(r)}</article>`;
}

function vazio(total) {
  return total ? '<div class="vazio">Nenhuma execução encontrada. <button data-acao="limpar-central">Limpar filtros</button></div>' :
    '<div class="vazio"><h3>Escolha a primeira tarefa</h3><p>As execuções vão aparecer aqui assim que você iniciar uma issue.</p><button data-acao="aba" data-aba="issues">Ver issues</button></div>';
}

function corresponde(e) {
  if (!busca) return true;
  return normalizar([e.titulo, e.agente, e.acao, e.id, e.alvo?.numero ? "#" + e.alvo.numero : "", revisao(e)?.motivo].join(" ")).includes(normalizar(busca.trim()));
}

function render() {
  if (projeto !== estado.atual) {
    projeto = estado.atual;
    filtro = "tudo";
    busca = "";
    limite = 30;
  }
  const lista = estado.execucoes.filter(e => e.projeto === projeto);
  const encontrados = lista.filter(corresponde);
  const contagem = {tudo: encontrados.length, curso: 0, atencao: 0, fim: 0};
  for (const e of encontrados) contagem[grupo(e)]++;
  const visiveis = encontrados.filter(e => filtro === "tudo" || grupo(e) === filtro);
  visiveis.sort((a,b) => ordem[grupo(a)] - ordem[grupo(b)] || b.inicio - a.inicio);
  const alvo = $("#conteudo");
  const abertos = new Set([...alvo.querySelectorAll("details[open]")].map(d => d.previousElementSibling.dataset.id));
  const ativo = alvo.contains(document.activeElement) ? document.activeElement : null;
  const posicao = ativo?.selectionStart;
  const botoes = Object.entries(filtros).map(([key,label]) =>
    `<button data-acao="filtrar-central" data-chave="${key}" aria-pressed="${key === filtro}">${label} <span>${contagem[key]}</span></button>`);
  alvo.innerHTML = `<div class="central">
    <div class="cab-central"><h1>Fila de trabalho</h1>
      <button class="primario" data-acao="aba" data-aba="fluxo">Abrir fluxo</button></div>
    <div class="ferramentas-fila"><div class="filtros">${botoes.join("")}</div>
      <input type="search" id="busca-fila" aria-label="Buscar na fila" placeholder="Buscar tarefa, agente ou #issue" value="${esc(busca)}"></div>
    <div class="fila">${visiveis.length ? '<div class="colunas"><span>Estado</span><span>Tarefa</span><span>Executor</span><span>Duração</span><span>Início</span></div>' : ""}
      ${visiveis.slice(0, limite).map(linha).join("") || vazio(lista.length)}</div>
    ${visiveis.length > limite ? '<button data-acao="mais-central">Mostrar mais</button>' : ""}</div>`;
  for (const d of alvo.querySelectorAll("details")) d.open = abertos.has(d.previousElementSibling.dataset.id);
  if (ativo?.id === "busca-fila") {
    const campo = $("#busca-fila");
    campo.focus({preventScroll:true});
    campo.setSelectionRange(posicao, posicao);
  } else if (ativo) {
    const id = ativo.closest("article")?.querySelector("button").dataset.id;
    const foco = [...alvo.querySelectorAll("button,summary")].find(b =>
      b.tagName === ativo.tagName && b.dataset.acao === ativo.dataset.acao && b.dataset.chave === ativo.dataset.chave &&
      b.closest("article")?.querySelector("button").dataset.id === id);
    foco?.focus({preventScroll:true});
  }
}

export function buscarNaFila(evento) {
  if (evento.target.id !== "busca-fila" || evento.isComposing) return;
  busca = evento.target.value;
  limite = 30;
  render();
}

export const ABA_CENTRAL = {id:"central", rotulo:"Central", render};
export const ACOES_CENTRAL = {
  "filtrar-central": d => { filtro = d.chave; limite = 30; render(); },
  "limpar-central": () => { filtro = "tudo"; busca = ""; limite = 30; render(); },
  "mais-central": () => { limite += 30; render(); },
};
