import { api } from "./api.js";
import { $, $$ } from "./dom.js";
import { estado } from "./estado.js";
import { renderPaginaUsoGeral } from "../abas/uso.js";
import { atualizarAbaAtual, renderLateral } from "./navegacao.js";

const INTERVALO_ATUALIZACAO = 5000;
const CAMPOS_EDITAVEIS = "input, textarea, select, [contenteditable]";

const FONTES = [
  { chave: "execucoes", caminho: (id) => `/api/execucoes?projeto=${id}`, ativa: () => true },
  { chave: "github", caminho: (id) => `/api/projetos/${id}/github`, ativa: () => estado.github },
  { chave: "cerebro", caminho: (id) => `/api/projetos/${id}/cerebro`, ativa: () => estado.cerebro },
  { chave: "fluxo", caminho: (id) => `/api/projetos/${id}/fluxo`, ativa: () => estado.fluxo },
  { chave: "orientacao", caminho: (id) => `/api/projetos/${id}/orientacao?alvo=${encodeURIComponent(estado.alvoFluxo)}`, ativa: () => Boolean(estado.fluxo?.existe || estado.orientacao) },
  { chave: "resumos", caminho: (id) => `/api/projetos/${id}/resumos`, ativa: () => estado.resumos },
  { chave: "orcamento", caminho: (id) => `/api/projetos/${id}/orcamento`, ativa: () => estado.aba === "uso" },
  { chave: "uso", caminho: (id) => `/api/uso?projeto=${id}`, ativa: () => estado.uso },
];

let emAndamento = false;
let renderPendente = false;

function emEdicao() {
  if ($("dialog[open]") || $(".painel-menu:not([hidden])")) return true;
  const foco = document.activeElement;
  return Boolean(foco && foco.matches(CAMPOS_EDITAVEIS) && $("#conteudo")?.contains(foco));
}

async function buscar(id) {
  const fontes = FONTES.filter((f) => f.ativa());
  const antes = fontes.map((f) => JSON.stringify(estado[f.chave]));
  const respostas = await Promise.allSettled(fontes.map((f) => api(f.caminho(id))));
  return fontes
    .map((f, i) => ({ chave: f.chave, antes: antes[i], resposta: respostas[i] }))
    .filter((r) => r.resposta.status === "fulfilled");
}

function valorMantendoAberta(chave, valor) {
  if (chave !== "execucoes") return valor;
  const local = estado.execucoes.find((e) => e.id === estado.aberta && e.status === "rodando");
  return local ? valor.map((e) => (e.id === local.id ? local : e)) : valor;
}

function aplicar(resultados) {
  let mudou = false;
  for (const { chave, antes, resposta } of resultados) {
    if (JSON.stringify(estado[chave]) !== antes) continue;
    const valor = valorMantendoAberta(chave, resposta.value);
    if (antes === JSON.stringify(valor)) continue;
    estado[chave] = valor;
    mudou = true;
  }
  return mudou;
}

export function marcarAtualizacao() {
  estado.atualizadoEm = new Date();
  const alvo = $("#ultima-atualizacao");
  if (alvo) alvo.textContent = `Atualizado às ${estado.atualizadoEm.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`;
}

async function atualizarUsoGeral() {
  const uso = await api("/api/uso");
  if (estado.atual || !estado.usoGeral || JSON.stringify(uso) === JSON.stringify(estado.usoGeral)) return;
  estado.usoGeral = uso;
  if (!emEdicao()) renderPaginaUsoGeral();
}

export async function atualizarEmSegundoPlano() {
  const id = estado.atual;
  if (!id && estado.usoGeral && !document.hidden && !emAndamento) {
    emAndamento = true;
    try {
      await atualizarUsoGeral();
    } finally {
      emAndamento = false;
    }
    return;
  }
  if (!id || document.hidden || emAndamento || !$("#conteudo")) return;
  emAndamento = true;
  try {
    const sessao = estado.sessao;
    const resultados = await buscar(id);
    if (id !== estado.atual || sessao !== estado.sessao) return;
    if (!resultados.length) {
      if (!estado.desconectado) {
        estado.desconectado = true;
        renderPendente = true;
      }
    } else {
      if (estado.desconectado) {
        estado.desconectado = false;
        renderPendente = true;
      }
      if (aplicar(resultados)) renderPendente = true;
      marcarAtualizacao();
    }
    if (renderPendente && !emEdicao()) {
      renderPendente = false;
      renderLateral();
      atualizarAbaAtual();
    }
  } finally {
    emAndamento = false;
  }
}

export function iniciarAtualizacaoAutomatica() {
  setInterval(() => atualizarEmSegundoPlano().catch(() => {}), INTERVALO_ATUALIZACAO);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) atualizarEmSegundoPlano().catch(() => {});
  });
}
