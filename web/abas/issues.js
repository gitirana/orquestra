import { aviso } from "../nucleo/aviso.js";
import { $, esc } from "../nucleo/dom.js";
import { FILTRO_ISSUES_PADRAO, estado, faseDoFluxo, rodando } from "../nucleo/estado.js";
import { normalizar, tempoRelativo } from "../nucleo/formato.js";
import { GITHUB_VAZIO, carregarGithub } from "../nucleo/github.js";
import { linkExterno } from "../componentes/links.js";
import { rodarAcao } from "./fluxo.js";
import { responsavel } from "../componentes/responsavel.js";

const PROXIMAS = [
  ["desbloquear", "Desbloquear"],
  ["corrigir", "Corrigir PR"],
  ["revisar", "Revisar PR"],
  ["mesclar", "Mesclar PR"],
  ["aguardar", "Aguardar checks"],
  ["concluir", "Concluir rascunho"],
  ["planejar", "Planejar épico"],
  ["iniciar", "Iniciar"],
];
const ETAPA_SEGUINTE_PADRAO = { tarefa: ["entregar", "pr"] };
const SITUACOES = [["", "Todas"], ["bloqueadas", "Bloqueadas"], ["livres", "Livres"], ["com-pr", "Com PR"], ["sem-pr", "Sem PR"]];

function faseDaIssue(issue) {
  if (issue.pr) return "revisar";
  if (issue.rotulos.some((r) => r.toLowerCase().includes("epic"))) return "plano";
  return "tarefa";
}

