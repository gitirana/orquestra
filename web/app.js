const estado = {
  projetos: [],
  agentes: {},
  tarefas: {},
  atual: null,
  aba: "visao",
  fluxo: null,
  github: null,
  execucoes: [],
  aberta: null,
  cursor: 0,
  carregando: false,
  filtroIssues: { busca: "", rotulo: "", responsavel: "", situacao: "", agrupar: "status" },
  cerebro: null,
  alvoFluxo: "",
  progresso: {},
  filtroCerebro: { tipo: "", situacao: "aberto", busca: "" },
};

const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
const $$ = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];
const esc = (valor) => String(valor ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const numero = (valor) => Number(valor || 0).toLocaleString("pt-BR");
const ABAS = [["visao", "Visão geral"], ["cerebro", "Cérebro"], ["fluxo", "Fluxo"], ["execucoes", "Execuções"], ["uso", "Uso"]];
const ICONE_PASTA = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>`;
const ICONE_DETECTAR = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg>`;
const FILTRO_PADRAO = { busca: "", rotulo: "", responsavel: "", situacao: "", agrupar: "status" };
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
const SITUACOES = [["", "Todas"], ["bloqueadas", "Bloqueadas"], ["livres", "Livres"], ["com-pr", "Com PR"], ["sem-pr", "Sem PR"]];
const REVISAO = { APPROVED: ["aprovado", "ok"], CHANGES_REQUESTED: ["mudanças pedidas", "falhou"], REVIEW_REQUIRED: ["aguardando revisão", "pendente"] };

async function api(caminho, opcoes = {}) {
  const resposta = await fetch(caminho, {
    method: opcoes.metodo || "GET",
    headers: { "Content-Type": "application/json", "X-Orquestra-Token": window.TOKEN },
    body: opcoes.corpo === undefined ? undefined : JSON.stringify(opcoes.corpo),
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw Object.assign(new Error(dados.erro || resposta.statusText), { status: resposta.status });
  return dados;
}

let temporizadorAviso;
function aviso(texto, erro = false) {
  const caixa = $("#aviso");
  caixa.textContent = texto;
  caixa.className = erro ? "erro" : "";
  caixa.hidden = false;
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => (caixa.hidden = true), erro ? 7000 : 4000);
}

function tentar(funcao) {
  return async (...argumentos) => {
    try {
      return await funcao(...argumentos);
    } catch (erro) {
      aviso(erro.message, true);
    }
  };
}

const projetoAtual = () => estado.projetos.find((p) => p.id === estado.atual);
const rodando = () => estado.execucoes.filter((e) => e.status === "rodando");

function tempoRelativo(segundos) {
  const diferenca = Date.now() / 1000 - segundos;
  if (diferenca < 60) return "agora";
  if (diferenca < 3600) return `há ${Math.floor(diferenca / 60)} min`;
  if (diferenca < 86400) return `há ${Math.floor(diferenca / 3600)} h`;
  return `há ${Math.floor(diferenca / 86400)} d`;
}

function duracao(execucao) {
  const total = Math.round((execucao.fim || Date.now() / 1000) - execucao.inicio);
  return total < 60 ? `${total}s` : `${Math.floor(total / 60)}min ${total % 60}s`;
}

async function carregarEstado() {
  Object.assign(estado, await api("/api/estado"));
  renderLateral();
  if (estado.atual && projetoAtual()) return;
  if (estado.projetos.length) return selecionar(estado.projetos[0].id);
  $("#principal").innerHTML = `<div class="vazio"><h3>Nenhum projeto ainda</h3><p>Cadastre um projeto com a pasta local, o repositório e os links do seu workflow.</p><br><button class="primario" data-acao="novo-projeto">+ Novo projeto</button></div>`;
}

function renderLateral() {
  $("#lista-projetos").innerHTML = estado.projetos
    .map((p) => {
      const ativos = rodando().filter((e) => e.projeto === p.id).length;
      return `<button class="item-projeto ${p.id === estado.atual ? "ativo" : ""}" data-acao="selecionar" data-id="${p.id}"><span>${esc(p.nome)}</span>${ativos ? `<span class="selo info">${ativos} rodando</span>` : ""}</button>`;
    })
    .join("");
}

function selecionar(id) {
  estado.atual = id;
  estado.fluxo = null;
  estado.github = null;
  estado.aberta = null;
  estado.filtroIssues = { ...FILTRO_PADRAO };
  estado.cerebro = null;
  estado.alvoFluxo = "";
  estado.progresso = {};
  estado.filtroCerebro = { tipo: "", situacao: "aberto", busca: "" };
  renderLateral();
  renderProjeto();
  return carregarAba();
}

function renderProjeto() {
  const p = projetoAtual();
  const links = p.links.map((l) => `<a class="chip" href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.rotulo)}</a>`).join("");
  const ferramentas = p.ferramentas.map((f) => `<span class="chip ferramenta">${esc(f)}</span>`).join("");
  const repositorio = p.repositorio ? ` · <a href="https://github.com/${esc(p.repositorio)}" target="_blank" rel="noopener">${esc(p.repositorio)}</a>` : "";
  $("#principal").innerHTML = `
    <header class="cabecalho">
      <div><h1>${esc(p.nome)}</h1><div class="sub">${esc(p.caminho)}${repositorio}</div></div>
      <div class="botoes"><button class="secundario" data-acao="editar-projeto">Editar</button></div>
    </header>
    ${links || ferramentas ? `<div class="chips">${links}${ferramentas}</div>` : ""}
    ${p.notas ? `<p>${esc(p.notas)}</p>` : ""}
    <nav class="abas">${ABAS.map(([id, rotulo]) => `<button class="aba ${estado.aba === id ? "ativa" : ""}" data-acao="aba" data-aba="${id}">${rotulo}</button>`).join("")}</nav>
    <section id="conteudo"><div class="dica">Carregando…</div></section>`;
}

async function carregarAba(forcar = false) {
  const id = estado.atual;
  const conteudo = () => $("#conteudo");
  if (!id || !conteudo()) return;
  const pedidos = [];
  if (!estado.fluxo || forcar) pedidos.push(api(`/api/projetos/${id}/fluxo`).then((f) => (estado.fluxo = f)));
  pedidos.push(api(`/api/execucoes?projeto=${id}`).then((e) => (estado.execucoes = e)));
  if (estado.aba === "visao" && (!estado.github || forcar)) {
    pedidos.push(api(`/api/projetos/${id}/github${forcar ? "?forcar=1" : ""}`).then((g) => (estado.github = g)));
  }
  if (estado.aba === "fluxo") pedidos.push(api(`/api/projetos/${id}/progresso?alvo=${encodeURIComponent(estado.alvoFluxo)}`).then((p) => (estado.progresso = p)));
  if (estado.aba === "cerebro") pedidos.push(api(`/api/projetos/${id}/cerebro`).then((c) => (estado.cerebro = c)));
  let uso = null;
  if (estado.aba === "uso") pedidos.push(api(`/api/uso?projeto=${id}`).then((u) => (uso = u)));
  try {
    await Promise.all(pedidos);
  } catch (erro) {
    aviso(erro.message, true);
  }
  if (id !== estado.atual || !conteudo()) return;
  const render = { visao: renderVisao, cerebro: renderCerebro, fluxo: renderFluxo, execucoes: renderExecucoes, uso: () => renderUso(uso) }[estado.aba];
  render();
  renderLateral();
}

function faseDaIssue(issue) {
  if (issue.pr) return "revisar";
  if (issue.rotulos.some((r) => r.toLowerCase().includes("epic"))) return "plano";
  return "tarefa";
}

function execucaoNoAlvo(numeroAlvo) {
  return rodando().find((e) => e.alvo && Number(e.alvo.numero) === Number(numeroAlvo));
}

function responsavel(acao, numeroAlvo) {
  const ativa = execucaoNoAlvo(numeroAlvo);
  if (ativa) return `<span class="em-execucao">● ${esc(ativa.agente)}</span><span>${esc(ativa.titulo)}</span>`;
  const fase = estado.fluxo?.fases.find((f) => f.nome === acao);
  if (!fase) return "";
  const etapa = fase.etapas.find((e) => e.tipo === "ia");
  const quem = etapa ? etapa.executores.join(" → ") : fase.etapas.map((e) => e.tipo).join(" → ");
  return `<span class="fase">${esc(acao)}</span><span>${esc(quem)}</span>`;
}

function cartaoPr(pr) {
  const [revisao, classe] = REVISAO[pr.revisao] || [pr.revisao ? pr.revisao.toLowerCase() : "", ""];
  return `
    <div class="cartao">
      <div class="cartao-topo"><div class="cartao-titulo">${esc(pr.titulo)}</div></div>
      <div class="meta"><span>#${pr.numero}</span><span>${esc(pr.branch)}</span>${pr.autor ? `<span>${esc(pr.autor)}</span>` : ""}${pr.issue ? `<span>issue #${pr.issue}</span>` : ""}</div>
      <div class="selos">
        <span class="selo ${pr.checks}">checks: ${esc(pr.checks)}</span>
        ${revisao ? `<span class="selo ${classe}">${esc(revisao)}</span>` : ""}
        ${pr.rascunho ? `<span class="selo">rascunho</span>` : ""}
        ${pr.status ? `<span class="selo info">${esc(pr.status)}</span>` : ""}
      </div>
      <div class="responsavel">
        <div class="quem">${responsavel("revisar", pr.numero)}</div>
        <div class="botoes">
          <a class="botao mini" href="${esc(pr.url)}" target="_blank" rel="noopener">Abrir no GitHub</a>
          <button class="mini primario" data-acao="delegar" data-tipo="pr" data-numero="${pr.numero}">Delegar</button>
        </div>
      </div>
    </div>`;
}

function cartaoIssue(issue) {
  const temTarefa = estado.fluxo?.fases.some((f) => f.nome === "tarefa");
  return `
    <div class="cartao">
      <div class="cartao-titulo">${esc(issue.titulo)}</div>
      <div class="meta"><span>#${issue.numero}</span>${issue.responsaveis.map((r) => `<span>${esc(r)}</span>`).join("")}${issue.pr ? `<span>PR #${issue.pr}</span>` : ""}</div>
      <div class="selos">
        ${issue.bloqueio?.bloqueada ? `<span class="selo falhou" title="${esc(textoBloqueio(issue.bloqueio))}">bloqueada</span>` : ""}
        ${issue.bloqueia?.length ? `<span class="selo alerta">bloqueia ${issue.bloqueia.map((n) => `#${n}`).join(", ")}</span>` : ""}
        ${issue.status ? `<span class="selo info">${esc(issue.status)}</span>` : ""}
        ${issue.rotulos.map((r) => `<span class="selo">${esc(r)}</span>`).join("")}
      </div>
      ${issue.proxima ? `<div class="proxima proxima-${esc(issue.proxima.codigo)}"><span>Próxima ação</span>${esc(issue.proxima.texto)}</div>` : ""}
      <div class="responsavel">
        <div class="quem">${responsavel(faseDaIssue(issue), issue.numero)}</div>
        <div class="botoes">
          <a class="botao mini" href="${esc(issue.url)}" target="_blank" rel="noopener">Abrir</a>
          ${temTarefa && !issue.pr ? `<button class="mini" data-acao="iniciar-tarefa" data-numero="${issue.numero}">Iniciar no fluxo</button>` : ""}
          <button class="mini primario" data-acao="delegar" data-tipo="issue" data-numero="${issue.numero}">Delegar</button>
        </div>
      </div>
    </div>`;
}

function textoBloqueio(bloqueio) {
  const partes = [];
  if (bloqueio.por?.length) partes.push(`depende de ${bloqueio.por.map((n) => `#${n}`).join(", ")}`);
  if (bloqueio.rotulo) partes.push(`rótulo ${bloqueio.rotulo}`);
  return partes.join(" · ");
}

function normalizar(texto) {
  return String(texto ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function filtrarIssues(issues, filtro) {
  const termos = normalizar(filtro.busca).split(/\s+/).filter(Boolean);
  return issues.filter((issue) => {
    if (filtro.rotulo && !issue.rotulos.includes(filtro.rotulo)) return false;
    if (filtro.responsavel === "-" ? issue.responsaveis.length : filtro.responsavel && !issue.responsaveis.includes(filtro.responsavel)) return false;
    const bloqueada = Boolean(issue.bloqueio?.bloqueada);
    const situacao = {
      bloqueadas: bloqueada,
      livres: !bloqueada,
      "com-pr": Boolean(issue.pr),
      "sem-pr": !issue.pr,
    }[filtro.situacao];
    if (filtro.situacao && !situacao) return false;
    if (!termos.length) return true;
    const alvo = normalizar([`#${issue.numero}`, issue.titulo, issue.status, issue.proxima?.texto, ...issue.rotulos, ...issue.responsaveis].join(" "));
    return termos.every((termo) => alvo.includes(termo));
  });
}

function agruparIssues(issues, modo) {
  if (modo === "nenhum") return [["", issues]];
  const grupos = new Map();
  const chave = (issue) => (modo === "proxima" ? issue.proxima?.codigo || "iniciar" : issue.status || "Sem status");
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

function filtrosIssues(issues) {
  const f = estado.filtroIssues;
  const unicos = (lista) => [...new Set(lista)].sort((a, b) => a.localeCompare(b, "pt-BR")).map((v) => [v, v]);
  const rotulos = unicos(issues.flatMap((i) => i.rotulos));
  const responsaveis = [["-", "Sem responsável"], ...unicos(issues.flatMap((i) => i.responsaveis))];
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
      ${Object.keys(FILTRO_PADRAO).some((k) => k !== "agrupar" && f[k]) ? `<button class="mini" data-acao="limpar-filtros">Limpar</button>` : ""}
    </div>`;
}

function listaIssues(issues) {
  const filtradas = filtrarIssues(issues, estado.filtroIssues);
  if (!filtradas.length) return `<div class="vazio">${issues.length ? "Nenhuma issue com esses filtros" : "Nenhuma issue aberta"}</div>`;
  return agruparIssues(filtradas, estado.filtroIssues.agrupar)
    .map(([nome, grupo]) => `${nome ? `<h3 class="grupo">${esc(nome)} <span class="contador">${grupo.length}</span></h3>` : ""}${grupo.map(cartaoIssue).join("")}`)
    .join("");
}

function contagemIssues(issues) {
  const visiveis = filtrarIssues(issues, estado.filtroIssues).length;
  const bloqueadas = issues.filter((i) => i.bloqueio?.bloqueada).length;
  return `${visiveis === issues.length ? issues.length : `${visiveis} de ${issues.length}`}${bloqueadas ? ` · ${bloqueadas} bloqueada${bloqueadas > 1 ? "s" : ""}` : ""}`;
}

function renderIssues() {
  const issues = estado.github?.issues || [];
  const lista = $("#lista-issues");
  if (!lista) return;
  lista.innerHTML = listaIssues(issues);
  $("#contador-issues").textContent = contagemIssues(issues);
  const filtros = $("#filtros-issues");
  if (filtros) filtros.outerHTML = filtrosIssues(issues);
}

function renderVisao() {
  const g = estado.github || { prs: [], issues: [], erros: [] };
  const vazio = (texto) => `<div class="vazio">${texto}</div>`;
  const ativo = document.activeElement?.dataset?.filtro;
  const cursor = ativo === "busca" ? document.activeElement.selectionStart : null;
  $("#conteudo").innerHTML = `
    <div class="barra">
      <span>${g.atualizado ? `GitHub atualizado ${tempoRelativo(g.atualizado)} · cache de 1 min` : ""}</span>
      <button class="mini" data-acao="atualizar">Atualizar</button>
    </div>
    ${g.erros.length ? `<div class="erros">${g.erros.map(esc).join("<br>")}</div>` : ""}
    <div class="colunas">
      <div><h2>Pull requests abertos <span class="contador">${g.prs.length}</span></h2>${g.prs.map(cartaoPr).join("") || vazio("Nenhum PR aberto")}</div>
      <div><h2>Issues abertas <span class="contador" id="contador-issues">${contagemIssues(g.issues)}</span></h2>${g.issues.length ? filtrosIssues(g.issues) : ""}<div id="lista-issues">${listaIssues(g.issues)}</div></div>
    </div>`;
  if (ativo) {
    const campo = $(`[data-filtro="${ativo}"]`);
    campo?.focus();
    if (cursor !== null && campo) campo.setSelectionRange(cursor, cursor);
  }
}

function htmlFonte(fonte) {
  if (fonte.tipo === "execucao") return `<button class="chip" data-acao="ir-execucao" data-id="${esc(fonte.id)}">${esc(fonte.texto)}</button>`;
  if (fonte.url) return `<a class="chip" href="${esc(fonte.url)}" target="_blank" rel="noopener">${esc(fonte.texto)}</a>`;
  return `<span class="chip ${fonte.tipo === "arquivo" ? "arquivo" : "ferramenta"}">${esc(fonte.texto)}</span>`;
}

function registrosCerebro() {
  const f = estado.filtroCerebro;
  const termos = normalizar(f.busca).split(/\s+/).filter(Boolean);
  return (estado.cerebro?.registros || []).filter((r) => {
    if (f.tipo && r.tipo !== f.tipo) return false;
    if (f.situacao && r.situacao !== f.situacao) return false;
    const alvo = normalizar([r.titulo, r.texto, ...r.fontes].join(" "));
    return termos.every((t) => alvo.includes(t));
  });
}

function cartaoRegistro(r) {
  const tipos = estado.cerebro.tipos;
  return `
    <div class="cartao registro ${r.situacao === "resolvido" ? "resolvido" : ""}">
      <div class="cartao-topo">
        <div class="cartao-titulo">${esc(r.titulo)}</div>
        <div class="botoes">
          <button class="mini" data-acao="editar-registro" data-id="${r.id}">Editar</button>
          <button class="mini" data-acao="alternar-registro" data-id="${r.id}">${r.situacao === "aberto" ? "Resolver" : "Reabrir"}</button>
          <button class="mini perigo" data-acao="remover-registro" data-id="${r.id}" title="Remover">✕</button>
        </div>
      </div>
      <div class="selos"><span class="selo tipo-${esc(r.tipo)}">${esc(tipos[r.tipo] || r.tipo)}</span>${r.situacao === "resolvido" ? `<span class="selo ok">resolvido</span>` : ""}<span class="selo">${tempoRelativo(r.atualizado)}</span></div>
      ${r.texto ? `<p class="texto-registro">${esc(r.texto)}</p>` : ""}
      ${r.fontes_resolvidas.length ? `<div class="fontes"><span>Fontes</span>${r.fontes_resolvidas.map(htmlFonte).join("")}</div>` : ""}
    </div>`;
}

function listaCerebro() {
  const lista = registrosCerebro();
  if (!lista.length) return `<div class="vazio">${estado.cerebro.registros.length ? "Nenhum registro com esses filtros" : "Registre requisitos, decisões, riscos, dúvidas e aprendizados, sempre com a fonte (#issue, PR #n, link, arquivo ou exec:id)."}</div>`;
  return Object.entries(estado.cerebro.tipos)
    .map(([tipo, rotulo]) => {
      const grupo = lista.filter((r) => r.tipo === tipo).sort((a, b) => b.atualizado - a.atualizado);
      return grupo.length ? `<h2>${esc(rotulo)} <span class="contador">${grupo.length}</span></h2>${grupo.map(cartaoRegistro).join("")}` : "";
    })
    .join("");
}

function renderCerebro() {
  const c = estado.cerebro || { tipos: {}, registros: [] };
  const f = estado.filtroCerebro;
  const abertos = (tipo) => c.registros.filter((r) => r.tipo === tipo && r.situacao === "aberto").length;
  const ativo = document.activeElement?.dataset?.filtroCerebro;
  $("#conteudo").innerHTML = `
    <div class="barra">
      <div class="botoes">
        <button class="mini ${f.tipo ? "" : "primario"}" data-acao="filtrar-cerebro" data-tipo="">Todos</button>
        ${Object.entries(c.tipos).map(([tipo, rotulo]) => `<button class="mini ${f.tipo === tipo ? "primario" : ""}" data-acao="filtrar-cerebro" data-tipo="${tipo}">${esc(rotulo)}${abertos(tipo) ? ` · ${abertos(tipo)}` : ""}</button>`).join("")}
      </div>
      <button class="mini primario" data-acao="novo-registro">+ Novo registro</button>
    </div>
    <div class="filtros em-linha">
      <input type="search" data-filtro-cerebro="busca" placeholder="Buscar em títulos, textos e fontes…" value="${esc(f.busca)}">
      <select data-filtro-cerebro="situacao">${[["aberto", "Abertos"], ["resolvido", "Resolvidos"], ["", "Todos"]].map(([v, r]) => `<option value="${v}" ${v === f.situacao ? "selected" : ""}>${r}</option>`).join("")}</select>
    </div>
    <div id="lista-cerebro">${listaCerebro()}</div>
    <p class="dica">Ao delegar, marque “Incluir o segundo cérebro” para mandar ao agente as decisões, requisitos, riscos, dúvidas e aprendizados em aberto, priorizando os que citam a issue ou o PR.</p>`;
  if (ativo) $(`[data-filtro-cerebro="${ativo}"]`)?.focus();
}

function dialogoRegistro(registro) {
  const tipos = estado.cerebro.tipos;
  const r = registro || { tipo: estado.filtroCerebro.tipo || "decisao", titulo: "", texto: "", fontes: [], situacao: "aberto" };
  abrirDialogo(
    `<h3>${registro ? "Editar registro" : "Novo registro"}</h3>
    <div class="linha"><label>Tipo<select name="tipo">${Object.entries(tipos).map(([v, rotulo]) => `<option value="${v}" ${v === r.tipo ? "selected" : ""}>${esc(rotulo)}</option>`).join("")}</select></label>
    <label>Situação<select name="situacao"><option value="aberto" ${r.situacao === "aberto" ? "selected" : ""}>Aberto</option><option value="resolvido" ${r.situacao === "resolvido" ? "selected" : ""}>Resolvido</option></select></label></div>
    <label>Título<input name="titulo" value="${esc(r.titulo)}" required placeholder="Ex.: Usar só a biblioteca padrão do Python"></label>
    <label>Detalhe<textarea name="texto" rows="4" placeholder="O que foi decidido, por quê, impacto, alternativa descartada…">${esc(r.texto)}</textarea></label>
    <label>Fontes <span class="dica">uma por linha: #12, PR #8, https://…, docs/arquivo.md, exec:abc123</span><textarea name="fontes" rows="3">${esc(r.fontes.join("\n"))}</textarea></label>
    <div class="rodape-dialogo"><div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario">Salvar</button></div></div>`,
    async (form) => {
      await api(`/api/projetos/${estado.atual}/cerebro`, {
        metodo: "POST",
        corpo: { id: registro?.id, tipo: form.elements.tipo.value, situacao: form.elements.situacao.value, titulo: form.elements.titulo.value, texto: form.elements.texto.value, fontes: form.elements.fontes.value },
      });
      return () => carregarAba();
    },
  );
}

async function alterarRegistro(id, mudanca) {
  const registro = estado.cerebro.registros.find((r) => r.id === id);
  await api(`/api/projetos/${estado.atual}/cerebro`, { metodo: "POST", corpo: { ...registro, ...mudanca } });
  await carregarAba();
}

function rotuloExecutor(executor) {
  const detalhes = [executor.cli, executor.modelo].filter(Boolean).join(" ");
  return `${executor.nome}${detalhes && detalhes !== executor.nome ? ` · ${detalhes}` : ""}${executor.interativo ? " · terminal" : ""}`;
}

function htmlEtapa(fase, etapa) {
  if (etapa.tipo !== "ia") {
    return `<div class="etapa-outra"><span class="tipo">${esc(etapa.tipo)}</span><span>${esc(etapa.texto.slice(0, 160))}</span></div>`;
  }
  const disponiveis = estado.fluxo.executores;
  const opcoes = (atual) => {
    const lista = disponiveis.some((d) => d.nome === atual) ? disponiveis : [{ nome: atual }, ...disponiveis];
    return lista.map((d) => `<option value="${esc(d.nome)}" ${d.nome === atual ? "selected" : ""}>${esc(rotuloExecutor(d))}</option>`).join("");
  };
  const dados = `data-fase="${esc(fase.nome)}" data-indice="${etapa.indice}"`;
  const cadeia = etapa.executores
    .map((ex, posicao) => `
      <span class="executor">
        <select data-acao="trocar-executor" ${dados} data-posicao="${posicao}">${opcoes(ex)}</select>
        ${posicao > 0 ? `<button type="button" title="Subir prioridade" data-acao="subir-executor" ${dados} data-posicao="${posicao}">↑</button>` : ""}
        ${etapa.executores.length > 1 ? `<button type="button" title="Remover" data-acao="remover-executor" ${dados} data-posicao="${posicao}">✕</button>` : ""}
      </span>`)
    .join(`<span class="seta">→</span>`);
  return `<div class="etapa-ia"><span class="rotulo">IA</span>${cadeia}<button class="mini" title="Adicionar fallback" data-acao="adicionar-executor" ${dados}>+</button></div>`;
}

function renderFluxo() {
  const f = estado.fluxo;
  if (!f || !f.existe) {
    const outros = estado.projetos.filter((p) => p.id !== estado.atual && p.rotas);
    $("#conteudo").innerHTML = `
      <div class="vazio">
        <h3>Este projeto ainda não tem um workflow (rotas.json)</h3>
        <p>Informe o caminho do rotas.json em Editar ou copie o workflow de outro projeto. Arquivos que já existem não são sobrescritos.</p><br>
        ${outros.length ? `<div class="botoes" style="justify-content:center"><select id="origem-workflow" style="width:auto">${outros.map((p) => `<option value="${p.id}">${esc(p.nome)}</option>`).join("")}</select><button class="primario" data-acao="importar-workflow">Copiar workflow</button></div>` : ""}
      </div>`;
    return;
  }
  const ultima = (u) => (u ? `último: ${esc(u.executor)} · ${esc(u.status)} · ${esc((u.quando || "").replace("T", " "))}` : "ainda não rodou");
  const temRegras = f.fases.some((fase) => fase.depende.length || fase.criterios.length || fase.aprovacao);
  $("#conteudo").innerHTML = `
    <div class="barra"><span>A ordem da cadeia é a ordem de tentativa; o próximo só roda quando o anterior fica sem cota. As mudanças vão direto para o rotas.json e valem também para o <code>ia</code> no terminal.</span><button class="mini" data-acao="recarregar-fluxo">Recarregar</button></div>
    <div class="alvo-fluxo">
      <label>Acompanhar etapas de<input id="alvo-fluxo" placeholder="nº da issue ou outro alvo" value="${esc(estado.alvoFluxo)}"></label>
      <button class="mini" data-acao="acompanhar-alvo">Ver</button>
      <span class="dica">${temRegras ? "Dependências, critérios e aprovações são guardados por alvo. Etapas sem argumento valem para o projeto todo." : "Use “Regras” numa etapa para definir dependências, critérios de conclusão e aprovação."}</span>
    </div>
    ${f.fases
      .map((fase) => `
      <article class="fase-cartao">
        <div><h3>${esc(fase.nome)}</h3><p>${esc(fase.descricao)}</p><div class="ultima">${ultima(fase.ultima)}</div>${htmlRegras(fase)}</div>
        <div class="etapas">
          ${fase.etapas.map((e) => htmlEtapa(fase, e)).join("")}
          ${fase.encadeia.length ? `<div class="etapa-outra"><span class="tipo">encadeia</span><span>${fase.encadeia.map(esc).join(" → ")}</span></div>` : ""}
        </div>
        <div class="rodar">
          ${fase.argumentos.map((a, i) => `<input placeholder="${esc(a)}" data-argumento="${esc(fase.nome)}" value="${i === 0 && /issue|alvo|numero|número/i.test(a) ? esc(estado.alvoFluxo) : ""}">`).join("")}
          <button class="mini" data-acao="rodar-acao" data-fase="${esc(fase.nome)}" data-simular="1">Simular</button>
          <button class="mini primario ${estado.progresso[fase.nome]?.status === "bloqueada" ? "bloqueado" : ""}" data-acao="rodar-acao" data-fase="${esc(fase.nome)}" ${estado.progresso[fase.nome]?.pendentes.length ? `title="Depende de ${esc(estado.progresso[fase.nome].pendentes.join(", "))}"` : ""}>${fase.terminal ? "Abrir no terminal" : "Rodar"}</button>
        </div>
      </article>`)
      .join("")}`;
}

const STATUS_ETAPA = { pendente: ["pendente", ""], bloqueada: ["bloqueada", "falhou"], concluida: ["concluída", "ok"], aprovada: ["aprovada", "ok"] };

function htmlRegras(fase) {
  const p = estado.progresso[fase.nome] || { status: "pendente", pendentes: [], criterios: [] };
  const [rotulo, classe] = STATUS_ETAPA[p.status] || [p.status, ""];
  const aguardando = fase.aprovacao && p.status === "concluida";
  const dados = `data-fase="${esc(fase.nome)}"`;
  if (!fase.depende.length && !fase.criterios.length && !fase.aprovacao && p.status === "pendente") {
    return `<div class="regras"><div class="botoes"><button class="mini" data-acao="regras-etapa" ${dados}>Regras</button></div></div>`;
  }
  return `
    <div class="regras">
      <div class="selos">
        <span class="selo ${classe}">${esc(rotulo)}${aguardando ? " · aguardando aprovação" : ""}</span>
        ${fase.aprovacao ? `<span class="selo info">pede aprovação</span>` : ""}
        ${fase.depende.map((d) => `<span class="selo ${p.pendentes.includes(d) ? "alerta" : ""}">depois de ${esc(d)}</span>`).join("")}
      </div>
      ${p.criterios.length ? `<ul class="criterios">${p.criterios.map((c) => `<li><label class="check"><input type="checkbox" data-acao="criterio" ${dados} data-criterio="${esc(c.texto)}" ${c.ok ? "checked" : ""} ${p.status === "pendente" || p.status === "bloqueada" ? "" : "disabled"}> ${esc(c.texto)}</label></li>`).join("")}</ul>` : ""}
      <div class="botoes">
        ${p.status === "pendente" || p.status === "bloqueada" ? `<button class="mini" data-acao="etapa" data-operacao="concluir" ${dados} ${p.pode_concluir ? "" : "disabled"} title="${p.pendentes.length ? `Conclua antes: ${esc(p.pendentes.join(", "))}` : "Marque todos os critérios"}">Concluir</button>` : ""}
        ${p.pode_aprovar ? `<button class="mini primario" data-acao="etapa" data-operacao="aprovar" ${dados}>Aprovar</button>` : ""}
        ${p.status === "concluida" || p.status === "aprovada" ? `<button class="mini" data-acao="etapa" data-operacao="reabrir" ${dados}>Reabrir</button>` : ""}
        <button class="mini" data-acao="regras-etapa" ${dados}>Regras</button>
      </div>
    </div>`;
}

async function alterarEtapa(fase, operacao, extra = {}) {
  estado.progresso = await api(`/api/projetos/${estado.atual}/progresso`, { metodo: "POST", corpo: { alvo: estado.alvoFluxo, acao: fase, operacao, ...extra } });
  renderFluxo();
}

function dialogoRegras(nome) {
  const fase = estado.fluxo.fases.find((f) => f.nome === nome);
  const outras = estado.fluxo.fases.filter((f) => f.nome !== nome);
  abrirDialogo(
    `<h3>Regras da etapa ${esc(nome)}</h3>
    <div class="campo"><span class="rotulo-campo">Só pode rodar depois de</span>
      <div class="opcoes-dependencia">${outras.map((f) => `<label class="check"><input type="checkbox" name="depende" value="${esc(f.nome)}" ${fase.depende.includes(f.nome) ? "checked" : ""}> ${esc(f.nome)}</label>`).join("") || `<span class="dica">Não há outras etapas</span>`}</div>
    </div>
    <label>Critérios de conclusão <span class="dica">um por linha</span><textarea name="criterios" rows="4" placeholder="Testes passam&#10;PR aberto com descrição">${esc(fase.criterios.join("\n"))}</textarea></label>
    <label class="check"><input type="checkbox" name="aprovacao" ${fase.aprovacao ? "checked" : ""}> Pede aprovação do autor depois de concluída</label>
    <p class="dica">Fica gravado no rotas.json (chaves <code>depende</code>, <code>criterios</code> e <code>aprovacao</code>), que o fluxo.py ignora.</p>
    <div class="rodape-dialogo"><div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario">Salvar</button></div></div>`,
    async (form) => {
      estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo/regras`, {
        metodo: "PUT",
        corpo: { acao: nome, depende: $$("input[name=depende]:checked", form).map((i) => i.value), criterios: form.elements.criterios.value.split("\n"), aprovacao: form.elements.aprovacao.checked },
      });
      return () => carregarAba();
    },
  );
}

function resumoUso(uso) {
  if (!uso) return "";
  if (uso.entrada !== undefined) {
    const total = (uso.entrada || 0) + (uso.cache_lido || 0) + (uso.cache_criado || 0);
    return `${numero(total)} entrada · ${numero(uso.saida)} saída${uso.custo ? ` · US$ ${Number(uso.custo).toFixed(3)}` : ""}`;
  }
  return uso.prompt_caracteres ? `prompt de ${numero(uso.prompt_caracteres)} caracteres` : "";
}

function renderExecucoes() {
  const lista = estado.execucoes;
  const aberta = lista.find((e) => e.id === estado.aberta);
  $("#conteudo").innerHTML = `
    <div class="execucoes">
      <div class="lista-exec">
        ${lista
          .map((e) => `
          <button class="item-exec ${e.id === estado.aberta ? "aberta" : ""}" data-acao="abrir-execucao" data-id="${e.id}">
            <div><span class="status-ponto ${esc(e.status)}"></span><strong>${esc(e.titulo)}</strong></div>
            <div class="meta"><span>${esc(e.agente)}</span><span>${esc(e.status)}</span><span>${duracao(e)}</span><span>${tempoRelativo(e.inicio)}</span></div>
          </button>`)
          .join("") || `<div class="vazio">Nenhuma execução ainda</div>`}
      </div>
      <div class="log-painel">
        ${aberta ? `
          <div class="log-topo">
            <div><strong>${esc(aberta.titulo)}</strong><div class="meta"><span>${esc(aberta.agente)}</span><span id="status-aberta">${esc(aberta.status)}</span><span id="uso-aberta">${esc(resumoUso(aberta.uso))}</span></div></div>
            ${aberta.status === "rodando" ? `<button class="mini perigo" data-acao="cancelar-execucao" data-id="${aberta.id}">Cancelar</button>` : ""}
          </div>
          <pre id="log"></pre>` : `<div class="vazio" style="margin:16px">Selecione uma execução para ver o log</div>`}
      </div>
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
  const noFim = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
  if (dados.linhas.length) log.textContent += (estado.cursor ? "\n" : "") + dados.linhas.join("\n");
  estado.cursor = dados.proximo;
  if (noFim) log.scrollTop = log.scrollHeight;
  $("#status-aberta").textContent = dados.status;
  $("#uso-aberta").textContent = resumoUso(dados.uso);
  const indice = estado.execucoes.findIndex((e) => e.id === id);
  if (indice >= 0 && estado.execucoes[indice].status !== dados.status) {
    estado.execucoes[indice] = { ...estado.execucoes[indice], ...dados, linhas: undefined };
    renderLateral();
    renderExecucoes();
  }
}

function tabelaUso(linhas) {
  if (!linhas.length) return `<div class="vazio">Nenhuma execução delegada pelo app ainda</div>`;
  return `<table><thead><tr><th>Agente</th><th class="num">Execuções</th><th class="num">OK</th><th class="num">Pulos (cota)</th><th class="num">Tokens entrada</th><th class="num">Cache lido</th><th class="num">Saída</th><th class="num">Prompt médio</th><th class="num">Custo</th></tr></thead><tbody>
    ${linhas
      .map((l) => `<tr><td>${esc(l.agente)}</td><td class="num">${l.execucoes}</td><td class="num">${l.ok}</td><td class="num">${l.pulos}</td><td class="num">${numero(l.entrada + l.cache_criado)}</td><td class="num">${numero(l.cache_lido)}</td><td class="num">${numero(l.saida)}</td><td class="num">${l.execucoes ? numero(Math.round(l.prompt_caracteres / l.execucoes)) : 0} car.</td><td class="num">${l.custo ? `US$ ${l.custo.toFixed(3)}` : "—"}</td></tr>`)
      .join("")}</tbody></table>`;
}

function renderUso(uso) {
  const fluxo = estado.fluxo?.uso || [];
  $("#conteudo").innerHTML = `
    <h2>Delegações feitas pelo app</h2>
    ${tabelaUso(uso || [])}
    <p class="dica">Tokens e custo só aparecem para o Claude Code (saída stream-json). Codex e Antigravity mostram o tamanho do prompt enviado.</p><br>
    <h2>Execuções do fluxo (.ai/logs/fluxo.jsonl)</h2>
    ${fluxo.length ? `<table><thead><tr><th>Executor</th><th>Status</th><th class="num">Vezes</th></tr></thead><tbody>${fluxo.map((l) => `<tr><td>${esc(l.executor)}</td><td>${esc(l.status)}</td><td class="num">${l.total}</td></tr>`).join("")}</tbody></table>` : `<div class="vazio">Sem registros do fluxo neste projeto</div>`}`;
}

async function renderUsoGeral() {
  estado.atual = null;
  renderLateral();
  const uso = await api("/api/uso");
  $("#principal").innerHTML = `<header class="cabecalho"><div><h1>Uso geral</h1><div class="sub">Todas as delegações feitas pelo app, em todos os projetos</div></div></header><br>${tabelaUso(uso)}`;
}

function abrirDialogo(html, aoEnviar, aoAbrir) {
  const dialogo = $("#dialogo");
  const formulario = $("#formulario");
  formulario.innerHTML = html;
  let enviando = false;
  formulario.onsubmit = async (evento) => {
    evento.preventDefault();
    if (enviando) return;
    enviando = true;
    const botoes = $$("button:not([type=button])", formulario);
    botoes.forEach((b) => (b.disabled = true));
    try {
      const depois = await aoEnviar(formulario);
      if (depois === false) return;
      dialogo.close();
      if (typeof depois === "function") tentar(depois)();
    } catch (erro) {
      aviso(erro.message, true);
    } finally {
      enviando = false;
      botoes.forEach((b) => (b.disabled = false));
    }
  };
  dialogo.showModal();
  if (aoAbrir) aoAbrir(formulario);
}

function linhaLink(link = { rotulo: "", url: "" }, automatico = false) {
  const marca = automatico ? ` data-auto="1"` : "";
  return `<div class="par"><input name="rotulo" placeholder="Rótulo (ex.: Figma)" value="${esc(link.rotulo)}"${marca}><input name="url" placeholder="https://…" value="${esc(link.url)}"${marca}><button type="button" class="mini" data-acao="remover-linha">✕</button></div>`;
}

function aplicarLinks(form, links, substituirAutomaticos) {
  const caixa = $("#links", form);
  for (const linha of $$(".par", caixa)) {
    const campos = $$("input", linha);
    const vazia = campos.every((c) => !c.value.trim());
    const automatica = campos.every((c) => c.dataset.auto);
    if (vazia || (substituirAutomaticos && automatica)) linha.remove();
  }
  const existentes = new Set($$("[name=url]", caixa).map((c) => c.value.trim().replace(/\/$/, "").toLowerCase()));
  let novos = 0;
  for (const link of links) {
    const chave = link.url.replace(/\/$/, "").toLowerCase();
    if (existentes.has(chave)) continue;
    existentes.add(chave);
    caixa.insertAdjacentHTML("beforeend", linhaLink(link, true));
    novos += 1;
  }
  if (!$(".par", caixa)) caixa.insertAdjacentHTML("beforeend", linhaLink());
  return novos;
}

function juntarFerramentas(form, ferramentas) {
  const campo = form.elements.ferramentas;
  const atuais = campo.value.split(",").map((f) => f.trim()).filter(Boolean);
  const juntas = [...atuais, ...ferramentas.filter((f) => !atuais.some((a) => a.toLowerCase() === f.toLowerCase()))];
  campo.value = juntas.join(", ");
}

function dialogoProjeto(projeto) {
  const p = projeto || { nome: "", caminho: "", repositorio: "", projeto_github: null, rotas: "", links: [], ferramentas: [], notas: "" };
  const github = p.projeto_github || { dono: "", numero: "" };
  abrirDialogo(
    `<h3>${projeto ? "Editar projeto" : "Novo projeto"}</h3>
    <div class="campo">
      <span class="rotulo-campo">Pasta local</span>
      <div class="pasta">
        <div class="campo-com-botao">
          <input name="caminho" required value="${esc(p.caminho)}" placeholder="Escolha a pasta do projeto" autocomplete="off">
          <button type="button" class="botao-interno" data-acao="escolher-pasta" title="Abrir o explorador de arquivos">${ICONE_PASTA}<span>Procurar</span></button>
        </div>
        <button type="button" class="destaque" data-acao="detectar">${ICONE_DETECTAR}<span>Detectar</span></button>
      </div>
      <span class="dica" id="estado-deteccao">${projeto ? "" : "Escolha a pasta para liberar os outros campos."}</span>
    </div>
    <fieldset id="campos-projeto" ${projeto ? "" : "disabled"}>
      ${!projeto && estado.projetos.length ? `<label>Usar como base (copia ferramentas e links fixos do workflow)<select name="base"><option value="">Nenhum</option>${estado.projetos.map((b) => `<option value="${b.id}">${esc(b.nome)}</option>`).join("")}</select></label>` : ""}
      <div class="linha"><label>Nome<input name="nome" required value="${esc(p.nome)}"></label><label>Repositório GitHub (dono/nome)<input name="repositorio" value="${esc(p.repositorio)}"></label></div>
      <div class="linha-3"><label>GitHub Project: dono<input name="github_dono" value="${esc(github.dono)}"></label><label>GitHub Project: número<input name="github_numero" value="${esc(github.numero)}"></label><label>rotas.json (relativo)<input name="rotas" value="${esc(p.rotas)}" placeholder="scripts/ia/rotas.json"></label></div>
      <span class="rotulo-campo">Links do workflow</span>
      <div id="links">${(p.links.length ? p.links : [undefined]).map(linhaLink).join("")}</div>
      <div><button type="button" class="mini" data-acao="adicionar-linha">+ link</button></div>
      <label>Ferramentas (separadas por vírgula)<input name="ferramentas" value="${esc(p.ferramentas.join(", "))}" placeholder="Claude Code, Antigravity CLI, Codex CLI, Figma, Spec Kit"></label>
      <label>Notas<textarea name="notas" rows="2">${esc(p.notas)}</textarea></label>
    </fieldset>
    <div class="rodape-dialogo">
      ${projeto ? `<button type="button" class="perigo" data-acao="remover-projeto">Remover do app</button>` : ""}
      <div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario" id="salvar-projeto" ${projeto ? "" : "disabled"}>Salvar</button></div>
    </div>`,
    async (form) => {
      const valor = (nome) => form.elements[nome].value;
      const salvo = await api("/api/projetos", {
        metodo: "POST",
        corpo: {
          id: projeto?.id,
          nome: valor("nome"),
          caminho: valor("caminho"),
          repositorio: valor("repositorio"),
          rotas: valor("rotas"),
          projeto_github: { dono: valor("github_dono"), numero: valor("github_numero") },
          links: $$(".par", form).map((linha) => ({ rotulo: $("[name=rotulo]", linha).value, url: $("[name=url]", linha).value })),
          ferramentas: valor("ferramentas").split(","),
          notas: valor("notas"),
        },
      });
      aviso("Projeto salvo");
      return async () => {
        estado.projetos = (await api("/api/estado")).projetos;
        await selecionar(salvo.id);
      };
    },
    (form) => {
      form.addEventListener("input", (evento) => delete evento.target.dataset.auto);
      form.elements.base?.addEventListener("change", (evento) => {
        const base = estado.projetos.find((b) => b.id === evento.target.value);
        if (!base) return;
        juntarFerramentas(form, base.ferramentas);
        const repositorio = (base.repositorio || "").toLowerCase();
        const fixos = base.links.filter((l) => !repositorio || !l.url.toLowerCase().includes(repositorio));
        const novos = aplicarLinks(form, fixos, false);
        aviso(`Base ${base.nome}: ${base.ferramentas.length} ferramenta(s) e ${novos} link(s) adicionados`);
      });
      form.elements.caminho.addEventListener("keydown", (evento) => {
        if (evento.key !== "Enter") return;
        evento.preventDefault();
        tentar(acoes.detectar)();
      });
    },
  );
}

function liberarCamposDoProjeto(form) {
  $("#campos-projeto", form).disabled = false;
  $("#salvar-projeto", form).disabled = false;
}

function preencherDetectado(form, campo, valor) {
  const elemento = form.elements[campo];
  if (!valor || (elemento.value && !elemento.dataset.auto)) return;
  elemento.value = valor;
  elemento.dataset.auto = "1";
}

function dialogoDelegar(tipo, numeroAlvo) {
  const lista = tipo === "pr" ? estado.github.prs : estado.github.issues;
  const item = lista.find((i) => i.numero === Number(numeroAlvo));
  const alvo = { tipo, numero: item.numero, titulo: item.titulo, url: item.url };
  const tarefas = Object.entries(estado.tarefas).filter(([, t]) => t.alvo === tipo || t.alvo === "qualquer");
  const agentes = Object.entries(estado.agentes);
  let contextoCerebro = "";
  abrirDialogo(
    `<h3>Delegar ${tipo === "pr" ? "PR" : "issue"} #${item.numero}</h3>
    <p>${esc(item.titulo)}</p>
    <label>Tarefa<select name="tarefa">${tarefas.map(([id, t]) => `<option value="${id}">${esc(t.rotulo)}${t.modo === "leitura" ? " (somente leitura)" : ""}</option>`).join("")}</select></label>
    <div class="linha"><label>Agente<select name="agente">${agentes.map(([id, a]) => `<option value="${id}">${esc(a.rotulo || id)}</option>`).join("")}</select></label><label>Modelo<select name="modelo"></select></label></div>
    <label class="check"><input type="checkbox" name="fallback" checked> Fallback automático quando acabar a cota <span class="dica" id="cadeia"></span></label>
    <label class="check"><input type="checkbox" name="cerebro"> Incluir o segundo cérebro <span class="dica" id="tamanho-cerebro"></span></label>
    <label>Instruções extras (opcional)<textarea name="extra" rows="3" placeholder="Ex.: ignore os avisos de lint em arquivos gerados"></textarea></label>
    <label>Prompt que será enviado <span class="dica" id="tamanho"></span></label>
    <div class="previa" id="previa"></div>
    <div class="rodape-dialogo"><div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario">Enviar ao agente</button></div></div>`,
    async (form) => {
      const execucao = await api(`/api/projetos/${estado.atual}/delegar`, {
        metodo: "POST",
        corpo: { tarefa: form.elements.tarefa.value, alvo, agente: form.elements.agente.value, modelo: form.elements.modelo.value, fallback: form.elements.fallback.checked, extra: form.elements.extra.value, cerebro: form.elements.cerebro.checked },
      });
      aviso(`Enviado para ${execucao.agente}`);
      return async () => {
        estado.aba = "execucoes";
        estado.aberta = execucao.id;
        renderProjeto();
        await carregarAba();
      };
    },
    (form) => {
      const atualizar = () => {
        const agente = estado.agentes[form.elements.agente.value];
        const modeloAtual = form.elements.modelo.value;
        form.elements.modelo.innerHTML = agente.modelos.map((m) => `<option ${m === modeloAtual ? "selected" : ""}>${esc(m)}</option>`).join("");
        const reservas = (agente.fallback || []).filter((r) => !r.endsWith(":opus"));
        $("#cadeia").textContent = reservas.length ? `(depois: ${reservas.join(" → ")})` : "(sem reserva configurada)";
        const tarefa = estado.tarefas[form.elements.tarefa.value];
        let texto = tarefa.prompt;
        for (const chave of ["numero", "titulo", "url"]) texto = texto.split(`{${chave}}`).join(alvo[chave]);
        texto = [texto, form.elements.extra.value.trim(), form.elements.cerebro.checked ? contextoCerebro : ""].filter(Boolean).join("\n\n");
        $("#previa").textContent = texto || "(escreva o prompt em Instruções extras)";
        $("#tamanho").textContent = `· ${texto.length} caracteres ≈ ${Math.ceil(texto.length / 4)} tokens`;
      };
      api(`/api/projetos/${estado.atual}/cerebro/contexto?numero=${alvo.numero}`).then((c) => {
        contextoCerebro = c.texto;
        $("#tamanho-cerebro").textContent = c.texto ? `(${c.texto.split("\n").filter((l) => l.startsWith("- ")).length} registros)` : "(vazio)";
        form.elements.cerebro.checked = Boolean(c.texto);
        atualizar();
      }).catch(() => ($("#tamanho-cerebro").textContent = "(indisponível)"));
      const tarefaPadrao = tipo === "pr" ? "pr-revisar" : "issue-analisar";
      if (estado.tarefas[tarefaPadrao]) form.elements.tarefa.value = tarefaPadrao;
      form.elements.agente.value = tipo === "pr" ? "codex" in estado.agentes ? "codex" : agentes[0][0] : "claude" in estado.agentes ? "claude" : agentes[0][0];
      form.addEventListener("input", atualizar);
      atualizar();
      if (form.elements.agente.value === "claude") form.elements.modelo.value = "sonnet";
      atualizar();
    },
  );
}

function dialogoIniciarTarefa(numeroAlvo) {
  const issue = estado.github.issues.find((i) => i.numero === Number(numeroAlvo));
  const sugestao = issue.titulo.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\[[^\]]*\]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").split("-").slice(0, 4).join("-");
  const tipoSugerido = issue.rotulos.find((r) => /bug/i.test(r)) ? "fix" : issue.rotulos.find((r) => /docs/i.test(r)) ? "docs" : issue.rotulos.find((r) => /chore/i.test(r)) ? "chore" : "feat";
  const fase = estado.fluxo.fases.find((f) => f.nome === "tarefa");
  abrirDialogo(
    `<h3>Iniciar issue #${issue.numero} no fluxo</h3>
    <p>${esc(issue.titulo)}</p>
    <p class="dica">Roda <code>tarefa</code> do workflow do projeto (${esc(fase.etapas.flatMap((e) => e.executores).join(" → "))})${fase.terminal ? ", numa janela de terminal, porque a sessão é interativa" : ""}.</p>
    <div class="linha"><label>Tipo<select name="tipo">${["feat", "fix", "chore", "docs", "test", "refactor"].map((t) => `<option ${t === tipoSugerido ? "selected" : ""}>${t}</option>`).join("")}</select></label><label>Descrição curta<input name="descricao" value="${esc(sugestao)}"></label></div>
    <div class="rodape-dialogo"><div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario">Iniciar</button></div></div>`,
    async (form) => {
      return rodarAcao("tarefa", [String(issue.numero), form.elements.tipo.value, form.elements.descricao.value], false, false, String(issue.numero));
    },
  );
}

function dialogoAgentes() {
  abrirDialogo(
    `<h3>Agentes e modelos</h3>
    <p class="dica">Usados nas delegações feitas pelo app. <code>{modelo}</code> no comando vira <code>args_modelo</code> (some quando o modelo é "padrão"). <code>fallback</code> lista <code>agente</code> ou <code>agente:modelo</code>; opus nunca entra como reserva. <code>formato: claude-stream</code> lê tokens e custo. As rotas do fluxo de cada projeto ficam na aba Fluxo.</p>
    <textarea name="config" rows="22" spellcheck="false" style="font:12px/1.5 ui-monospace,Consolas,monospace">${esc(JSON.stringify(estado.agentes, null, 2))}</textarea>
    <div class="rodape-dialogo"><button type="button" data-acao="restaurar-agentes">Restaurar padrão</button><div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario">Salvar</button></div></div>`,
    async (form) => {
      let config;
      try {
        config = JSON.parse(form.elements.config.value);
      } catch {
        throw new Error("JSON inválido");
      }
      estado.agentes = await api("/api/agentes", { metodo: "PUT", corpo: config });
      aviso("Agentes salvos");
    },
  );
}

async function salvarCadeia(fase, indice, executores) {
  estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo`, { metodo: "PUT", corpo: { acao: fase, indice: Number(indice), executores } });
  renderFluxo();
  aviso(`${fase}: ${executores.join(" → ")}`);
}

function cadeiaDe(dados) {
  const fase = estado.fluxo.fases.find((f) => f.nome === dados.fase);
  return [...fase.etapas.find((e) => e.indice === Number(dados.indice)).executores];
}

async function rodarAcao(acao, argumentos, simular, forcar = false, alvo = estado.alvoFluxo) {
  let resposta;
  try {
    resposta = await api(`/api/projetos/${estado.atual}/fluxo/rodar`, { metodo: "POST", corpo: { acao, argumentos, simular, forcar, alvo } });
  } catch (erro) {
    if (erro.status !== 409) throw erro;
    abrirDialogo(
      `<h3>Etapa com dependência pendente</h3><p>${esc(erro.message)}</p>
      <div class="rodape-dialogo"><div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario">Rodar mesmo assim</button></div></div>`,
      async () => () => rodarAcao(acao, argumentos, simular, true, alvo),
    );
    return false;
  }
  if (resposta.terminal) {
    aviso(`Aberto no terminal: ${resposta.comando}`);
    return;
  }
  estado.aba = "execucoes";
  estado.aberta = resposta.execucao.id;
  renderProjeto();
  await carregarAba();
}

