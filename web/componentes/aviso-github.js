import { esc } from "../nucleo/dom.js";

const LIMITE_DO_ERRO = 140;

export function avisoGithub(github) {
  if (!github.erros.length) return "";
  return `<div class="faixa" role="status"><span><strong>O GitHub não respondeu por completo.</strong> ${github.erros.map((erro) => esc(erro.length > LIMITE_DO_ERRO ? `${erro.slice(0, LIMITE_DO_ERRO)}…` : erro)).join(" · ")}</span><button data-acao="atualizar">Tentar de novo</button></div>`;
}
