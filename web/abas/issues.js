import { aviso } from "../nucleo/aviso.js";
import { $, esc, trocar } from "../nucleo/dom.js";
import { FILTRO_ISSUES_PADRAO, estado, faseDoFluxo, rodando } from "../nucleo/estado.js";
import { grupo, situacao } from "../nucleo/fila.js";
import { seguintesDe } from "../nucleo/ligacoes.js";
import { normalizar, plural, tempoRelativo } from "../nucleo/formato.js";
import { GITHUB_VAZIO, carregarGithub } from "../nucleo/github.js";
import { acaoNaFrase, cadeiaDeVozes, nomeDaAcao, numeroDaIssue, vozDaExecucao } from "../nucleo/vozes.js";
import { avisoGithub } from "../componentes/aviso-github.js";
import { icone } from "../componentes/icones.js";
import { linkExterno } from "../componentes/links.js";
import { rodarAcao } from "./fluxo.js";

const PROXIMAS = [
  ["atencao", "Esperando você"],
  ["curso", "Em curso"],
  ["desbloquear", "Desbloquear"],
  ["corrigir", "Corrigir PR"],
  ["revisar", "Revisar PR"],
  ["mesclar", "Mesclar PR"],
  ["aguardar", "Aguardar checks"],
  ["concluir", "Concluir rascunho"],
  ["planejar", "Planejar épico"],
  ["iniciar", "Iniciar"],
];
const SITUACOES = [["", "Todas"], ["bloqueadas", "Bloqueadas"], ["livres", "Livres"], ["com-pr", "Com PR"], ["sem-pr", "Sem PR"]];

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
let montada = "";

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
  const proxima = (issue) => (execucaoAtiva(issue) ? "curso" : pendenciaDa(issue) ? "atencao" : issue.proxima.codigo);
  const chave = (issue) => (modo === "proxima" ? proxima(issue) : issue.status || "Sem status");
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

function filtrosAtivos() {
  const f = estado.filtroIssues;
  return ["situacao", "rotulo", "responsavel"].filter((chave) => f[chave]).length;
}

function rotuloFiltros() {
  const ativos = filtrosAtivos();
  return `${icone("filtro", 16)}Filtros${ativos ? ` (${ativos})` : ""}`;
}

export function filtrosIssues(issues) {
  const f = estado.filtroIssues;
  const unicos = (lista) => [...new Set(lista)].sort((a, b) => a.localeCompare(b, "pt-BR")).map((v) => [v, v]);
  const rotulos = unicos(issues.flatMap((i) => i.rotulos));
  const responsaveis = [[SEM_RESPONSAVEL, "Sem responsável"], ...unicos(issues.flatMap((i) => i.responsaveis))];
  const agrupar = [["proxima", "Próxima ação"], ["status", issues.some((i) => i.status) ? "Status no Project" : "Status (sem Project)"], ["nenhum", "Sem agrupar"]];
  const opcoes = (lista, atual) => lista.map(([v, r]) => `<option value="${esc(v)}" ${v === atual ? "selected" : ""}>${esc(r)}</option>`).join("");
  return `
    <div class="barra-lista">
      <label class="busca">${icone("busca", 16)}<input type="search" data-filtro="busca" aria-label="Buscar issue" placeholder="Buscar título, #número ou rótulo" value="${esc(f.busca)}"></label>
      <button type="button" id="botao-filtros" data-acao="alternar-menu" data-menu="filtros" aria-expanded="false" aria-controls="menu-filtros">${rotuloFiltros()}</button>
      <div class="painel-menu" id="menu-filtros" hidden>
        <label>Situação<select data-filtro="situacao">${opcoes(SITUACOES, f.situacao)}</select></label>
        <label>Rótulo<select data-filtro="rotulo">${opcoesFiltro(rotulos, f.rotulo, "Todos")}</select></label>
        <label>Responsável<select data-filtro="responsavel">${opcoesFiltro(responsaveis, f.responsavel, "Todos")}</select></label>
        <label>Agrupar por<select data-filtro="agrupar">${opcoes(agrupar, f.agrupar)}</select></label>
        <button type="button" data-acao="limpar-filtros">Limpar filtros</button>
      </div>
    </div>`;
}

