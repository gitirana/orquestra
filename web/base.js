export const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
export const $$ = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];
export const esc = (valor) => String(valor ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const normalizar = (texto) => String(texto ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
export const numero = (valor) => Number(valor || 0).toLocaleString("pt-BR");

export async function api(caminho, opcoes = {}) {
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
export function aviso(texto, erro = false) {
  const caixa = $("#aviso");
  caixa.textContent = texto;
  caixa.className = erro ? "erro" : "";
  caixa.hidden = false;
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => (caixa.hidden = true), erro ? 7000 : 4000);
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

export function tempoRelativo(segundos) {
  const diferenca = Date.now() / 1000 - segundos;
  if (diferenca < 60) return "agora";
  if (diferenca < 3600) return `há ${Math.floor(diferenca / 60)} min`;
  if (diferenca < 86400) return `há ${Math.floor(diferenca / 3600)} h`;
  return `há ${Math.floor(diferenca / 86400)} d`;
}

export function abrirDialogo(html, aoEnviar, aoAbrir) {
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
