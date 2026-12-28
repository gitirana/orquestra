import { api } from "./api.js";
import { aviso } from "./aviso.js";
import { $, $$, esc, trocar } from "./dom.js";
import { estado, projetoAtual, trocarProjeto } from "./estado.js";
import { grupo } from "./fila.js";
import { TEMAS, escolherTema, nomeDoTema } from "./tema.js";
import { icone } from "../componentes/icones.js";
import { marcarAtualizacao } from "./atualizacao.js";
import { abrirDialogo } from "../componentes/dialogo.js";
import { renderPainelAgentes } from "../componentes/painel-agentes.js";

const CHAVE_LATERAL = "orquestra.lateral";
export const ATALHOS_ABAS = {
  projetos: "P",
  central: "A",
  issues: "I",
  prs: "R",
  fluxo: "F",
  cerebro: "C",
  documentacao: "D",
  uso: "U",
};
let abas = [];
let aguardandoG = false;
let timerG = null;

export function configurarAbas(lista) {
  abas = lista;
}

const abaAtual = () => abas.find((aba) => aba.id === estado.aba);

const PROJETO_VAZIO = `
  <div class="vazio vazio-inicial">
    <h2>Nenhum projeto ainda</h2>
    <p>Escolha uma pasta local, ou comece uma ideia sem pasta e sem Git.</p>
    <div class="botoes">
      <button class="primario" data-acao="novo-projeto">Cadastrar projeto</button>
      <button data-acao="abrir-projetos">+ Nova ideia</button>
    </div>
  </div>`;

const htmlFalha = (erro) => `
  <div class="faixa">Não foi possível mostrar esta aba: ${esc(erro.message)}<br>
  Se o orquestra foi atualizado, encerre o servidor antigo, rode <code>python app.py</code> de novo e recarregue a página.</div>`;

export async function carregarEstado() {
  try {
    estado.lateralRecolhida = localStorage.getItem(CHAVE_LATERAL) === "1";
  } catch {
    estado.lateralRecolhida = false;
  }
  if (typeof document !== "undefined" && document.body) {
    document.body.classList.toggle("lateral-recolhida", estado.lateralRecolhida);
  }
  Object.assign(estado, await api("/api/estado"));
  renderLateral();
  if (estado.atual && projetoAtual()) return;
  if (estado.projetos.length) return selecionar(estado.projetos[0].id);
  if (estado.rascunhos?.length) return abrirAba("projetos");
  $("#principal").innerHTML = PROJETO_VAZIO;
}

function contagens(id) {
  const lista = estado.execucoes.filter((e) => e.projeto === id);
  const atencaoExecucoes = lista.filter((e) => grupo(e) === "atencao").length;
  const destaque = estado.orientacao?.projeto?.id === id ? estado.orientacao.destaque : null;
  const atencaoOrientacao = !atencaoExecucoes && destaque && ["risco", "decisao"].includes(destaque.prioridade) ? 1 : 0;
  return { atencao: atencaoExecucoes + atencaoOrientacao, curso: lista.filter((e) => e.status === "rodando").length };
}

function htmlSeletor() {
  const p = projetoAtual();
  const outros = estado.projetos.map((o) => `<button class="item-menu" data-acao="selecionar" data-id="${o.id}" ${o.id === estado.atual ? 'aria-current="true"' : ""}>${esc(o.nome)}</button>`).join("");
  return `
    <button type="button" class="seletor" data-acao="alternar-menu" data-menu="projetos" aria-expanded="false" aria-controls="menu-projetos" data-foco="seletor">
      <span><strong>${esc(p?.nome || "Escolher projeto")}</strong>${p?.repositorio ? `<small>${esc(p.repositorio)}</small>` : ""}</span>${icone("abrir", 16)}
    </button>
    <div class="painel-menu" id="menu-projetos" hidden>
      ${outros}
      <hr>
      ${p ? `<button class="item-menu" data-acao="editar-projeto">Editar ${esc(p.nome)}</button>` : ""}
      <button class="item-menu" data-acao="novo-projeto">Novo projeto</button>
    </div>`;
}

function botaoDaAba(aba, avisos) {
  const ativa = estado.aba === aba.id && (Boolean(estado.atual) || aba.id === "projetos");
  const selo = aba.id !== "central" ? "" : avisos.atencao ? `<span class="aviso-aba" aria-label="${avisos.atencao} esperando você">${avisos.atencao}</span>` : "";
  const habilitada = Boolean(estado.atual) || aba.id === "projetos";
  return `<button class="aba ${aba.extra ? "extra" : ""} ${ativa ? "ativa" : ""}" data-acao="aba" data-aba="${aba.id}" data-foco="aba-${aba.id}" title="${aba.rotulo}" ${ativa ? 'aria-current="page"' : ""} ${habilitada ? "" : "disabled"}>${icone(aba.icone)}<span class="rotulo-longo">${aba.rotulo}</span><span class="rotulo-curto">${aba.curto || aba.rotulo}</span>${selo}</button>`;
}