const acoes = {
  "novo-projeto": () => dialogoProjeto(null),
  "editar-projeto": () => dialogoProjeto(projetoAtual()),
  selecionar: (d) => selecionar(d.id),
  agentes: dialogoAgentes,
  "uso-geral": renderUsoGeral,
  fechar: () => $("#dialogo").close(),
  aba: (d) => {
    estado.aba = d.aba;
    renderProjeto();
    return carregarAba();
  },
  atualizar: () => carregarAba(true),
  "limpar-filtros": () => {
    estado.filtroIssues = { ...FILTRO_PADRAO, agrupar: estado.filtroIssues.agrupar };
    renderIssues();
  },
  "recarregar-fluxo": () => carregarAba(true),
  delegar: (d) => dialogoDelegar(d.tipo, d.numero),
  "iniciar-tarefa": (d) => dialogoIniciarTarefa(d.numero),
  "acompanhar-alvo": () => {
    estado.alvoFluxo = $("#alvo-fluxo").value.trim().replace(/^#/, "");
    return carregarAba();
  },
  etapa: (d) => alterarEtapa(d.fase, d.operacao),
  criterio: (d, alvo) => alterarEtapa(d.fase, "criterio", { criterio: d.criterio, valor: alvo.checked }),
  "regras-etapa": (d) => dialogoRegras(d.fase),
  "novo-registro": () => dialogoRegistro(null),
  "editar-registro": (d) => dialogoRegistro(estado.cerebro.registros.find((r) => r.id === d.id)),
  "alternar-registro": (d) => {
    const registro = estado.cerebro.registros.find((r) => r.id === d.id);
    return alterarRegistro(d.id, { situacao: registro.situacao === "aberto" ? "resolvido" : "aberto" });
  },
  "remover-registro": async (d) => {
    await api(`/api/projetos/${estado.atual}/cerebro/${d.id}`, { metodo: "DELETE" });
    await carregarAba();
  },
  "filtrar-cerebro": (d) => {
    estado.filtroCerebro.tipo = d.tipo;
    renderCerebro();
  },
  "ir-execucao": async (d) => {
    estado.aba = "execucoes";
    estado.aberta = d.id;
    renderProjeto();
    await carregarAba();
  },
  "abrir-execucao": (d) => {
    estado.aberta = d.id;
    renderExecucoes();
  },
  "cancelar-execucao": async (d) => {
    await api(`/api/execucoes/${d.id}/cancelar`, { metodo: "POST" });
    aviso("Cancelando…");
  },
  "rodar-acao": (d) => rodarAcao(d.fase, $$(`[data-argumento="${CSS.escape(d.fase)}"]`).map((i) => i.value), Boolean(d.simular)),
  "subir-executor": (d) => {
    const cadeia = cadeiaDe(d);
    const posicao = Number(d.posicao);
    [cadeia[posicao - 1], cadeia[posicao]] = [cadeia[posicao], cadeia[posicao - 1]];
    return salvarCadeia(d.fase, d.indice, cadeia);
  },
  "remover-executor": (d) => {
    const cadeia = cadeiaDe(d);
    cadeia.splice(Number(d.posicao), 1);
    return salvarCadeia(d.fase, d.indice, cadeia);
  },
  "adicionar-executor": (d) => {
    const cadeia = cadeiaDe(d);
    const livre = estado.fluxo.executores.find((e) => !cadeia.includes(e.nome) && !e.interativo) || estado.fluxo.executores[0];
    return salvarCadeia(d.fase, d.indice, [...cadeia, livre.nome]);
  },
  "importar-workflow": async () => {
    const resultado = await api(`/api/projetos/${estado.atual}/importar`, { metodo: "POST", corpo: { origem: $("#origem-workflow").value } });
    await carregarEstado();
    await selecionar(estado.atual);
    aviso(`${resultado.copiados.length} arquivo(s) copiado(s)`);
  },
  detectar: async () => {
    const form = $("#formulario");
    const caminho = form.elements.caminho.value.trim();
    const situacao = $("#estado-deteccao", form);
    if (!caminho) throw new Error("Escolha a pasta do projeto primeiro");
    situacao.textContent = "Detectando…";
    let dados;
    try {
      dados = await api(`/api/detectar?caminho=${encodeURIComponent(caminho)}`);
    } catch (erro) {
      situacao.textContent = erro.message;
      throw erro;
    }
    preencherDetectado(form, "nome", dados.nome);
    preencherDetectado(form, "repositorio", dados.repositorio);
    preencherDetectado(form, "rotas", dados.rotas);
    preencherDetectado(form, "notas", dados.notas);
    if (dados.projeto_github) {
      preencherDetectado(form, "github_dono", dados.projeto_github.dono);
      preencherDetectado(form, "github_numero", dados.projeto_github.numero);
    } else {
      preencherDetectado(form, "github_dono", dados.repositorio ? dados.repositorio.split("/")[0] : "");
    }
    if (!form.elements.ferramentas.value.trim() || form.elements.ferramentas.dataset.auto) {
      form.elements.ferramentas.value = "";
      juntarFerramentas(form, dados.ferramentas);
      form.elements.ferramentas.dataset.auto = "1";
    }
    const novos = aplicarLinks(form, dados.links, true);
    liberarCamposDoProjeto(form);
    const achados = [
      dados.repositorio && `repositório ${dados.repositorio}`,
      dados.rotas && "workflow",
      dados.projeto_github && `GitHub Project #${dados.projeto_github.numero}`,
      dados.ferramentas.length && `${dados.ferramentas.length} ferramenta(s)`,
      novos && `${novos} link(s)`,
      dados.notas && "notas do README",
    ].filter(Boolean);
    const avisoProjetos = !dados.projeto_github && dados.projetos_encontrados > 1 ? ` O repositório tem ${dados.projetos_encontrados} GitHub Projects; informe o número.` : "";
    situacao.textContent = (achados.length ? `Detectado: ${achados.join(", ")}. Revise e complete os campos.` : "Nada encontrado automaticamente. Preencha os campos à mão.") + avisoProjetos;
  },
  "escolher-pasta": async (d, botao) => {
    const form = $("#formulario");
    const situacao = $("#estado-deteccao", form);
    botao.disabled = true;
    situacao.textContent = "Escolha a pasta na janela do explorador de arquivos…";
    try {
      const { caminho } = await api(`/api/escolher-pasta?inicial=${encodeURIComponent(form.elements.caminho.value)}`);
      if (!caminho) {
        situacao.textContent = "Nenhuma pasta selecionada.";
        return;
      }
      form.elements.caminho.value = caminho;
      await acoes.detectar();
    } catch (erro) {
      situacao.textContent = erro.message;
      throw erro;
    } finally {
      botao.disabled = false;
    }
  },
  "adicionar-linha": () => $("#links").insertAdjacentHTML("beforeend", linhaLink()),
  "remover-linha": (d, alvo) => alvo.closest(".par").remove(),
  "remover-projeto": async () => {
    if (!confirm("Remover este projeto do app? Os arquivos da pasta não são tocados.")) return;
    await api(`/api/projetos/${estado.atual}`, { metodo: "DELETE" });
    $("#dialogo").close();
    estado.atual = null;
    await carregarEstado();
  },
  "restaurar-agentes": async () => {
    estado.agentes = await api("/api/agentes", { metodo: "DELETE" });
    $("#formulario").elements.config.value = JSON.stringify(estado.agentes, null, 2);
    aviso("Padrão restaurado");
  },
};

document.addEventListener("click", (evento) => {
  const alvo = evento.target.closest("[data-acao]");
  if (!alvo || alvo.tagName === "SELECT") return;
  const acao = acoes[alvo.dataset.acao];
  if (!acao) return;
  evento.preventDefault();
  tentar(acao)(alvo.dataset, alvo);
});

document.addEventListener("input", (evento) => {
  const filtroCerebro = evento.target.closest("[data-filtro-cerebro]");
  if (filtroCerebro) {
    estado.filtroCerebro[filtroCerebro.dataset.filtroCerebro] = filtroCerebro.value;
    $("#lista-cerebro").innerHTML = listaCerebro();
    return;
  }
  const campo = evento.target.closest("[data-filtro]");
  if (!campo) return;
  estado.filtroIssues[campo.dataset.filtro] = campo.value;
  if (campo.tagName === "INPUT") {
    $("#lista-issues").innerHTML = listaIssues(estado.github?.issues || []);
    $("#contador-issues").textContent = contagemIssues(estado.github?.issues || []);
  } else {
    renderIssues();
  }
});

document.addEventListener("change", (evento) => {
  const alvo = evento.target.closest("[data-acao='trocar-executor']");
  if (!alvo) return;
  const cadeia = cadeiaDe(alvo.dataset);
  cadeia[Number(alvo.dataset.posicao)] = alvo.value;
  tentar(salvarCadeia)(alvo.dataset.fase, alvo.dataset.indice, cadeia);
});

setInterval(
  tentar(async () => {
    if (!estado.atual || document.hidden) return;
    const aberta = estado.execucoes.find((e) => e.id === estado.aberta);
    if (estado.aba === "execucoes" && aberta?.status === "rodando") await acompanharExecucao();
    if (!rodando().length) return;
    estado.execucoes = await api(`/api/execucoes?projeto=${estado.atual}`);
    renderLateral();
    if (estado.aba === "visao" && estado.github) renderVisao();
    if (estado.aba === "execucoes" && !rodando().some((e) => e.id === estado.aberta) && aberta?.status === "rodando") renderExecucoes();
  }),
  1500,
);

tentar(carregarEstado)();
