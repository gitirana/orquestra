import { api } from "./api.js";
import { aviso } from "./aviso.js";
import { $, $$, esc, trocar } from "./dom.js";
import { estado, projetoAtual, trocarProjeto } from "./estado.js";
import { grupo } from "./fila.js";
import { nomeDoTema } from "./tema.js";
import { icone } from "../componentes/icones.js";
import { marcarAtualizacao } from "./atualizacao.js";

let abas = [];

export function configurarAbas(lista) {
  abas = lista;
}

const abaAtual = () => abas.find((aba) => aba.id === estado.aba);

const PROJETO_VAZIO = `
  <div class="vazio vazio-inicial">
    <h2>Nenhum projeto ainda</h2>
    <p>Escolha uma pasta local e dê um nome ao projeto. Você pode conectar o GitHub depois.</p>
    <button class="primario" data-acao="novo-projeto">Cadastrar projeto</button>
  </div>`;

const htmlFalha = (erro) => `
  <div class="faixa">Não foi possível mostrar esta aba: ${esc(erro.message)}<br>
  Se o orquestra foi atualizado, encerre o servidor antigo, rode <code>python app.py</code> de novo e recarregue a página.</div>`;

export async function carregarEstado() {
  Object.assign(estado, await api("/api/estado"));
  renderLateral();
  if (estado.atual && projetoAtual()) return;
  if (estado.projetos.length) return selecionar(estado.projetos[0].id);
  $("#principal").innerHTML = PROJETO_VAZIO;
}

function contagens(id) {
  const lista = estado.execucoes.filter((e) => e.projeto === id);
  return { atencao: lista.filter((e) => grupo(e) === "atencao").length, curso: lista.filter((e) => e.status === "rodando").length };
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
  const ativa = estado.atual && estado.aba === aba.id;
  const selo = aba.id !== "central" ? "" : avisos.atencao ? `<span class="aviso-aba" aria-label="${avisos.atencao} esperando você">${avisos.atencao}</span>` : "";
  return `<button class="aba ${aba.extra ? "extra" : ""} ${ativa ? "ativa" : ""}" data-acao="aba" data-aba="${aba.id}" data-foco="aba-${aba.id}" ${ativa ? 'aria-current="page"' : ""} ${estado.atual ? "" : "disabled"}>${icone(aba.icone)}<span class="rotulo-longo">${aba.rotulo}</span><span class="rotulo-curto">${aba.curto || aba.rotulo}</span>${selo}</button>`;
}

function htmlRodape(classe) {
  return `
    <button class="${classe}" data-acao="agentes">${icone("agentes")}Agentes e modelos</button>
    <button class="${classe}" data-acao="uso-geral">${icone("geral")}Uso geral</button>
    <button class="${classe}" data-acao="temas">${icone("tema")}Tema: ${nomeDoTema()}</button>`;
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
  const pedidos = [api(`/api/execucoes?projeto=${id}`).then((e) => { if (id === estado.atual && sessao === estado.sessao) estado.execucoes = e; })];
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
  if (!id || !aba || !$("#conteudo")) return;
  try {
    const resultados = await Promise.allSettled([...pedidosComuns(id, forcar), aba.carregar?.(id, forcar)]);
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
  if (!estado.atual) return;
  renderLateral();
  renderProjeto();
  $("#principal").scrollTop = 0;
  return carregarAba();
}

export function abrirExecucao(id) {
  estado.aberta = id;
  estado.detalheAberto = true;
  return abrirAba("central");
}

export const ACOES_NAVEGACAO = {
  selecionar: (d) => selecionar(d.id),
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
  if (evento.key !== "Escape" || $("dialog[open]")) return;
  if ($(".painel-menu:not([hidden])")) return fecharMenus(true);
  if (!estado.detalheAberto) return;
  estado.detalheAberto = false;
  renderAbaAtual();
}
