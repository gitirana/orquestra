import { aviso } from "../nucleo/aviso.js";
import { esc } from "../nucleo/dom.js";
import { estado, faseDoFluxo, rodando } from "../nucleo/estado.js";
import { normalizar } from "../nucleo/formato.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";
import { rodarAcao } from "../abas/fluxo.js";

const TIPOS = ["feat", "fix", "chore", "docs", "test", "refactor"];
const TIPO_POR_ROTULO = [[/bug/i, "fix"], [/docs/i, "docs"], [/chore/i, "chore"]];
const PALAVRAS_NA_DESCRICAO = 4;

function descricaoSugerida(titulo) {
  return normalizar(titulo)
    .replace(/\[[^\]]*\]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .split("-")
    .slice(0, PALAVRAS_NA_DESCRICAO)
    .join("-");
}

function tipoSugerido(rotulos) {
  const encontrado = TIPO_POR_ROTULO.find(([padrao]) => rotulos.some((r) => padrao.test(r)));
  return encontrado ? encontrado[1] : "feat";
}

function dialogoIniciarTarefa(numeroAlvo) {
  const issue = estado.github.issues.find((i) => i.numero === Number(numeroAlvo));
  if (rodando().some((e) => e.alvo && e.alvo.numero === issue.numero && !e.titulo.endsWith("(simulação)"))) return aviso(`A issue #${issue.numero} já tem um fluxo em execução`);
  const fase = faseDoFluxo("tarefa");
  const sugerido = tipoSugerido(issue.rotulos);
  abrirDialogo(
    `<h3>Iniciar issue #${issue.numero} no fluxo</h3>
    <p>${esc(issue.titulo)}</p>
    <p class="dica">Roda <code>tarefa</code> do workflow do projeto (${esc(fase.etapas.flatMap((e) => e.executores).join(" → "))})${fase.terminal ? ", numa janela de terminal, porque a sessão é interativa" : ""}.</p>
    <div class="linha"><label>Tipo<select name="tipo">${TIPOS.map((t) => `<option ${t === sugerido ? "selected" : ""}>${t}</option>`).join("")}</select></label><label>Descrição curta<input name="descricao" value="${esc(descricaoSugerida(issue.titulo))}"></label></div>
    ${rodapeDialogo("Iniciar")}`,
    (form) => rodarAcao("tarefa", [String(issue.numero), form.elements.tipo.value, form.elements.descricao.value], false, false, String(issue.numero)),
  );
}

export const ACOES_INICIAR_TAREFA = {
  "iniciar-tarefa": (d) => dialogoIniciarTarefa(d.numero),
};