function htmlRodape(classe) {
  return `
    <button class="${classe}" data-acao="paleta-comandos" title="Comandos (Ctrl+K)">${icone("busca")}<span>Comandos (Ctrl+K)</span></button>
    <button class="${classe}" data-acao="agentes" title="Agentes e modelos">${icone("agentes")}<span>Agentes e modelos</span></button>
    <button class="${classe}" data-acao="uso-geral" title="Uso geral">${icone("geral")}<span>Uso geral</span></button>
    <button class="${classe}" data-acao="temas" title="Tema: ${nomeDoTema()}">${icone("tema")}<span>Tema: ${nomeDoTema()}</span></button>`;
}

export function renderLateral() {
  const avisos = contagens(estado.atual);
  document.title = avisos.atencao ? `(${avisos.atencao}) Orquestra` : "Orquestra";
  trocar($("#seletor-projeto"), htmlSeletor());
  trocar($("#menu-abas"), `
    ${abas.map((aba) => botaoDaAba(aba, avisos)).join("")}
    <button type="button" class="aba so-movel" data-acao="alternar-menu" data-menu="mais" aria-expanded="false" aria-controls="menu-mais" data-foco="mais">${icone("mais")}<span class="rotulo-curto">Mais</span></button>
    <div class="painel-menu" id="menu-mais" hidden>
      ${abas.filter((a) => a.extra).map((a) => `<button class="item-menu" data-acao="aba" data-aba="${a.id}">${icone(a.icone)}${a.rotulo}</button>`).join("")}
      ${htmlRodape("item-menu")}
    </div>`);
  trocar($("#rodape-lateral"), htmlRodape("aba"));
  renderPainelAgentes();
}

export function selecionar(id) {
  trocarProjeto(id);
  renderLateral();
  renderProjeto();
  return carregarAba();
}

const ESPERA = `<div class="esqueleto" aria-label="Carregando"><span></span><span></span><span></span><span></span></div>`;

export const htmlAtualizar = (extra = "") => `
  <div class="botoes">
    <span class="dica" id="ultima-atualizacao"></span>
    <button class="so-icone" data-acao="atualizar" aria-label="Atualizar dados" title="Atualizar dados">${icone("atualizar")}</button>
    ${extra}
  </div>`;

export function renderProjeto() {
  const aba = abaAtual();
  $("#principal").innerHTML = `
    ${aba.semTitulo ? "" : `<header class="topo"><h1>${esc(aba.rotulo)}</h1>${htmlAtualizar()}</header>`}
    <section id="conteudo" class="pagina-${aba.id}">${ESPERA}</section>`;
  marcarAtualizacao();
}

function pedidosComuns(id, forcar) {
  const sessao = estado.sessao;
  const pedidos = [
    api(`/api/execucoes?projeto=${id}`).then((e) => {
      if (id === estado.atual && sessao === estado.sessao) {
        estado.execucoes = e;
        estado.desconectado = false;
      }
    }),
    api(`/api/projetos/${id}/orientacao?alvo=${encodeURIComponent(estado.alvoFluxo)}`).then((o) => {
      if (id === estado.atual && sessao === estado.sessao) {
        estado.orientacao = o;
        estado.desconectado = false;
      }
    }),
  ];
  if (!estado.fluxo || forcar) pedidos.push(api(`/api/projetos/${id}/fluxo`).then((f) => { if (id === estado.atual && sessao === estado.sessao) estado.fluxo = f; }));
  return pedidos;
}

function renderAba(aba) {
  try {
    aba.render();
  } catch (erro) {
    $("#conteudo").innerHTML = htmlFalha(erro);
  }
}

export async function carregarAba(forcar = false) {
  const id = estado.atual;
  const aba = abaAtual();
  const sessao = estado.sessao;
  if (!aba || !$("#conteudo")) return;
  if (!id && aba.id !== "projetos") return;
  try {
    const pedidos = id ? [...pedidosComuns(id, forcar), aba.carregar?.(id, forcar)] : [aba.carregar?.(null, forcar)];
    const resultados = await Promise.allSettled(pedidos);
    const falha = resultados.find((r) => r.status === "rejected");
    if (falha) throw falha.reason;
  } catch (erro) {
    if (sessao === estado.sessao && aba === abaAtual()) aviso(erro.message, true);
  }
  if (sessao !== estado.sessao || aba !== abaAtual() || !$("#conteudo")) return;
  renderAba(aba);
  renderLateral();
  marcarAtualizacao();
}

