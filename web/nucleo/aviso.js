import { $ } from "./dom.js";

const DURACAO_AVISO = 4000;
const DURACAO_ERRO = 7000;
let temporizador;

export function aviso(texto, erro = false) {
  const caixa = $("#aviso");
  caixa.textContent = texto;
  caixa.className = erro ? "erro" : "";
  caixa.hidden = false;
  clearTimeout(temporizador);
  temporizador = setTimeout(() => (caixa.hidden = true), erro ? DURACAO_ERRO : DURACAO_AVISO);
}

export function tentar(funcao) {
  return async (...argumentos) => {
    try {
      return await funcao(...argumentos);
    } catch (erro) {
      aviso(erro.message, true);
    }
  };
}
