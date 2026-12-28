export const FILTRO_ISSUES_PADRAO = { busca: "", rotulo: "", responsavel: "", situacao: "", agrupar: "proxima" };
export const FILTRO_CEREBRO_PADRAO = { tipo: "", situacao: "aberto", busca: "" };

function estadoDoProjeto() {
  return {
    fluxo: null,
    orientacao: null,
    visaoCentral: null,
    etapaAberta: null,
    desconectado: false,
    sessao: {},
    execucoes: [],
    cursor: 0,
    github: null,
    consultaGithub: null,
    aberta: null,
    detalheAberto: false,
    issueAberta: null,
    prAberto: null,
    faseAberta: null,
    cerebro: null,
    documentacao: null,
    documentoAberto: null,
    buscaDocumentacao: "",
    resumos: null,
    uso: null,
    orcamento: null,
    diagnostico: null,
    usoGeral: null,
    alvoFluxo: "",
    progresso: {},
    filtroIssues: { ...FILTRO_ISSUES_PADRAO },
    filtroCerebro: { ...FILTRO_CEREBRO_PADRAO },
  };
}

export const estado = {
  projetos: [],
  rascunhos: [],
  perfis: [],
  agentes: {},
  tarefas: {},
  atual: null,
  rascunhoAberto: null,
  abaPlanejador: "entrevista",
  comparacaoPlano: null,
  exportacaoPlano: null,
  preparacaoPlano: null,
  organizacaoPlano: null,
  erroCicloPlano: null,
  autorizarSincIssues: false,
  resultadoSincPlano: null,
  lateralRecolhida: false,
  colunasFluxo: false,
  aba: "central",
  ...estadoDoProjeto(),
};

export function trocarProjeto(id) {
  Object.assign(estado, estadoDoProjeto(), { atual: id });
}

export function modeloDeRevisao(id) {
  try {
    return localStorage.getItem(`orquestra.revisor.${id}`) === "haiku" ? "haiku" : "sonnet";
  } catch {
    return "sonnet";
  }
}

export const projetoAtual = () => estado.projetos.find((p) => p.id === estado.atual);
export const rodando = () => estado.execucoes.filter((e) => ["rodando", "na fila"].includes(e.status));
export const faseDoFluxo = (nome) => estado.fluxo?.fases.find((f) => f.nome === nome);