export function renderAbaAtual() {
  const aba = abaAtual();
  if (aba && $("#conteudo")) renderAba(aba);
}

export function atualizarAbaAtual() {
  const aba = abaAtual();
  if (!aba || !$("#conteudo")) return;
  if (aba.atualizar) aba.atualizar();
  else renderAba(aba);
}

export function abrirAba(id) {
  estado.aba = id;
  if (!estado.atual && id !== "projetos") return;
  renderLateral();
  renderProjeto();
  $("#principal").scrollTop = 0;
  return carregarAba();
}

export function abrirExecucao(id) {
  estado.aberta = id;
  estado.visaoCentral = "execucoes";
  estado.detalheAberto = true;
  return abrirAba("central");
}

export function alternarLateral() {
  estado.lateralRecolhida = !estado.lateralRecolhida;
  if (typeof document !== "undefined" && document.body) {
    document.body.classList.toggle("lateral-recolhida", estado.lateralRecolhida);
  }
  try {
    localStorage.setItem(CHAVE_LATERAL, estado.lateralRecolhida ? "1" : "0");
  } catch {
    return;
  }
}

export function htmlAtalho(teclas) {
  if (!teclas?.length) return "";
  return `<span class="cmd-atalho">${teclas.map((t) => `<kbd class="kbd">${esc(t)}</kbd>`).join("")}</span>`;
}

export function opcoesPaleta() {
  return [
    ...abas.filter((a) => estado.atual || a.id === "projetos").map((a) => ({
      rotulo: `Ir para ${a.rotulo}`,
      atalho: ATALHOS_ABAS[a.id] ? ["G", ATALHOS_ABAS[a.id]] : null,
      executar: () => abrirAba(a.id),
    })),
    { rotulo: "Agentes e modelos", atalho: ["G", "M"], executar: () => $('[data-acao="agentes"]')?.click() },
    { rotulo: "Atualizar dados", atalho: ["R"], executar: () => carregarAba(true) },
    { rotulo: "Recolher / expandir barra lateral", atalho: ["["], executar: alternarLateral },
    ...estado.projetos.map((p) => ({ rotulo: `Abrir projeto · ${p.nome}`, categoria: "Projeto", executar: () => selecionar(p.id) })),
    ...(estado.rascunhos || []).map((r) => ({ rotulo: `Abrir rascunho · ${r.nome}`, categoria: "Rascunho", executar: () => { estado.rascunhoAberto = r.id; return abrirAba("projetos"); } })),
    ...TEMAS.map((t) => ({ rotulo: `Tema · ${t.nome}`, categoria: "Tema", executar: () => { escolherTema(t.id); renderLateral(); } })),
  ];
}

export function abrirPaleta() {
  const opcoes = opcoesPaleta();
  abrirDialogo(`
    <h3>Comandos</h3>
    <div class="paleta-dica">
      <span><kbd class="kbd">Ctrl</kbd><kbd class="kbd">K</kbd> abrir</span>
      <span><kbd class="kbd">↑</kbd><kbd class="kbd">↓</kbd> navegar</span>
      <span><kbd class="kbd">Enter</kbd> executar</span>
      <span><kbd class="kbd">Esc</kbd> fechar</span>
    </div>
    <input id="paleta-busca" placeholder="Buscar projeto, tela, ação ou atalho..." autocomplete="off">
    <div id="paleta-lista">${opcoes.map((o, i) => `
      <button type="button" class="cmd-item ${i === 0 ? "focado" : ""}" data-cmd-indice="${i}">
        <span>${esc(o.rotulo)}</span>
        ${o.atalho ? htmlAtalho(o.atalho) : (o.categoria ? `<span class="cmd-categoria">${esc(o.categoria)}</span>` : "")}
      </button>`).join("")}</div>
    <div class="rodape-dialogo"><button type="button" class="discreto" data-acao="fechar-dialogo">Fechar</button></div>`);
  const campo = $("#paleta-busca");
  const lista = $("#paleta-lista");
  const visiveis = () => $$("#paleta-lista .cmd-item").filter((b) => !b.hidden);
  const focarIndice = (indice) => {
    const itens = visiveis();
    $$("#paleta-lista .cmd-item.focado").forEach((b) => b.classList.remove("focado"));
    if (!itens.length) return;
    const alvo = itens[(indice + itens.length) % itens.length];
    alvo.classList.add("focado");
    alvo.scrollIntoView({ block: "nearest" });
  };
  const executarItem = (botao) => {
    if (!botao) return;
    $("#dialogo")?.close();
    opcoes[Number(botao.dataset.cmdIndice)].executar();
  };
  campo?.focus();
  campo?.addEventListener("input", () => {
    const q = campo.value.toLowerCase();
    $$("#paleta-lista .cmd-item").forEach((b) => { b.hidden = !b.textContent.toLowerCase().includes(q); });
    focarIndice(0);
  });
  campo?.addEventListener("keydown", (ev) => {
    const itens = visiveis();
    if (!itens.length) return;
    const atual = itens.findIndex((b) => b.classList.contains("focado"));
    if (ev.key === "ArrowDown") {
      ev.preventDefault();
      focarIndice(atual + 1);
    } else if (ev.key === "ArrowUp") {
      ev.preventDefault();
      focarIndice(atual <= 0 ? itens.length - 1 : atual - 1);
    } else if (ev.key === "Enter") {
      ev.preventDefault();
      executarItem(itens[Math.max(atual, 0)]);
    }
  });
  lista?.addEventListener("click", (ev) => executarItem(ev.target.closest("[data-cmd-indice]")));
}

