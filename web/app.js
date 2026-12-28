import { ABA_PROJETOS, ACOES_PROJETOS, aoFiltrarProjetos } from "./abas/projetos.js";
import { ABA_CENTRAL, ACOES_CENTRAL, buscarNaFila } from "./abas/central.js";
import { aplicarTema } from "./nucleo/tema.js";
import { tentar } from "./nucleo/aviso.js";
import { iniciarAtualizacaoAutomatica } from "./nucleo/atualizacao.js";
import { ACOES_NAVEGACAO, aoClicarFora, aoTeclarMenu, carregarEstado, configurarAbas } from "./nucleo/navegacao.js";
import { ACOES_DIALOGO } from "./componentes/dialogo.js";
import { ACOES_RESUMO } from "./componentes/resumo.js";
import { ACOES_PAINEL_AGENTES, iniciarPainelAgentes, renderPainelAgentes } from "./componentes/painel-agentes.js";
import { ABA_DOCUMENTACAO, ACOES_DOCUMENTACAO, aoFiltrarDocumentacao } from "./abas/documentacao.js";
import { ABA_CEREBRO, ACOES_CEREBRO, aoFiltrarCerebro } from "./abas/cerebro.js";
import { ACOES_ETAPAS, aoMarcarCriterio } from "./abas/etapas.js";
import { ACOES_EXECUCOES, acompanharRodando } from "./abas/execucoes.js";
import { ABA_FLUXO, ACOES_FLUXO, aoMudarLigacao, aoTrocarExecutor } from "./abas/fluxo.js";
import { ABA_ISSUES, ACOES_ISSUES, aoFiltrarIssues } from "./abas/issues.js";
import { ABA_USO, ACOES_USO } from "./abas/uso.js";
import { ABA_PRS, ACOES_PRS } from "./abas/prs.js";
import { ACOES_AGENTES } from "./dialogos/agentes.js";
import { ACOES_DELEGAR } from "./dialogos/delegar.js";
import { ACOES_INICIAR_TAREFA } from "./dialogos/iniciar-tarefa.js";
import { ACOES_TEMAS } from "./dialogos/temas.js";
import { ACOES_PROJETO } from "./dialogos/projeto.js";

const INTERVALO_ACOMPANHAMENTO = 1500;

const ACOES = {
  ...ACOES_PROJETOS,
  ...ACOES_CENTRAL,
  ...ACOES_NAVEGACAO,
  ...ACOES_DIALOGO,
  ...ACOES_ISSUES,
  ...ACOES_PRS,
  ...ACOES_CEREBRO,
  ...ACOES_DOCUMENTACAO,
  ...ACOES_ETAPAS,
  ...ACOES_FLUXO,
  ...ACOES_EXECUCOES,
  ...ACOES_RESUMO,
  ...ACOES_PAINEL_AGENTES,
  ...ACOES_USO,
  ...ACOES_PROJETO,
  ...ACOES_TEMAS,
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

configurarAbas([ABA_PROJETOS, ABA_CENTRAL, ABA_ISSUES, ABA_PRS, ABA_FLUXO, ABA_CEREBRO, ABA_DOCUMENTACAO, ABA_USO]);
aplicarTema();
iniciarPainelAgentes();

document.addEventListener("click", aoClicar);
document.addEventListener("click", aoClicarFora);
document.addEventListener("keydown", aoTeclarMenu);
document.addEventListener("input", aoFiltrarIssues);
document.addEventListener("input", aoFiltrarProjetos);
document.addEventListener("input", buscarNaFila);
document.addEventListener("input", aoFiltrarCerebro);
document.addEventListener("input", aoFiltrarDocumentacao);
document.addEventListener("change", aoMarcarCriterio);
document.addEventListener("change", aoTrocarExecutor);
document.addEventListener("change", aoMudarLigacao);

setInterval(tentar(acompanharRodando), INTERVALO_ACOMPANHAMENTO);
iniciarAtualizacaoAutomatica();
setInterval(renderPainelAgentes, 2000);

tentar(carregarEstado)();
