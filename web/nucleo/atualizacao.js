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
  const respostas = await Promise.allSettled(fontes.map((f) => api(f.caminho(id))));
  return fontes.map((f, i) => ({ chave: f.chave, resposta: respostas[i] })).filter((r) => r.resposta.status === "fulfilled");
}

function aplicar(id, resultados) {
  let mudou = false;
  for (const { chave, resposta } of resultados) {
    if (JSON.stringify(estado[chave]) === JSON.stringify(resposta.value)) continue;
    estado[chave] = resposta.value;
    mudou = true;
  }
  return mudou;
}

export function marcarAtualizacao() {
  estado.atualizadoEm = new Date();
  const alvo = $("#ultima-atualizacao");
  if (alvo) alvo.textContent = `atualizado às ${estado.atualizadoEm.toLocaleTimeString("pt-BR")}`;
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
    const resultados = await buscar(id);
    if (id !== estado.atual) return;
    if (aplicar(id, resultados)) renderPendente = true;
    marcarAtualizacao();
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
