import { esc } from "../nucleo/dom.js";
import { htmlSegmentos } from "./referencia.js";

const TAG_DA_LISTA = { lista: "ul", "lista-numerada": "ol" };

function htmlBloco(bloco) {
  if (bloco.tipo === "paragrafo") return `<p>${htmlSegmentos(bloco.segmentos)}</p>`;
  const tag = TAG_DA_LISTA[bloco.tipo];
  return `<${tag}>${bloco.itens.map((segmentos) => `<li>${htmlSegmentos(segmentos)}</li>`).join("")}</${tag}>`;
}

function htmlSecao(secao) {
  return `<section class="secao-nota">${secao.titulo ? `<h4>${esc(secao.titulo)}</h4>` : ""}${secao.blocos.map(htmlBloco).join("")}</section>`;
}

export function htmlNotas(secoes) {
  if (!secoes?.length) return "";
  return `
    <details class="notas" open>
      <summary>Notas do projeto</summary>
      <div class="secoes-notas">${secoes.map(htmlSecao).join("")}</div>
    </details>`;
}
