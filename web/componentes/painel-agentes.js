import { $, esc, trocar } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { grupo, situacao } from "../nucleo/fila.js";
import { duracao, plural, tempoRelativo } from "../nucleo/formato.js";
import { nomeDaAcao, tituloDaExecucao, vozDaExecucao } from "../nucleo/vozes.js";
import { icone } from "./icones.js";

const CHAVE = "orquestra.painel-agentes";
const AMOSTRA_MINIMA = 3;
const RECENTES = 3;
const JANELA_RECENTES = 6 * 3600;

const CORES = {
  opus: ["#ff8a3c", "#ffb27d", "#2b1200"],
  claude: ["#ff8a3c", "#ffb27d", "#2b1200"],
  sonnet: ["#b3bcc4", "#dfe5ea", "#1a1d20"],
  haiku: ["#6ee7b7", "#b6f5db", "#0b2a1d"],
  codex: ["#4fd1c5", "#a6ece6", "#0b2a30"],
  agy: ["#c9b3ff", "#e3d7ff", "#241a40"],
  local: ["#8f9baa", "#c3cbd5", "#0b0d10"],
};

const PIXELS = {
  opus: [[4, 3, 8, 2, 1], [3, 5, 10, 7, 0], [5, 7, 2, 2, 2], [9, 7, 2, 2, 2], [4, 12, 2, 2, 0], [10, 12, 2, 2, 0]],
  sonnet: [[4, 4, 8, 8, 0], [6, 7, 1, 2, 2], [9, 7, 1, 2, 2], [2, 2, 3, 1, 1]],
  haiku: [[5, 5, 6, 6, 0], [6, 7, 1, 1, 2], [9, 7, 1, 1, 2], [7, 3, 2, 2, 1], [3, 9, 2, 2, 0], [11, 9, 2, 2, 0]],
  codex: [[3, 3, 10, 9, 0], [5, 6, 2, 2, 2], [9, 6, 2, 2, 2], [6, 9, 4, 1, 2], [7, 1, 2, 2, 0]],
  agy: [[3, 4, 10, 8, 0], [5, 6, 2, 2, 2], [9, 6, 2, 2, 2], [2, 7, 1, 3, 0], [13, 7, 1, 3, 0]],
  local: [[4, 4, 8, 8, 0], [6, 7, 1, 2, 2], [9, 7, 1, 2, 2], [6, 10, 4, 1, 1]],
};
PIXELS.claude = PIXELS.opus;

export function avatar(vozId) {
  const cores = CORES[vozId] || CORES.local;
  const pecas = (PIXELS[vozId] || PIXELS.local).map(([x, y, l, a, c]) => `<rect x="${x}" y="${y}" width="${l}" height="${a}" fill="${cores[c]}"/>`).join("");
  return `<svg class="avatar-agente" viewBox="0 0 16 16" shape-rendering="crispEdges" aria-hidden="true">${pecas}</svg>`;
}

function lerRecolhido() {
  try {
    return localStorage.getItem(CHAVE) === "1";
  } catch {
    return false;
  }
}

export function alternarPainelAgentes() {
  estado.painelRecolhido = !estado.painelRecolhido;
  if (typeof document !== "undefined" && document.body) document.body.classList.toggle("painel-recolhido", estado.painelRecolhido);
  try {
    localStorage.setItem(CHAVE, estado.painelRecolhido ? "1" : "0");
  } catch {
    return;
  }
  renderPainelAgentes();
}

export function mediana(valores) {
  if (!valores.length) return null;
  const ordenados = [...valores].sort((a, b) => a - b);
  const meio = Math.floor(ordenados.length / 2);
  return ordenados.length % 2 ? ordenados[meio] : (ordenados[meio - 1] + ordenados[meio]) / 2;
}

export function medianaDaAcao(execucoes, e) {
  if (!e.acao) return null;
  const amostra = execucoes
    .filter((o) => o.id !== e.id && o.acao === e.acao && o.status === "ok" && !o.simulada && o.fim > o.inicio)
    .map((o) => o.fim - o.inicio);
  return amostra.length >= AMOSTRA_MINIMA ? mediana(amostra) : null;
}

