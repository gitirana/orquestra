import { ABA_CENTRAL, ACOES_CENTRAL, buscarNaFila } from "./abas/central.js";
import { tentar } from "./nucleo/aviso.js";
import { iniciarAtualizacaoAutomatica } from "./nucleo/atualizacao.js";
import { ACOES_NAVEGACAO, aoClicarFora, aoTeclarMenu, carregarEstado, configurarAbas } from "./nucleo/navegacao.js";
import { ACOES_DIALOGO } from "./componentes/dialogo.js";
import { ACOES_RESUMO } from "./componentes/resumo.js";
import { ABA_DOCUMENTACAO, ACOES_DOCUMENTACAO, aoFiltrarDocumentacao } from "./abas/documentacao.js";
import { ABA_CEREBRO, ACOES_CEREBRO, aoFiltrarCerebro } from "./abas/cerebro.js";
import { ACOES_ETAPAS, aoMarcarCriterio } from "./abas/etapas.js";
import { ABA_EXECUCOES, ACOES_EXECUCOES, acompanharRodando } from "./abas/execucoes.js";
import { ABA_FLUXO, ACOES_FLUXO, aoTrocarExecutor } from "./abas/fluxo.js";
import { ABA_ISSUES, ACOES_ISSUES, aoFiltrarIssues } from "./abas/issues.js";
import { ABA_USO, ACOES_USO } from "./abas/uso.js";
import { ABA_PRS } from "./abas/prs.js";
import { ACOES_AGENTES } from "./dialogos/agentes.js";
import { ACOES_DELEGAR } from "./dialogos/delegar.js";
import { ACOES_INICIAR_TAREFA } from "./dialogos/iniciar-tarefa.js";
import { ACOES_PROJETO } from "./dialogos/projeto.js";

const INTERVALO_ACOMPANHAMENTO = 1500;

const ACOES = {
  ...ACOES_CENTRAL,
  ...ACOES_NAVEGACAO,
  ...ACOES_DIALOGO,
  ...ACOES_ISSUES,
  ...ACOES_CEREBRO,
  ...ACOES_DOCUMENTACAO,
  ...ACOES_ETAPAS,
  ...ACOES_FLUXO,
  ...ACOES_EXECUCOES,
  ...ACOES_RESUMO,
  ...ACOES_USO,
  ...ACOES_PROJETO,
  ...ACOES_DELEGAR,
  ...ACOES_INICIAR_TAREFA,
  ...ACOES_AGENTES,
};

function aoClicar(evento) {
  const alvo = evento.target.closest("[data-acao]");
  if (!alvo || alvo.tagName === "SELECT") return;
  const acao = ACOES[alvo.dataset.acao];
  if (!acao) return;
  evento.preventDefault();
  tentar(acao)(alvo.dataset, alvo);
}

configurarAbas([ABA_CENTRAL, ABA_ISSUES, ABA_PRS, ABA_DOCUMENTACAO, ABA_CEREBRO, ABA_FLUXO, ABA_EXECUCOES, ABA_USO]);

const menu = document.querySelector("#menu-movel");

function abrirMenu(aberto) {
  menu.setAttribute("aria-expanded", String(aberto));
}

menu.addEventListener("click", () => abrirMenu(menu.getAttribute("aria-expanded") !== "true"));
document.addEventListener("keydown", evento => {
  if (evento.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    abrirMenu(false);
    menu.focus();
  }
});
document.addEventListener("click", evento => {
  if (evento.target.closest("[data-acao]")) abrirMenu(false);
});
document.addEventListener("click", aoClicar);
document.addEventListener("click", aoClicarFora);
document.addEventListener("keydown", aoTeclarMenu);
document.addEventListener("input", aoFiltrarIssues);
document.addEventListener("input", buscarNaFila);
document.addEventListener("input", aoFiltrarCerebro);
document.addEventListener("input", aoFiltrarDocumentacao);
document.addEventListener("change", aoMarcarCriterio);
document.addEventListener("change", aoTrocarExecutor);

setInterval(tentar(acompanharRodando), INTERVALO_ACOMPANHAMENTO);
iniciarAtualizacaoAutomatica();

tentar(carregarEstado)();
