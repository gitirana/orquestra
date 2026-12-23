import { $, esc, trocar } from "../nucleo/dom.js";
import { estado, faseDoFluxo, rodando } from "../nucleo/estado.js";
import { GITHUB_VAZIO, carregarGithub } from "../nucleo/github.js";
import { cadeiaDeVozes, vozDaExecucao } from "../nucleo/vozes.js";
import { avisoGithub } from "../componentes/aviso-github.js";
import { icone } from "../componentes/icones.js";
import { linkExterno } from "../componentes/links.js";

const REVISAO = { APPROVED: "aprovado", CHANGES_REQUESTED: "mudanças pedidas", REVIEW_REQUIRED: "aguardando revisão" };
const CHECKS = { ok: "passaram", falhou: "falharam", pendente: "rodando", "sem checks": "não configurados" };

const execucaoDoPr = (pr) => rodando().find((e) => !e.simulada && [pr.numero, pr.issue].filter(Boolean).includes(e.alvo?.numero));

function resumoDoPr(pr) {
  const ativa = execucaoDoPr(pr);
  if (ativa) return { classe: "curso", icone: "curso", rotulo: "Em curso", texto: `${vozDaExecucao(ativa).nome} está trabalhando nele agora.` };
  if (pr.checks === "falhou") return { classe: "atencao", icone: "espera", rotulo: "Checks falharam", texto: "Os checks falharam. Corrija antes de pedir revisão.", tarefa: "pr-corrigir", acao: "Delegar a correção" };
  if (pr.revisao === "CHANGES_REQUESTED") return { classe: "atencao", icone: "espera", rotulo: "Pede mudanças", texto: "A revisão pediu mudanças.", tarefa: "pr-corrigir", acao: "Delegar a correção" };
  if (pr.rascunho) return { classe: "", icone: "prs", rotulo: "Rascunho", texto: "Ainda é um rascunho." };
  if (pr.checks === "pendente") return { classe: "", icone: "curso", rotulo: "Checks rodando", texto: "Os checks ainda estão rodando." };
  if (pr.revisao === "APPROVED") return { classe: "atencao", icone: "feito", rotulo: "Pronto para mesclar", texto: "Aprovado e com os checks em ordem. Falta só mesclar.", tarefa: "pr-concluir", acao: "Delegar o merge" };
  return { classe: "", icone: "prs", rotulo: "Falta revisar", texto: "Os checks estão em ordem. Falta revisar.", tarefa: "pr-revisar", acao: "Delegar a revisão" };
}

function linhaPr(pr) {
  const r = resumoDoPr(pr);
  const aberta = pr.numero === estado.prAberto;
  return `
    <button class="item ${r.classe} ${aberta ? "aberta" : ""}" data-acao="abrir-pr" data-numero="${pr.numero}" data-foco="pr-${pr.numero}" ${aberta ? 'aria-current="true"' : ""}>
      ${icone(r.icone)}
      <span class="item-corpo"><strong>${esc(pr.titulo)}</strong><span>#${pr.numero}${pr.issue ? ` · issue #${pr.issue}` : ""}</span></span>
      <span class="item-lado"><span class="item-situacao">${r.rotulo}</span></span>
    </button>`;
}

function detalhePr(pr) {
  const r = resumoDoPr(pr);
  const etapa = faseDoFluxo("revisar")?.etapas.find((e) => e.tipo === "ia");
  const ativa = execucaoDoPr(pr);
  const fatos = [
    ["Branch", `<code>${esc(pr.branch)}</code>`],
    ["Checks", CHECKS[pr.checks] || esc(pr.checks)],
    ["Revisão", REVISAO[pr.revisao] || "não pedida"],
    pr.autor && ["Autor", esc(pr.autor)],
    pr.status && ["Status no Project", esc(pr.status)],
    etapa && ["Quem revisa", esc(cadeiaDeVozes(etapa.executores).join(", depois "))],
  ].filter(Boolean);
  return `
    <div class="detalhe-topo"><span class="situacao">${linkExterno(pr.url, `Pull request #${pr.numero}`)}</span><button class="so-icone fechar-detalhe" data-acao="fechar-detalhe" aria-label="Fechar detalhe">${icone("fechar")}</button></div>
    <h2>${esc(pr.titulo)}</h2>
    <p class="explicacao">${esc(r.texto)}</p>
    <div class="botoes acoes">
      ${ativa ? `<button class="primario" data-acao="ir-execucao" data-id="${esc(ativa.id)}">Acompanhar execução</button>` : `<button class="primario" data-acao="delegar" data-tipo="pr" data-numero="${pr.numero}" data-tarefa="${r.tarefa || ""}">${r.acao || "Delegar a um agente"}</button>`}
      ${linkExterno(pr.url, "Abrir no GitHub", "botao")}
    </div>
    <dl class="fatos">${fatos.map(([nome, valor]) => `<div><dt>${nome}</dt><dd>${valor}</dd></div>`).join("")}</dl>`;
}

export function renderPrs() {
  const g = estado.github || GITHUB_VAZIO;
  if (!g.prs.some((p) => p.numero === estado.prAberto)) estado.prAberto = g.prs[0]?.numero ?? null;
  if (!$("#lista-prs")) {
    $("#conteudo").innerHTML = `
      <div id="faixa-prs"></div>
      <div class="duas-colunas">
        <section class="lista" id="lista-prs" aria-label="Pull requests abertos"></section>
        <section class="detalhe" id="detalhe" aria-label="Detalhe do pull request"></section>
      </div>`;
  }
  const pr = g.prs.find((p) => p.numero === estado.prAberto);
  const detalhe = $("#detalhe");
  detalhe.classList.toggle("aberto", Boolean(pr) && estado.detalheAberto);
  trocar($("#faixa-prs"), avisoGithub(g) || " ");
  trocar($("#lista-prs"), g.prs.map(linhaPr).join("") || `<div class="vazio">${g.erros.length ? "Os pull requests não carregaram." : "Nenhum pull request aberto."}</div>`);
  trocar(detalhe, pr ? detalhePr(pr) : `<div class="vazio">Quando um agente abrir um pull request, ele aparece aqui.</div>`);
}

export const ABA_PRS = { id: "prs", rotulo: "Pull requests", curto: "PRs", icone: "prs", carregar: carregarGithub, render: renderPrs };

export const ACOES_PRS = {
  "abrir-pr": (d) => {
    estado.prAberto = Number(d.numero);
    estado.detalheAberto = true;
    renderPrs();
  },
};