const agora = () => Date.now() / 1000;
const doProjeto = () => estado.execucoes.filter((e) => e.projeto === estado.atual);

function cartaoEmCurso(e, todas) {
  const voz = vozDaExecucao(e);
  const decorrido = agora() - e.inicio;
  const tipico = medianaDaAcao(todas, e);
  const barra = tipico ? `<div class="barra-agente" role="img" aria-label="Tempo decorrido frente ao típico"><i style="width:${Math.min(100, Math.round((decorrido / tipico) * 100))}%"></i></div>` : "";
  const meta = tipico ? `Típico ${duracao(0, tipico)}` : e.status === "na fila" ? "Na fila" : "";
  return `
    <button class="agente curso" data-acao="ir-execucao" data-id="${esc(e.id)}">
      ${avatar(voz.id)}
      <span class="agente-nome">${esc(voz.nome)}</span>
      <span class="agente-tempo">${duracao(e.inicio)}</span>
      <span class="agente-faz">${esc(tituloDaExecucao(e))}</span>
      <span class="agente-meta"><span>${esc(e.acao ? nomeDaAcao(e.acao) : "")}</span><span>${esc(meta)}</span></span>
      ${barra}
    </button>`;
}

function cartaoRecente(e) {
  const voz = vozDaExecucao(e);
  const s = situacao(e);
  return `
    <button class="agente recente ${s.grupo === "atencao" ? "espera" : ""}" data-acao="ir-execucao" data-id="${esc(e.id)}">
      ${avatar(voz.id)}
      <span class="agente-nome">${esc(voz.nome)}</span>
      <span class="agente-tempo">${tempoRelativo(e.fim || e.inicio)}</span>
      <span class="agente-faz">${esc(tituloDaExecucao(e))}</span>
      <span class="agente-meta"><span>${esc(s.rotulo)}</span></span>
    </button>`;
}

function faixaEspera(atencao) {
  const destaque = estado.orientacao?.projeto?.id === estado.atual ? estado.orientacao.destaque : null;
  const decide = destaque && ["risco", "decisao"].includes(destaque.prioridade);
  if (atencao.length) {
    const primeira = atencao[0];
    const titulo = atencao.length === 1 ? tituloDaExecucao(primeira) : `${atencao.length} tarefas esperam você`;
    return `<div class="faixa-espera"><div><strong>${esc(titulo)}</strong><span>${esc(situacao(primeira).rotulo)}</span></div><button data-acao="ir-execucao" data-id="${esc(primeira.id)}">Abrir</button></div>`;
  }
  if (decide) return `<div class="faixa-espera"><div><strong>${esc(destaque.acao || "Sua decisão")}</strong><span>${esc(destaque.titulo || "")}</span></div><button data-acao="aba" data-aba="central">Ver</button></div>`;
  return "";
}

function segmentos(atencao, curso, feitas) {
  const lista = [...feitas.map(() => "f"), ...curso.map(() => "c"), ...atencao.map(() => "e")].slice(-12);
  if (!lista.length) return "";
  return `<div class="segmentos" aria-hidden="true">${lista.map((c) => `<i class="${c}"></i>`).join("")}</div>`;
}

function classeDaEtapa(e) {
  const entrega = e.eixos?.entrega;
  if (["registrada", "verificada"].includes(entrega)) return "feita";
  if (["risco", "decisao"].includes(e.prioridade)) return "espera";
  if (e.eixos?.processo === "ativo") return "curso";
  if (e.bloqueada) return "bloqueada";
  return "";
}

function roteiro() {
  const o = estado.orientacao;
  if (!o?.etapas?.length || o.projeto?.id !== estado.atual) return "";
  const { entregues = 0, total = o.etapas.length } = o.andamento || {};
  const linhas = o.etapas.map((e) => `<li class="etapa-painel ${classeDaEtapa(e)}"><i aria-hidden="true"></i><span>${esc(e.titulo || e.nome)}</span><em>${esc(e.texto_situacao || "")}</em></li>`).join("");
  return `
    <section class="cartao-painel" aria-label="Roteiro">
      <header><h3>Roteiro</h3><small>${entregues} de ${plural(total, "etapa", "etapas")}</small></header>
      <ul>${linhas}</ul>
    </section>`;
}