export function listaIssues(issues) {
  const filtradas = filtrarIssues(issues, estado.filtroIssues);
  if (!filtradas.length) return issues.length ? `<div class="vazio">Nenhuma issue com esses filtros.<br><button data-acao="limpar-filtros">Limpar filtros</button></div>` : `<div class="vazio">${estado.github?.erros.length ? "As issues não carregaram. Confira o <code>gh auth status</code> e tente de novo." : "Nenhuma issue aberta neste repositório."}</div>`;
  return agruparIssues(filtradas, estado.filtroIssues.agrupar)
    .map(([nome, grupo]) => `${nome ? `<h2 class="grupo">${esc(nome)} <span>${grupo.length}</span></h2>` : ""}${grupo.map(linhaIssue).join("")}`)
    .join("");
}

export function contagemIssues(issues) {
  const visiveis = filtrarIssues(issues, estado.filtroIssues).length;
  const bloqueadas = issues.filter((i) => i.bloqueio.bloqueada).length;
  return `${visiveis === issues.length ? plural(issues.length, "aberta", "abertas") : `${visiveis} de ${issues.length}`}${bloqueadas ? ` · ${plural(bloqueadas, "bloqueada", "bloqueadas")}` : ""}`;
}

function escolherIssue(issues) {
  if (issues.some((i) => i.numero === estado.issueAberta)) return;
  const filtradas = filtrarIssues(issues, estado.filtroIssues);
  estado.issueAberta = agruparIssues(filtradas, estado.filtroIssues.agrupar)[0]?.[1][0]?.numero ?? null;
}

function atualizarListaIssues() {
  const issues = estado.github?.issues || [];
  if (!$("#lista-issues")) return;
  trocar($("#lista-issues"), listaIssues(issues));
  $("#contador-issues").textContent = contagemIssues(issues);
  $("#botao-filtros").innerHTML = rotuloFiltros();
  const issue = issues.find((i) => i.numero === estado.issueAberta);
  const detalhe = $("#detalhe");
  detalhe.classList.toggle("aberto", Boolean(issue) && estado.detalheAberto);
  trocar(detalhe, issue ? detalheIssue(issue) : `<div class="vazio">Escolha uma issue para ver o caminho dela no fluxo.</div>`);
}

export function renderIssues() {
  const g = estado.github || GITHUB_VAZIO;
  const chave = `${estado.atual}:${JSON.stringify(g.erros)}:${g.issues.map((i) => [i.rotulos, i.responsaveis]).join()}`;
  if (chave !== montada || !$("#lista-issues")) {
    montada = chave;
    $("#conteudo").innerHTML = `
      ${avisoGithub(g)}
      <div class="duas-colunas">
        <section class="lista" aria-label="Issues abertas">${filtrosIssues(g.issues)}<p class="contagem" id="contador-issues"></p><div id="lista-issues"></div></section>
        <section class="detalhe" id="detalhe" aria-label="Detalhe da issue"></section>
      </div>`;
  }
  escolherIssue(g.issues);
  atualizarListaIssues();
}

function execucaoAtiva(issue) {
  return rodando().find((e) => e.alvo && e.alvo.numero === issue.numero && !e.simulada);
}

export function entregaPendente(issue, execucao) {
  const ultima = estado.execucoes
    .filter((e) => e.alvo && e.alvo.numero === issue.numero && e.status !== "rodando" && !e.simulada)
    .sort((a, b) => b.inicio - a.inicio)[0];
  if (execucao && ultima?.id !== execucao) return null;
  const proximas = ultima?.status === "ok" ? seguintesDe(ultima.acao) : [];
  if (!proximas.length || (issue.pr && !faseDoFluxo(ultima.acao)?.seguinte)) return null;
  return proximas.map(faseDoFluxo).find(Boolean) || null;
}

