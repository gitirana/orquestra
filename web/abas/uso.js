import { aviso } from "../nucleo/aviso.js";
import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, modeloDeRevisao, trocarProjeto } from "../nucleo/estado.js";
import { numero, plural } from "../nucleo/formato.js";
import { renderLateral } from "../nucleo/navegacao.js";
import { ORDEM_DAS_VOZES, VOZES_CLAUDE, vozDe } from "../nucleo/vozes.js";

const COLUNAS_USO = ["Execuções", "Concluídas", "Sem cota", "Tokens lidos", "Do cache", "Escritos", "Prompt médio", "Custo"];
const dolar = (valor) => `US$ ${valor.toFixed(2).replace(".", ",")}`;

async function carregar(id) {
  const uso = await api(`/api/uso?projeto=${id}`);
  const orcamento = await api(`/api/projetos/${id}/orcamento`);
  if (id === estado.atual) Object.assign(estado, { uso, orcamento });
}

export function htmlOrcamento(dados) {
  if (!dados) return "";
  const { claude, codex, limite, dia } = dados;
  const total = claude + codex;
  const saldo = limite === null ? "sem limite" : plural(Math.max(0, limite - total), "chamada disponível", "chamadas disponíveis");
  return `<section><h2>Orçamento diário de revisões e correções</h2>
    <p>${plural(total, "chamada", "chamadas")} · Claude ${numero(claude)} · Codex ${numero(codex)} · ${saldo}</p>
    <form id="orcamento"><div class="linha"><label>Chamadas por dia<input type="number" min="0" max="100000" step="1" name="limite" value="${limite ?? ""}" placeholder="Sem limite"></label>
    <button type="submit">Salvar limite</button></div></form>
    <p class="dica">Dia ${esc(dia.split("-").reverse().join("/"))} no servidor. Cada tentativa conta, inclusive se falhar. Zero pausa novas chamadas. Deixe em branco para retirar o limite.</p></section>`;
}

async function salvarOrcamento(evento) {
  evento.preventDefault();
  const id = estado.atual;
  const campo = evento.currentTarget.elements.limite;
  const limite = campo.value === "" ? null : campo.valueAsNumber;
  try {
    const dados = await api(`/api/projetos/${id}/orcamento`, { metodo: "POST", corpo: { limite } });
    if (id !== estado.atual || estado.aba !== "uso") return;
    estado.orcamento = dados;
    renderUso();
    aviso("Limite diário salvo.");
  } catch (erro) {
    aviso(erro.message, true);
  }
}

const TERMINAL = { id: "terminal", nome: "Sessões no terminal" };

function porVoz(linhas) {
  const grupos = new Map();
  for (const linha of linhas) {
    const voz = linha.agente === TERMINAL.id ? TERMINAL : vozDe(linha.agente);
    const grupo = grupos.get(voz.id) || { voz, execucoes: 0, custo: 0, pulos: 0 };
    grupo.execucoes += linha.execucoes;
    grupo.custo += linha.custo;
    grupo.pulos += linha.pulos;
    grupos.set(voz.id, grupo);
  }
  return [...grupos.values()].filter((g) => g.execucoes || g.pulos).sort((a, b) => ORDEM_DAS_VOZES.indexOf(a.voz.id) - ORDEM_DAS_VOZES.indexOf(b.voz.id));
}

function frase(total, fora) {
  if (!fora) return "Nenhuma terminou fora da cota do Claude.";
  return `${Math.round((fora / total) * 100)}% terminaram fora da cota do Claude.`;
}

function palcoDeUso(linhas) {
  const grupos = porVoz(linhas);
  const total = grupos.reduce((soma, g) => soma + g.execucoes, 0);
  if (!total) return `<div class="vazio">Nenhuma execução registrada ainda. Os números aparecem depois da primeira.</div>`;
  const custo = grupos.reduce((soma, g) => soma + g.custo, 0);
  const fora = grupos.filter((g) => ![...VOZES_CLAUDE, TERMINAL.id].includes(g.voz.id)).reduce((soma, g) => soma + g.execucoes, 0);
  return `
    <section class="palco palco-uso">
      <div class="numero-principal">${plural(total, "execução", "execuções")}</div>
      <p>${frase(total, fora)} ${custo ? `O Claude Code somou ${dolar(custo)}.` : ""}</p>
      <div class="divisao" role="img" aria-label="${esc(grupos.map((g) => `${g.voz.nome}: ${g.execucoes}`).join(", "))}">${grupos.filter((g) => g.execucoes).map((g) => `<span class="voz-${g.voz.id}" style="flex:${g.execucoes}"></span>`).join("")}</div>
      <ul class="divisao-valores">${grupos.map((g) => `<li><span class="amostra voz-${g.voz.id}"></span><strong>${esc(g.voz.nome)}</strong><span>${plural(g.execucoes, "execução", "execuções")}${g.custo ? `, ${dolar(g.custo)}` : ""}${g.pulos ? `, ${plural(g.pulos, "vez", "vezes")} sem cota` : ""}</span></li>`).join("")}</ul>
    </section>`;
}