export const ACOES_NAVEGACAO = {
  selecionar: (d) => selecionar(d.id),
  "abrir-projetos": () => abrirAba("projetos"),
  "alternar-lateral": () => alternarLateral(),
  "paleta-comandos": () => abrirPaleta(),
  aba: (d) => {
    estado.detalheAberto = false;
    return abrirAba(d.aba);
  },
  atualizar: async (_, botao) => {
    botao.disabled = true;
    botao.setAttribute("aria-busy", "true");
    try {
      await carregarAba(true);
    } finally {
      botao.disabled = false;
      botao.removeAttribute("aria-busy");
    }
  },
  "alternar-menu": (d, botao) => {
    const painel = $(`#menu-${d.menu}`);
    const abrir = painel.hidden;
    fecharMenus();
    if (abrir) definirMenu(painel, botao, true);
  },
};

function definirMenu(painel, botao, aberto) {
  painel.hidden = !aberto;
  botao.classList.toggle("aberto", aberto);
  botao.setAttribute("aria-expanded", String(aberto));
}

export function fecharMenus(devolverFoco = false) {
  $$(".painel-menu:not([hidden])").forEach((painel) => {
    const menu = painel.id.replace("menu-", "");
    const botao = $(`[data-acao="alternar-menu"][data-menu="${menu}"]`);
    definirMenu(painel, botao, false);
    if (devolverFoco) botao.focus();
  });
}

export function aoClicarFora(evento) {
  const alvo = evento.target;
  if (alvo.closest("[data-acao='alternar-menu']")) return;
  if (alvo.closest(".painel-menu") && !alvo.closest("[data-acao], a")) return;
  fecharMenus();
}

export function aoTeclarMenu(evento) {
  if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === "k") {
    evento.preventDefault();
    if ($("dialog[open]")) $("#dialogo").close();
    else abrirPaleta();
    return;
  }
  if ($("dialog[open]")) return;
  const tag = document.activeElement?.tagName;
  const emCampo = ["INPUT", "TEXTAREA", "SELECT"].includes(tag) || document.activeElement?.isContentEditable;
  if (!emCampo && !evento.ctrlKey && !evento.metaKey && !evento.altKey) {
    const tecla = evento.key.toLowerCase();
    if (aguardandoG) {
      clearTimeout(timerG);
      aguardandoG = false;
      if (tecla === "m") {
        evento.preventDefault();
        $('[data-acao="agentes"]')?.click();
        return;
      }
      const destino = abas.find((a) => ATALHOS_ABAS[a.id]?.toLowerCase() === tecla && (estado.atual || a.id === "projetos"));
      if (destino) {
        evento.preventDefault();
        abrirAba(destino.id);
        return;
      }
    }
    if (tecla === "g") {
      aguardandoG = true;
      clearTimeout(timerG);
      timerG = setTimeout(() => { aguardandoG = false; }, 1000);
      return;
    }
    if (tecla === "r") {
      evento.preventDefault();
      carregarAba(true);
      return;
    }
    if (evento.key === "[") {
      alternarLateral();
      return;
    }
  }
  if (evento.key !== "Escape") return;
  if ($(".painel-menu:not([hidden])")) return fecharMenus(true);
  if (!estado.detalheAberto) return;
  estado.detalheAberto = false;
  renderAbaAtual();
}