export function argumentosDaEtapa(fase, issue) {
  return fase.argumentos.map((nome) => (/titulo|título/i.test(nome) ? issue.titulo : /issue|alvo|numero|número/i.test(nome) ? String(issue.numero) : ""));
}

const pendenciaDa = (issue) => estado.execucoes.filter((e) => numeroDaIssue(e) === issue.numero && grupo(e) === "atencao").sort((a, b) => b.inicio - a.inicio)[0];

function botoesDaIssue(issue, { ativa, pendencia, seguinte, iniciavel }) {
  const numero = issue.numero;
  const delegar = (classe) => `<button class="${classe}" data-acao="delegar" data-tipo="issue" data-numero="${numero}">Delegar a um agente</button>`;
  if (ativa) return `<button class="primario" data-acao="ir-execucao" data-id="${esc(ativa.id)}">Acompanhar execução</button>`;
  if (pendencia) return `<button class="primario" data-acao="ir-execucao" data-id="${esc(pendencia.id)}">Ver e resolver</button>${delegar("")}`;
  if (seguinte) return `<button class="primario" data-acao="rodar-etapa" data-fase="${esc(seguinte.nome)}" data-numero="${numero}">${seguinte.terminal ? "Abrir no terminal: " : ""}${esc(acaoNaFrase(seguinte.nome))}</button>${delegar("")}`;
  if (issue.bloqueio.bloqueada) return `${iniciavel ? `<button data-acao="iniciar-tarefa" data-numero="${numero}">Iniciar mesmo assim</button>` : ""}${delegar("")}`;
  if (iniciavel) return `<button class="primario" data-acao="iniciar-tarefa" data-numero="${numero}">Iniciar fluxo</button>${delegar("")}`;
  return delegar("primario");
}

function proximaDaIssue(issue, { ativa, pendencia, seguinte }) {
  if (ativa) return `${vozDaExecucao(ativa).nome} está trabalhando nela agora`;
  if (pendencia) return `Espera você. ${pendencia.acao ? nomeDaAcao(pendencia.acao) : pendencia.titulo}: ${situacao(pendencia).rotulo.toLowerCase()}`;
  if (seguinte) return `Etapa anterior concluída. Falta ${acaoNaFrase(seguinte.nome)}`;
  return issue.proxima.texto;
}

function linhaIssue(issue) {
  const ativa = execucaoAtiva(issue);
  const pendencia = ativa ? null : pendenciaDa(issue);
  const classe = ativa ? "curso" : pendencia ? "atencao" : issue.bloqueio.bloqueada ? "travada" : "";
  const detalhe = [`#${issue.numero}`, issue.pr ? `PR #${issue.pr}` : "", issue.bloqueio.bloqueada ? textoBloqueio(issue.bloqueio) : issue.rotulos.slice(0, 2).join(", ")].filter(Boolean).join(" · ");
  const lado = ativa ? "Em curso" : pendencia ? situacao(pendencia).rotulo : issue.status;
  const aberta = issue.numero === estado.issueAberta;
  return `
    <button class="item ${classe} ${aberta ? "aberta" : ""}" data-acao="abrir-issue" data-numero="${issue.numero}" data-foco="issue-${issue.numero}" ${aberta ? 'aria-current="true"' : ""}>
      ${icone(ativa ? "curso" : pendencia ? "espera" : issue.bloqueio.bloqueada ? "parado" : "issues")}
      <span class="item-corpo"><strong>${esc(issue.titulo)}</strong><span>${esc(detalhe)}</span></span>
      <span class="item-lado"><span class="item-situacao">${esc(lado)}</span></span>
    </button>`;
}

const ehEtapaDeIssue = (fase) => /issue/i.test(fase.argumentos[0] || "") && !fase.encadeia.length;

