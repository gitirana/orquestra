import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, trocarProjeto } from "../nucleo/estado.js";
import { numero } from "../nucleo/formato.js";
import { renderLateral } from "../nucleo/navegacao.js";

const COLUNAS_USO = ["Execuções", "OK", "Pulos (cota)", "Tokens entrada", "Cache lido", "Saída", "Prompt médio", "Custo"];

function carregar(id) {
  return api(`/api/uso?projeto=${id}`).then((u) => (estado.uso = u));
}

function linhaUso(l) {
  const promptMedio = l.execucoes ? numero(Math.round(l.prompt_caracteres / l.execucoes)) : 0;
  const valores = [l.execucoes, l.ok, l.pulos, numero(l.entrada + l.cache_criado), numero(l.cache_lido), numero(l.saida),
    `${promptMedio} car.`, l.custo ? `US$ ${l.custo.toFixed(3)}` : "—"];
  return `<tr><td>${esc(l.agente)}</td>${valores.map((v) => `<td class="num">${v}</td>`).join("")}</tr>`;
}

function tabelaUso(linhas) {
  if (!linhas.length) return `<div class="vazio">Nenhuma execução delegada pelo app ainda</div>`;
  return `<table><thead><tr><th>Agente</th>${COLUNAS_USO.map((c) => `<th class="num">${c}</th>`).join("")}</tr></thead><tbody>${linhas.map(linhaUso).join("")}</tbody></table>`;
}

function tabelaFluxo(linhas) {
  if (!linhas.length) return `<div class="vazio">Sem registros do fluxo neste projeto</div>`;
  return `<table><thead><tr><th>Executor</th><th>Status</th><th class="num">Vezes</th></tr></thead><tbody>${linhas.map((l) => `<tr><td>${esc(l.executor)}</td><td>${esc(l.status)}</td><td class="num">${l.total}</td></tr>`).join("")}</tbody></table>`;
}

function renderUso() {
  $("#conteudo").innerHTML = `
    <h2>Delegações feitas pelo app</h2>
    ${tabelaUso(estado.uso || [])}
    <p class="dica">Tokens e custo só aparecem para o Claude Code (saída stream-json). Codex e Antigravity mostram o tamanho do prompt enviado.</p><br>
    <h2>Execuções do fluxo (.ai/logs/fluxo.jsonl)</h2>
    ${tabelaFluxo(estado.fluxo?.uso || [])}`;
}

export function renderPaginaUsoGeral() {
  $("#principal").innerHTML = `<header class="cabecalho"><div><h1>Uso geral</h1><div class="sub">Todas as delegações feitas pelo app, em todos os projetos</div></div></header><br>${tabelaUso(estado.usoGeral || [])}`;
}

async function renderUsoGeral() {
  trocarProjeto(null);
  renderLateral();
  estado.usoGeral = await api("/api/uso");
  renderPaginaUsoGeral();
}

export const ABA_USO = { id: "uso", rotulo: "Uso", carregar, render: renderUso };

export const ACOES_USO = {
  "uso-geral": renderUsoGeral,
};