function linhaUso(l) {
  const promptMedio = l.execucoes ? numero(Math.round(l.prompt_caracteres / l.execucoes)) : 0;
  const tokens = (valor) => (l.saida ? numero(valor) : "—");
  const valores = [l.execucoes, l.ok, l.pulos, tokens(l.entrada + l.cache_criado), tokens(l.cache_lido), tokens(l.saida),
    `${promptMedio} car.`, l.custo ? dolar(l.custo) : "—"];
  return `<tr><th scope="row">${esc(l.agente)}</th>${valores.map((v) => `<td class="num">${v}</td>`).join("")}</tr>`;
}

function tabelaUso(linhas) {
  if (!linhas.length) return "";
  return `
    <h2>Por agente e modelo</h2>
    <div class="tabela"><table><thead><tr><th>Agente</th>${COLUNAS_USO.map((c) => `<th class="num">${c}</th>`).join("")}</tr></thead><tbody>${linhas.map(linhaUso).join("")}</tbody></table></div>
    <p class="dica">Tokens e custo só existem para o Claude Code. Codex e Antigravity mostram o tamanho do prompt enviado.</p>`;
}

const STATUS_DO_FLUXO = { ok: "concluiu", pulado: "sem cota", falhou: "falhou" };

function tabelaFluxo(linhas) {
  if (!linhas.length) return "";
  return `
    <h2>Etapas do fluxo</h2>
    <div class="tabela estreita"><table><thead><tr><th>Executor</th><th>Resultado</th><th class="num">Vezes</th></tr></thead><tbody>${linhas.map((l) => `<tr><th scope="row">${esc(l.executor)}</th><td>${esc(STATUS_DO_FLUXO[l.status] || l.status)}</td><td class="num">${l.total}</td></tr>`).join("")}</tbody></table></div>
    <p class="dica">Lido do <code>.ai/logs/fluxo.jsonl</code> do projeto. Inclui o que rodou pelo terminal.</p>`;
}

export function htmlAmbiente(dados) {
  const linhas = dados?.map((item) => `<tr><th scope="row">${esc(item.nome)}</th><td>${esc(item.uso)}</td><td>${esc(item.aviso || "Verificado")}</td></tr>`).join("");
  return `<section><h2>Ambiente de revisão</h2>
    <div class="linha"><label>Revisor padrão neste navegador<select id="revisor"><option value="sonnet">Sonnet</option><option value="haiku">Haiku</option></select></label>
    <button type="button" id="diagnosticar">Verificar ambiente</button></div>
    <p class="dica">A preferência vale para novas revisões deste projeto. Correções usam Sonnet. O diagnóstico consulta as ferramentas locais e o GitHub sem chamar modelos.</p>
    <div id="resultado-ambiente" aria-live="polite">${linhas ? `<div class="tabela"><table><thead><tr><th>Ferramenta</th><th>Uso</th><th>Resultado</th></tr></thead><tbody>${linhas}</tbody></table></div>` : ""}</div></section>`;
}

async function diagnosticar(evento) {
  const id = estado.atual;
  const botao = evento.currentTarget;
  botao.disabled = true;
  botao.textContent = "Verificando…";
  try {
    const dados = await api(`/api/projetos/${id}/diagnostico`, { metodo: "POST" });
    if (estado.atual !== id) return;
    estado.diagnostico = dados;
    if (estado.aba === "uso") renderAmbiente();
  } catch (erro) {
    aviso(erro.message, true);
  } finally {
    botao.disabled = false;
    botao.textContent = "Verificar ambiente";
  }
}

function renderAmbiente() {
  $("#ambiente").innerHTML = htmlAmbiente(estado.diagnostico);
  $("#diagnosticar").onclick = diagnosticar;
  const modelo = $("#revisor");
  modelo.value = modeloDeRevisao(estado.atual);
  modelo.onchange = () => {
    try {
      localStorage.setItem(`orquestra.revisor.${estado.atual}`, modelo.value);
      aviso("Preferência de revisão salva.");
    } catch {
      modelo.value = modeloDeRevisao(estado.atual);
      aviso("O navegador não permitiu salvar a preferência.", true);
    }
  };
}

function renderUso() {
  $("#conteudo").innerHTML = `${htmlOrcamento(estado.orcamento)}<div id="ambiente"></div>${palcoDeUso(estado.uso || [])}${tabelaUso(estado.uso || [])}${tabelaFluxo(estado.fluxo?.uso || [])}`;
  renderAmbiente();
  $("#orcamento")?.addEventListener("submit", salvarOrcamento);
}

export function renderPaginaUsoGeral() {
  $("#principal").innerHTML = `<header class="topo"><div><h1>Uso de todos os projetos</h1></div></header><section id="conteudo-geral">${palcoDeUso(estado.usoGeral || [])}${tabelaUso(estado.usoGeral || [])}</section>`;
}

async function renderUsoGeral() {
  trocarProjeto(null);
  renderLateral();
  estado.usoGeral = await api("/api/uso");
  renderPaginaUsoGeral();
}

export const ABA_USO = { id: "uso", rotulo: "Uso", icone: "uso", extra: true, carregar, render: renderUso };

export const ACOES_USO = {
  "uso-geral": renderUsoGeral,
};
