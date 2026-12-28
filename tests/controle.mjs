import assert from "node:assert/strict";
import { htmlControle } from "../web/componentes/controle.js";

assert.equal(htmlControle(undefined), "");
assert.equal(htmlControle(null), "");
assert.match(htmlControle({}), /Controle local indisponível\./);

const controle = {
  sessao: "Sessão <em>aberta</em>",
  proximo: "Revisar <entrega>",
  padroes: ["Padrão <b>1</b>"],
  regras: ["Regra <script>exemplo</script>"],
};
const html = htmlControle(controle);
assert.match(html, /<section aria-label="Controle local">/);
assert.match(html, /Sessão &lt;em&gt;aberta&lt;\/em&gt;/);
assert.match(html, /Revisar &lt;entrega&gt;/);
assert.match(html, /<details>\s*<summary[^>]*>Padrões e regras<\/summary>/);
assert.match(html, /<li>Padrão &lt;b&gt;1&lt;\/b&gt;<\/li>/);
assert.match(html, /<li>Regra &lt;script&gt;exemplo&lt;\/script&gt;<\/li>/);
assert.match(html, /Leitura informativa\. Autorizações seguem as regras da etapa\./);
assert.doesNotMatch(html, /<em>|<entrega>|<b>|<script>|<button|data-acao=/);
assert.doesNotMatch(htmlControle({ ...controle, padroes: [], regras: [] }), /<details>/);
