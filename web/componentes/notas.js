import { esc } from "../nucleo/dom.js";
import { htmlSegmentos } from "./referencia.js";

function htmlItens(itens) {
  const marcados = itens.filter((item) => item.marcador);
  const soltos = itens.filter((item) => !item.marcador);
  return [
    ...soltos.map((item) => `<p>${htmlSegmentos(item.segmentos)}</p>`),
    marcados.length ? `<ul>${marcados.map((item) => `<li>${htmlSegmentos(item.segmentos)}</li>`).join("")}</ul>` : "",
  ].join("");
}

export function htmlNotas(secoes) {
  if (!secoes?.length) return "";
  return `
    <details class="notas" open>
      <summary>Notas do projeto</summary>
      <div class="secoes-notas">${secoes.map((secao) => `<section class="secao-nota"><h4>${esc(secao.titulo)}</h4>${htmlItens(secao.itens)}</section>`).join("")}</div>
    </details>`;
}
