import { esc } from "../nucleo/dom.js";

const CERCA = /^```/;
const CABECALHO = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const MARCADOR = /^\s*[-*+]\s+(.*)$/;
const NUMERADO = /^\s*\d+[.)]\s+(.*)$/;

function inline(texto) {
  return esc(texto)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

function lista(linhas, inicio, padrao, tag) {
  const itens = [];
  let i = inicio;
  while (i < linhas.length && padrao.test(linhas[i])) itens.push(`<li>${inline(linhas[i++].match(padrao)[1])}</li>`);
  return [`<${tag}>${itens.join("")}</${tag}>`, i];
}

function bloco(linhas, i) {
  const linha = linhas[i];
  if (CERCA.test(linha)) {
    const codigo = [];
    let j = i + 1;
    while (j < linhas.length && !CERCA.test(linhas[j])) codigo.push(linhas[j++]);
    return [`<pre><code>${esc(codigo.join("\n"))}</code></pre>`, j + 1];
  }
  const cabecalho = linha.match(CABECALHO);
  if (cabecalho) return [`<h${cabecalho[1].length}>${inline(cabecalho[2])}</h${cabecalho[1].length}>`, i + 1];
  if (MARCADOR.test(linha)) return lista(linhas, i, MARCADOR, "ul");
  if (NUMERADO.test(linha)) return lista(linhas, i, NUMERADO, "ol");
  const paragrafo = [];
  let j = i;
  while (j < linhas.length && linhas[j].trim() && !CERCA.test(linhas[j]) && !CABECALHO.test(linhas[j]) && !MARCADOR.test(linhas[j]) && !NUMERADO.test(linhas[j])) paragrafo.push(linhas[j++].trim());
  return [`<p>${inline(paragrafo.join(" "))}</p>`, j];
}

export function htmlMarkdown(texto) {
  const linhas = (texto || "").replace(/^---\n[\s\S]*?\n---\n/, "").split(/\r?\n/);
  const saida = [];
  let i = 0;
  while (i < linhas.length) {
    if (!linhas[i].trim()) {
      i++;
      continue;
    }
    const [html, proximo] = bloco(linhas, i);
    saida.push(html);
    i = proximo;
  }
  return saida.join("");
}
