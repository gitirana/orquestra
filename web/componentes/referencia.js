import { esc } from "../nucleo/dom.js";
import { linkExterno } from "./links.js";

export function htmlReferencia(referencia) {
  if (referencia.tipo === "execucao") return `<button class="chip" data-acao="ir-execucao" data-id="${esc(referencia.id)}">${esc(referencia.texto)}</button>`;
  if (referencia.url) return linkExterno(referencia.url, referencia.texto, "chip");
  return `<span class="chip ${referencia.tipo === "arquivo" ? "arquivo" : "ferramenta"}">${esc(referencia.texto)}</span>`;
}

export function htmlSegmentos(segmentos) {
  return segmentos
    .map((segmento) => {
      if (segmento.tipo === "texto") return esc(segmento.texto);
      if (segmento.tipo === "codigo") return `<code>${esc(segmento.texto)}</code>`;
      return htmlReferencia(segmento);
    })
    .join("");
}