function proximoPasso(atencao) {
  const d = estado.orientacao?.destaque;
  if (!d?.acao || atencao.length || estado.orientacao.projeto?.id !== estado.atual) return "";
  return `
    <section class="cartao-painel" aria-label="Próximo passo">
      <header><h3>Próximo passo</h3></header>
      <p class="passo"><strong>${esc(d.acao)}</strong>${d.texto ? `<span>${esc(d.texto)}</span>` : ""}</p>
    </section>`;
}

export function htmlPainelAgentes(execucoes = doProjeto()) {
  const ordenadas = [...execucoes].sort((a, b) => b.inicio - a.inicio);
  const curso = ordenadas.filter((e) => grupo(e) === "curso");
  const atencao = ordenadas.filter((e) => grupo(e) === "atencao");
  const limite = agora() - JANELA_RECENTES;
  const fim = ordenadas.filter((e) => grupo(e) === "fim" && !e.simulada && (e.fim || e.inicio) >= limite);
  const recentes = [...atencao, ...fim].slice(0, RECENTES);
  const resumo = [curso.length ? `${curso.length} em curso` : "", atencao.length ? `${atencao.length} ${atencao.length === 1 ? "espera" : "esperam"} você` : "", fim.length ? `${fim.length} feitas` : ""].filter(Boolean).join(" · ") || "Nenhum agente ativo";
  const lista = [...curso.map((e) => cartaoEmCurso(e, ordenadas)), ...recentes.map(cartaoRecente)].join("");
  return `
    <div class="painel-agentes-topo">
      <h2>Agentes</h2>
      <button type="button" class="so-icone" data-acao="alternar-painel-agentes" aria-label="Recolher painel de agentes" title="Recolher painel de agentes">${icone("fechar", 16)}</button>
    </div>
    ${faixaEspera(atencao)}
    <section class="cartao-painel" aria-label="Agentes">
      <header><h3>${esc(resumo)}</h3></header>
      ${segmentos(atencao, curso, fim)}
      ${lista || `<p class="vazio-painel">Nada rodando agora. Quando um agente começar, ele aparece aqui.</p>`}
    </section>
    ${proximoPasso(atencao)}
    ${roteiro()}`;
}

function htmlRecolhido(execucoes) {
  const curso = execucoes.filter((e) => grupo(e) === "curso").length;
  const atencao = execucoes.filter((e) => grupo(e) === "atencao").length;
  const selo = atencao ? `<span class="selo-painel espera">${atencao}</span>` : curso ? `<span class="selo-painel">${curso}</span>` : "";
  return `<button type="button" class="so-icone painel-aba" data-acao="alternar-painel-agentes" aria-label="Abrir painel de agentes" title="Abrir painel de agentes">${icone("agentes")}${selo}</button>`;
}

export function renderPainelAgentes() {
  const alvo = typeof document === "undefined" ? null : $("#painel-agentes");
  if (!alvo) return;
  const visivel = Boolean(estado.atual);
  alvo.hidden = !visivel;
  if (typeof document !== "undefined" && document.body) document.body.classList.toggle("sem-painel", !visivel);
  if (!visivel) return;
  const execucoes = doProjeto();
  trocar(alvo, estado.painelRecolhido ? htmlRecolhido(execucoes) : htmlPainelAgentes(execucoes));
}

export function iniciarPainelAgentes() {
  estado.painelRecolhido = lerRecolhido();
  if (typeof document !== "undefined" && document.body) document.body.classList.toggle("painel-recolhido", estado.painelRecolhido);
}

export const ACOES_PAINEL_AGENTES = {
  "alternar-painel-agentes": () => alternarPainelAgentes(),
};
