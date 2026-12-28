import { esc } from "../nucleo/dom.js";

function htmlLista(titulo, itens) {
  if (!itens.length) return "";
  return `<h4>${esc(titulo)}</h4><ul>${itens.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`;
}

export function htmlControle(dados) {
  if (!dados) return "";
  if (!dados.sessao) return '<p class="dica">Controle local indisponível.</p>';
  const listas = htmlLista("Padrões", dados.padroes) + htmlLista("Regras", dados.regras);
  return `<section aria-label="Controle local">
    <h3>${esc(dados.sessao)}</h3>
    <p class="explicacao">${esc(dados.proximo)}</p>
    <p class="dica">Leitura informativa. Autorizações seguem as regras da etapa.</p>
    ${listas ? `<details>
      <summary data-foco="controle-local">Padrões e regras</summary>
      ${listas}
    </details>` : ""}
  </section>`;
}
