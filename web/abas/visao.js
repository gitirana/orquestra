import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { tempoRelativo } from "../nucleo/formato.js";
import { linkExterno } from "../componentes/links.js";
import { responsavel } from "../componentes/responsavel.js";
import { contagemIssues, filtrosIssues, listaIssues } from "./issues.js";

const REVISAO = { APPROVED: ["aprovado", "ok"], CHANGES_REQUESTED: ["mudanças pedidas", "falhou"], REVIEW_REQUIRED: ["aguardando revisão", "pendente"] };
const GITHUB_VAZIO = { prs: [], issues: [], erros: [] };

function carregar(id, forcar) {
  if (estado.github && !forcar) return null;
  return api(`/api/projetos/${id}/github${forcar ? "?forcar=1" : ""}`).then((g) => (estado.github = g));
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
          ${linkExterno(pr.url, "Abrir no GitHub", "botao mini")}
          <button class="mini primario" data-acao="delegar" data-tipo="pr" data-numero="${pr.numero}">Delegar</button>
        </div>
      </div>
    </div>`;
}

const vazio = (texto) => `<div class="vazio">${texto}</div>`;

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

export function renderVisao() {
  const g = estado.github || GITHUB_VAZIO;
  const foco = focoAtual();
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
  restaurarFoco(foco);
}

export const ABA_VISAO = { id: "visao", rotulo: "Visão geral", carregar, render: renderVisao };
