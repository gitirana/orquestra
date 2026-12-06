import { aviso, tentar } from "../nucleo/aviso.js";
import { $, $$ } from "../nucleo/dom.js";

export const fecharDialogo = () => $("#dialogo").close();

export function rodapeDialogo(confirmar, { esquerda = "", atributos = "" } = {}) {
  return `<div class="rodape-dialogo">${esquerda}<div class="direita"><button type="button" data-acao="fechar">Cancelar</button><button class="primario" ${atributos}>${confirmar}</button></div></div>`;
}

function formularioLimpo() {
  const anterior = $("#formulario");
  const formulario = anterior.cloneNode(false);
  anterior.replaceWith(formulario);
  return formulario;
}

export function abrirDialogo(html, aoEnviar, aoAbrir) {
  const dialogo = $("#dialogo");
  const formulario = formularioLimpo();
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
  if (!dialogo.open) dialogo.showModal();
  if (aoAbrir) aoAbrir(formulario);
}

export const ACOES_DIALOGO = {
  fechar: fecharDialogo,
};