function etapaNoCaminho(fase, issue) {
  const ultima = estado.execucoes.filter((e) => e.acao === fase.nome && e.alvo?.numero === issue.numero && !e.simulada).sort((a, b) => b.inicio - a.inicio)[0];
  const etapa = fase.etapas.find((e) => e.tipo === "ia");
  const vozes = etapa ? cadeiaDeVozes(etapa.executores) : ["Motor local"];
  const quem = vozes.length > 1 ? `${vozes[0]}, com reserva de ${new Intl.ListFormat("pt-BR").format(vozes.slice(1))}` : vozes[0];
  if (!ultima) return `<li><strong>${esc(nomeDaAcao(fase.nome))}</strong><span>${esc(quem)}</span><span class="passo-lado">ainda não rodou</span></li>`;
  const s = situacao(ultima);
  return `<li class="${s.grupo}"><strong>${esc(nomeDaAcao(fase.nome))}</strong><span>${esc(vozDaExecucao(ultima).nome)}, ${tempoRelativo(ultima.inicio)}</span><button class="passo-lado" data-acao="ir-execucao" data-id="${esc(ultima.id)}">${icone(s.icone, 16)}${esc(s.rotulo)}</button></li>`;
}

function detalheIssue(issue) {
  const iniciavel = Boolean(faseDoFluxo("tarefa")) && !issue.pr;
  const ativa = execucaoAtiva(issue);
  const pendencia = ativa ? null : pendenciaDa(issue);
  const seguinte = ativa || pendencia ? null : entregaPendente(issue);
  const andamento = { ativa, pendencia, seguinte, iniciavel };
  const etapas = (estado.fluxo?.fases || []).filter(ehEtapaDeIssue);
  const meta = [issue.status, issue.pr ? `PR #${issue.pr}` : "", issue.responsaveis.length ? issue.responsaveis.join(", ") : "sem responsável"].filter(Boolean);
  return `
    <div class="detalhe-topo"><span class="situacao">${linkExterno(issue.url, `Issue #${issue.numero}`)}</span><button class="so-icone fechar-detalhe" data-acao="fechar-detalhe" aria-label="Fechar detalhe">${icone("fechar")}</button></div>
    <h2>${esc(issue.titulo)}</h2>
    <p class="meta">${esc(meta.join(" · "))}</p>
    <p class="explicacao">${esc(proximaDaIssue(issue, andamento))}.${issue.bloqueia.length ? ` Ela segura ${issue.bloqueia.map((n) => `#${n}`).join(", ")}.` : ""}</p>
    <div class="botoes acoes">${botoesDaIssue(issue, andamento)}</div>
    ${etapas.length ? `<h3>Caminho no fluxo</h3><ol class="passos">${etapas.map((f) => etapaNoCaminho(f, issue)).join("")}</ol>` : ""}
    ${issue.rotulos.length ? `<h3>Rótulos</h3><div class="selos">${issue.rotulos.map((r) => `<span class="selo">${esc(r)}</span>`).join("")}</div>` : ""}`;
}

export function aoFiltrarIssues(evento) {
  const campo = evento.target.closest("[data-filtro]");
  if (!campo) return;
  estado.filtroIssues[campo.dataset.filtro] = campo.value;
  atualizarListaIssues();
}

export const ABA_ISSUES = { id: "issues", rotulo: "Issues", icone: "issues", carregar: carregarGithub, render: renderIssues };

export const ACOES_ISSUES = {
  "abrir-issue": (d) => {
    estado.issueAberta = Number(d.numero);
    estado.detalheAberto = true;
    atualizarListaIssues();
  },
  "rodar-etapa": (d) => {
    const issue = estado.github.issues.find((i) => i.numero === Number(d.numero));
    const fase = faseDoFluxo(d.fase);
    if (!issue || !fase) return aviso("Atualize a lista e tente de novo");
    return rodarAcao(fase.nome, argumentosDaEtapa(fase, issue), false, false, String(issue.numero));
  },
  "limpar-filtros": () => {
    estado.filtroIssues = { ...FILTRO_ISSUES_PADRAO, agrupar: estado.filtroIssues.agrupar };
    montada = "";
    renderIssues();
  },
};