function textoBloqueio(bloqueio) {
  const partes = [];
  if (bloqueio.por.length) partes.push(`depende de ${bloqueio.por.map((n) => `#${n}`).join(", ")}`);
  if (bloqueio.rotulo) partes.push(`rótulo ${bloqueio.rotulo}`);
  return partes.join(" · ");
}

const SITUACAO_DA_ISSUE = {
  bloqueadas: (issue) => issue.bloqueio.bloqueada,
  livres: (issue) => !issue.bloqueio.bloqueada,
  "com-pr": (issue) => Boolean(issue.pr),
  "sem-pr": (issue) => !issue.pr,
};
const SEM_RESPONSAVEL = "-";

function temResponsavel(issue, responsavel) {
  if (!responsavel) return true;
  if (responsavel === SEM_RESPONSAVEL) return !issue.responsaveis.length;
  return issue.responsaveis.includes(responsavel);
}

function contemTermos(issue, termos) {
  const texto = normalizar([`#${issue.numero}`, issue.titulo, issue.status, issue.proxima.texto, ...issue.rotulos, ...issue.responsaveis].join(" "));
  return termos.every((termo) => texto.includes(termo));
}

function filtrarIssues(issues, filtro) {
  const termos = normalizar(filtro.busca).split(/\s+/).filter(Boolean);
  const situacao = SITUACAO_DA_ISSUE[filtro.situacao] || (() => true);
  return issues.filter((issue) => (!filtro.rotulo || issue.rotulos.includes(filtro.rotulo)) && temResponsavel(issue, filtro.responsavel) && situacao(issue) && contemTermos(issue, termos));
}

function agruparIssues(issues, modo) {
  if (modo === "nenhum") return [["", issues]];
  const grupos = new Map();
  const chave = (issue) => (modo === "proxima" ? issue.proxima.codigo : issue.status || "Sem status");
  issues.forEach((issue) => {
    const nome = chave(issue);
    if (!grupos.has(nome)) grupos.set(nome, []);
    grupos.get(nome).push(issue);
  });
  if (modo === "proxima") return PROXIMAS.filter(([codigo]) => grupos.has(codigo)).map(([codigo, rotulo]) => [rotulo, grupos.get(codigo)]);
  const lista = [...grupos.entries()];
  return [...lista.filter(([nome]) => nome !== "Sem status"), ...lista.filter(([nome]) => nome === "Sem status")];
}

function opcoesFiltro(lista, atual, primeira) {
  return [["", primeira], ...lista].map(([valor, rotulo]) => `<option value="${esc(valor)}" ${valor === atual ? "selected" : ""}>${esc(rotulo)}</option>`).join("");
}

export function filtrosIssues(issues) {
  const f = estado.filtroIssues;
  const unicos = (lista) => [...new Set(lista)].sort((a, b) => a.localeCompare(b, "pt-BR")).map((v) => [v, v]);
  const rotulos = unicos(issues.flatMap((i) => i.rotulos));
  const responsaveis = [[SEM_RESPONSAVEL, "Sem responsável"], ...unicos(issues.flatMap((i) => i.responsaveis))];
  const temStatus = issues.some((i) => i.status);
  return `
    <div class="filtros" id="filtros-issues">
      <input type="search" data-filtro="busca" placeholder="Buscar por título, #número, rótulo…" value="${esc(f.busca)}">
      <select data-filtro="situacao">${SITUACOES.map(([v, r]) => `<option value="${v}" ${v === f.situacao ? "selected" : ""}>${r}</option>`).join("")}</select>
      <select data-filtro="rotulo">${opcoesFiltro(rotulos, f.rotulo, "Todos os rótulos")}</select>
      <select data-filtro="responsavel">${opcoesFiltro(responsaveis, f.responsavel, "Todos os responsáveis")}</select>
      <select data-filtro="agrupar">
        <option value="status" ${f.agrupar === "status" ? "selected" : ""}>Agrupar por ${temStatus ? "status" : "status (sem Project)"}</option>
        <option value="proxima" ${f.agrupar === "proxima" ? "selected" : ""}>Agrupar por próxima ação</option>
        <option value="nenhum" ${f.agrupar === "nenhum" ? "selected" : ""}>Sem agrupar</option>
      </select>
      ${Object.keys(FILTRO_ISSUES_PADRAO).some((k) => k !== "agrupar" && f[k]) ? `<button class="mini" data-acao="limpar-filtros">Limpar</button>` : ""}
    </div>`;
}

export function listaIssues(issues) {
  const filtradas = filtrarIssues(issues, estado.filtroIssues);
  if (!filtradas.length) return `<div class="vazio">${issues.length ? "Nenhuma issue com esses filtros" : "Nenhuma issue aberta"}</div>`;
  return agruparIssues(filtradas, estado.filtroIssues.agrupar)
    .map(([nome, grupo]) => `${nome ? `<h3 class="grupo">${esc(nome)} <span class="contador">${grupo.length}</span></h3>` : ""}${grupo.map(cartaoIssue).join("")}`)
    .join("");
}

export function contagemIssues(issues) {
  const visiveis = filtrarIssues(issues, estado.filtroIssues).length;
  const bloqueadas = issues.filter((i) => i.bloqueio.bloqueada).length;
  return `${visiveis === issues.length ? issues.length : `${visiveis} de ${issues.length}`}${bloqueadas ? ` · ${bloqueadas} bloqueada${bloqueadas > 1 ? "s" : ""}` : ""}`;
}

function atualizarListaIssues() {
  const issues = estado.github?.issues || [];
  const lista = $("#lista-issues");
  if (!lista) return;
  lista.innerHTML = listaIssues(issues);
  $("#contador-issues").textContent = contagemIssues(issues);
  const filtros = $("#filtros-issues");
  if (filtros) filtros.outerHTML = filtrosIssues(issues);
}

function focoAtual() {
  const campo = document.activeElement?.dataset?.filtro;
  return { campo, cursor: campo === "busca" ? document.activeElement.selectionStart : null };
}

function restaurarFoco({ campo, cursor }) {
  if (!campo) return;
  const elemento = $(`[data-filtro="${campo}"]`);
  elemento?.focus();
  if (cursor !== null && elemento) elemento.setSelectionRange(cursor, cursor);
}

export function renderIssues() {
  const g = estado.github || GITHUB_VAZIO;
  const foco = focoAtual();
  $("#conteudo").innerHTML = `
    <div class="barra">
      <span>${g.atualizado ? `GitHub atualizado ${tempoRelativo(g.atualizado)} · cache de 1 min` : ""}</span>
      <button class="mini" data-acao="atualizar">Atualizar</button>
    </div>
    ${g.erros.length ? `<div class="erros">${g.erros.map(esc).join("<br>")}</div>` : ""}
    <h2>Issues abertas <span class="contador" id="contador-issues">${contagemIssues(g.issues)}</span></h2>
    ${g.issues.length ? filtrosIssues(g.issues) : ""}
    <div id="lista-issues">${listaIssues(g.issues)}</div>`;
  restaurarFoco(foco);
}

function execucaoAtiva(issue) {
  return rodando().find((e) => e.alvo && e.alvo.numero === issue.numero && !e.simulada);
}

function etapasSeguintes(acao) {
  const declaradas = faseDoFluxo(acao)?.seguinte;
  return declaradas ?? ETAPA_SEGUINTE_PADRAO[acao] ?? null;
}

function entregaPendente(issue) {
  const ultima = estado.execucoes
    .filter((e) => e.alvo && e.alvo.numero === issue.numero && e.status !== "rodando" && !e.simulada)
    .sort((a, b) => b.inicio - a.inicio)[0];
  const proximas = ultima?.status === "ok" ? etapasSeguintes(ultima.acao) : null;
  if (!proximas || (issue.pr && !faseDoFluxo(ultima.acao)?.seguinte)) return null;
  return proximas.map(faseDoFluxo).find(Boolean) || null;
}

function argumentosDaEtapa(fase, issue) {
  return fase.argumentos.map((nome) => (/titulo|título/i.test(nome) ? issue.titulo : /issue|alvo|numero|número/i.test(nome) ? String(issue.numero) : ""));
}

function botaoEntregar(issue, fase) {
  return `<button class="mini primario" data-acao="rodar-etapa" data-fase="${esc(fase.nome)}" data-numero="${issue.numero}">${fase.terminal ? "Abrir no terminal: " : ""}${esc(fase.nome)}</button>`;
}

function botaoEmExecucao(ativa) {
  return `<button class="mini primario" disabled title="${esc(ativa.titulo)}">● Em execução…</button>`;
}

function botaoDividido(issue) {
  const menu = `issue-${issue.numero}`;
  return `
    <span class="dividido">
      <button class="mini primario" data-acao="iniciar-tarefa" data-numero="${issue.numero}">Iniciar fluxo</button>
      <button type="button" class="mini primario seta" data-acao="alternar-menu" data-menu="${menu}" aria-controls="menu-${menu}" aria-expanded="false" aria-label="Mais ações da issue #${issue.numero}">▾</button>
    </span>
    <div class="painel-menu menu-acao" id="menu-${menu}" hidden>
      <button type="button" class="item-menu" data-acao="iniciar-tarefa" data-numero="${issue.numero}">Iniciar fluxo <small>padrão</small></button>
      <button type="button" class="item-menu" data-acao="delegar" data-tipo="issue" data-numero="${issue.numero}">Delegar a um agente… <small>escolher modelo</small></button>
      ${linkExterno(issue.url, "Abrir no GitHub ↗", "item-menu")}
    </div>`;
}

function acaoDoCartao(issue, ativa, seguinte, iniciavel) {
  if (ativa) return botaoEmExecucao(ativa);
  if (seguinte) return botaoEntregar(issue, seguinte);
  if (iniciavel) return botaoDividido(issue);
  return `<button class="mini primario" data-acao="delegar" data-tipo="issue" data-numero="${issue.numero}">Delegar</button>`;
}

function proximaDoCartao(issue, ativa, seguinte) {
  if (ativa) return { codigo: "executando", texto: `Em execução: ${ativa.acao || ativa.titulo}` };
  if (seguinte) return { codigo: "entregar", texto: `Concluída a etapa anterior. Rodar ${seguinte.nome}` };
  return issue.proxima;
}

function cartaoIssue(issue) {
  const iniciavel = Boolean(faseDoFluxo("tarefa")) && !issue.pr;
  const ativa = execucaoAtiva(issue);
  const seguinte = ativa ? null : entregaPendente(issue);
  const proxima = proximaDoCartao(issue, ativa, seguinte);
  return `
    <div class="cartao ${ativa ? "em-andamento" : ""}">
      <div class="cartao-titulo">${esc(issue.titulo)}</div>
      <div class="meta"><span>#${issue.numero}</span>${issue.responsaveis.map((r) => `<span>${esc(r)}</span>`).join("")}${issue.pr ? `<span>PR #${issue.pr}</span>` : ""}</div>
      <div class="selos">
        ${issue.bloqueio.bloqueada ? `<span class="selo falhou" title="${esc(textoBloqueio(issue.bloqueio))}">bloqueada</span>` : ""}
        ${issue.bloqueia.length ? `<span class="selo alerta">bloqueia ${issue.bloqueia.map((n) => `#${n}`).join(", ")}</span>` : ""}
        ${ativa ? `<span class="selo ok">em execução</span>` : ""}
        ${issue.status ? `<span class="selo info">${esc(issue.status)}</span>` : ""}
        ${issue.rotulos.map((r) => `<span class="selo">${esc(r)}</span>`).join("")}
      </div>
      <div class="proxima proxima-${esc(proxima.codigo)}"><span>Próxima ação</span>${esc(proxima.texto)}</div>
      <div class="responsavel">
        <div class="quem">${responsavel(faseDaIssue(issue), issue.numero)}</div>
        <div class="botoes">
          ${linkExterno(issue.url, "Abrir", "botao mini")}
          ${acaoDoCartao(issue, ativa, seguinte, iniciavel)}
        </div>
      </div>
    </div>`;
}

export function aoFiltrarIssues(evento) {
  const campo = evento.target.closest("[data-filtro]");
  if (!campo) return;
  estado.filtroIssues[campo.dataset.filtro] = campo.value;
  if (campo.tagName !== "INPUT") return atualizarListaIssues();
  const issues = estado.github?.issues || [];
  $("#lista-issues").innerHTML = listaIssues(issues);
  $("#contador-issues").textContent = contagemIssues(issues);
}

export const ABA_ISSUES = { id: "issues", rotulo: "Issues", carregar: carregarGithub, render: renderIssues };

export const ACOES_ISSUES = {
  "rodar-etapa": (d) => {
    const issue = estado.github.issues.find((i) => i.numero === Number(d.numero));
    const fase = faseDoFluxo(d.fase);
    if (!issue || !fase) return aviso("Atualize a lista e tente de novo");
    return rodarAcao(fase.nome, argumentosDaEtapa(fase, issue), false, false, String(issue.numero));
  },
  "limpar-filtros": () => {
    estado.filtroIssues = { ...FILTRO_ISSUES_PADRAO, agrupar: estado.filtroIssues.agrupar };
    atualizarListaIssues();
  },
};
