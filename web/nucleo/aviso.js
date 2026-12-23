import { $ } from "./dom.js";

const DURACAO_AVISO = 4000;
const DURACAO_ERRO = 7000;
let temporizador;

function mostrar(texto, erro, duracao) {
  const caixa = $("#aviso");
  caixa.textContent = texto;
  caixa.className = erro ? "erro" : "";
  caixa.hidden = false;
  clearTimeout(temporizador);
  temporizador = setTimeout(() => (caixa.hidden = true), duracao);
  return caixa;
}

export function aviso(texto, erro = false) {
  mostrar(texto, erro, erro ? DURACAO_ERRO : DURACAO_AVISO);
}

export function avisoComDesfazer(texto, desfazer) {
  const caixa = mostrar(texto, false, DURACAO_ERRO);
  const botao = document.createElement("button");
  botao.type = "button";
  botao.textContent = "Desfazer";
  botao.onclick = () => {
    caixa.hidden = true;
    desfazer();
  };
  caixa.append(botao);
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
