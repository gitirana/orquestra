import { esc } from "../nucleo/dom.js";

export const linkExterno = (url, texto, classe = "") =>
  `<a${classe ? ` class="${classe}"` : ""} href="${esc(url)}" target="_blank" rel="noopener">${esc(texto)}</a>`;
