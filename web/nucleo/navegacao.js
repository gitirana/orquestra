import { api } from "./api.js";
import { aviso } from "./aviso.js";
import { $, $$, esc } from "./dom.js";
import { estado, projetoAtual, rodando, trocarProjeto } from "./estado.js";
import { linkExterno } from "../componentes/links.js";
import { htmlNotas } from "../componentes/notas.js";
import { marcarAtualizacao } from "./atualizacao.js";

const LINKS_EM_DESTAQUE = 4;

let abas = [];

export function configurarAbas(lista) {
  abas = lista;
}

const abaAtual = () => abas.find((aba) => aba.id === estado.aba);

const PROJETO_VAZIO = `
  <div class="vazio">
    <h3>Nenhum projeto ainda</h3>
    <p>Cadastre um projeto com a pasta local, o repositório e os links do seu workflow.</p><br>
    <button class="primario" data-acao="novo-projeto">+ Novo projeto</button>
  </div>`;

const htmlFalha = (erro) => `
  <div class="erros">Não foi possível mostrar esta aba: ${esc(erro.message)}<br>
  Se o orquestra foi atualizado, encerre o servidor antigo, rode <code>python app.py</code> de novo e recarregue a página.</div>`;

export async function carregarEstado() {
  Object.assign(estado, await api("/api/estado"));
  renderLateral();
  if (estado.atual && projetoAtual()) return;
  if (estado.projetos.length) return selecionar(estado.projetos[0].id);
  $("#principal").innerHTML = PROJETO_VAZIO;
}

export function renderLateral() {
  $("#menu-movel").textContent = (projetoAtual()?.nome || "Projetos") + " ▾";
  $("#lista-projetos").innerHTML = estado.projetos
    .map((p) => {
      const ativos = rodando().filter((e) => e.projeto === p.id).length;
      return `<button class="item-projeto ${p.id === estado.atual ? "ativo" : ""}" data-acao="selecionar" data-id="${p.id}"><span>${esc(p.nome)}</span>${ativos ? `<span class="selo info">${ativos} rodando</span>` : ""}</button>`;
    })
    .join("");
}

export function selecionar(id) {
  trocarProjeto(id);
  renderLateral();
  renderProjeto();
  return carregarAba();
}

function htmlChips(destaques, outros, ferramentas) {
  if (!destaques.length && !ferramentas.length) return "";
  const gatilho = (menu, rotulo, total) => `<button type="button" class="chip menu" data-acao="alternar-menu" data-menu="${menu}" aria-expanded="false">${rotulo} (${total}) ▾</button>`;
  const painel = (menu, itens) => `<div class="painel-menu" id="menu-${menu}" hidden>${itens}</div>`;
  return `
    <div class="chips">
      ${destaques.map((l) => linkExterno(l.url, l.rotulo, "chip")).join("")}
      ${outros.length ? gatilho("links", "Mais links", outros.length) : ""}
      ${ferramentas.length ? gatilho("ferramentas", "Ferramentas", ferramentas.length) : ""}
    </div>
    ${outros.length ? painel("links", outros.map((l) => linkExterno(l.url, l.rotulo)).join("")) : ""}
    ${ferramentas.length ? painel("ferramentas", ferramentas.map((f) => `<span>${esc(f)}</span>`).join("")) : ""}`;
}

export function renderProjeto() {
  const p = projetoAtual();
  const destaques = p.links.slice(0, LINKS_EM_DESTAQUE);
  const outros = p.links.slice(LINKS_EM_DESTAQUE);
  const repositorio = p.repositorio ? ` · ${linkExterno(`https://github.com/${p.repositorio}`, p.repositorio)}` : "";
  $("#principal").innerHTML = `
    <header class="cabecalho">
      <div><h1>${esc(p.nome)}</h1><div class="sub">${esc(p.caminho)}${repositorio}</div></div>
      <div class="botoes">
        <span class="dica" id="ultima-atualizacao"></span>
        <button class="secundario" data-acao="atualizar" data-rotulo="Atualizar dados">Atualizar dados</button>
        <button class="secundario" data-acao="editar-projeto">Editar</button>
      </div>
    </header>
    ${htmlChips(destaques, outros, p.ferramentas)}
    ${htmlNotas(p.secoes)}
    <nav class="abas">${abas.map((aba) => `<button class="aba ${estado.aba === aba.id ? "ativa" : ""}" data-acao="aba" data-aba="${aba.id}">${aba.rotulo}</button>`).join("")}</nav>
    <section id="conteudo"><div class="dica">Carregando…</div></section>`;
  marcarAtualizacao();
}

function pedidosComuns(id, forcar) {
  const pedidos = [api(`/api/execucoes?projeto=${id}`).then((e) => (estado.execucoes = e))];
  if (!estado.fluxo || forcar) pedidos.push(api(`/api/projetos/${id}/fluxo`).then((f) => (estado.fluxo = f)));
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
  if (!id || !aba || !$("#conteudo")) return;
  try {
    await Promise.all([...pedidosComuns(id, forcar), aba.carregar?.(id, forcar)]);
  } catch (erro) {
    aviso(erro.message, true);
  }
  if (id !== estado.atual || aba !== abaAtual() || !$("#conteudo")) return;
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
  renderProjeto();
  return carregarAba();
}

export function abrirExecucao(id) {
  estado.aberta = id;
  return abrirAba("execucoes");
}

export const ACOES_NAVEGACAO = {
  selecionar: (d) => selecionar(d.id),
  aba: (d) => abrirAba(d.aba),
  atualizar: async (_, botao) => {
    botao.disabled = true;
    botao.textContent = "Atualizando…";
    try {
      await carregarAba(true);
    } finally {
      botao.disabled = false;
      botao.textContent = botao.dataset.rotulo || "Atualizar";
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

export function fecharMenus() {
  $$(".painel-menu:not([hidden])").forEach((painel) => {
    const menu = painel.id.replace("menu-", "");
    const botao = $(`[data-acao="alternar-menu"][data-menu="${menu}"]`);
    definirMenu(painel, botao, false);
  });
}

export function aoClicarFora(evento) {
  const alvo = evento.target;
  if (alvo.closest("[data-acao='alternar-menu']")) return;
  if (alvo.closest(".painel-menu") && !alvo.closest("[data-acao], a")) return;
  fecharMenus();
}

export function aoTeclarMenu(evento) {
  if (evento.key === "Escape") fecharMenus();
}
