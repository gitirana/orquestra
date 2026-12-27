export const $ = (seletor, raiz = document) => raiz.querySelector(seletor);
export const $$ = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];

const ENTIDADES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (valor) => String(valor ?? "").replace(/[&<>"']/g, (c) => ENTIDADES[c]);

const conteudos = new WeakMap();

export function trocar(alvo, html) {
  if (!alvo || (conteudos.get(alvo) === html && alvo.childNodes.length)) return false;
  const chave = alvo.contains(document.activeElement) ? document.activeElement.dataset.foco : null;
  alvo.innerHTML = html;
  conteudos.set(alvo, html);
  if (chave) $(`[data-foco="${CSS.escape(chave)}"]`, alvo)?.focus({ preventScroll: true });
  return true;
}
