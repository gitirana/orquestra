import { estado, faseDoFluxo } from "./estado.js";

const VOZES = [
  { id: "opus", nome: "Opus", padrao: /opus/i },
  { id: "sonnet", nome: "Sonnet", padrao: /sonnet/i },
  { id: "haiku", nome: "Haiku", padrao: /haiku/i },
  { id: "claude", nome: "Claude", padrao: /claude/i },
  { id: "codex", nome: "Codex", padrao: /codex/i },
  { id: "agy", nome: "Antigravity", padrao: /agy|antigravity|gemini/i },
];
const LOCAL = { id: "local", nome: "Motor local" };
const TERMINAL = "terminal";
const MARCA_DE_SIMULACAO = /\s*\(simulação\)$/;
const ARGUMENTO_DE_ISSUE = /issue|alvo|numero|número/i;
export const ORDEM_DAS_VOZES = [...VOZES, LOCAL].map((v) => v.id);
export const VOZES_CLAUDE = ["opus", "sonnet", "haiku", "claude"];

const NOMES_DE_ACAO = {
  "corrigir-pr": "Corrigir em pasta isolada", "auditar-pr": "Revisar PR", tarefa: "Implementar", revisar: "Revisar", corrigir: "Corrigir", pr: "Abrir PR", entregar: "Entregar", spec: "Escrever spec",
  clarificar: "Clarificar spec", plano: "Planejar", subissues: "Criar sub-issues", design: "Extrair design", docs: "Documentar",
  pequena: "Ajuste pequeno", verificar: "Verificar", converge: "Convergir spec", commit: "Escrever commit", texto: "Escrever texto", auditar: "Auditar diff", confirmar: "Sua confirmação",
};

export function vozDe(nome) {
  const executor = estado.fluxo?.executores?.find((e) => e.nome === nome);
  const texto = [nome, executor?.modelo, executor?.cli].filter(Boolean).join(" ");
  return VOZES.find((v) => v.padrao.test(texto)) || LOCAL;
}

export function nomeDoExecutor(nome) {
  const voz = vozDe(nome);
  if (voz === LOCAL) return nome;
  const complemento = nome.replace(voz.padrao, "").replace(/[-_]+/g, " ").trim();
  return `${voz.nome} ${complemento}`.trim();
}

export function vozDaExecucao(execucao) {
  if (execucao.agente !== TERMINAL) return vozDe(execucao.agente);
  const etapa = faseDoFluxo(execucao.acao)?.etapas.find((e) => e.tipo === "ia");
  return etapa ? vozDe(etapa.executores[0]) : LOCAL;
}

export const cadeiaDeVozes = (executores) => [...new Set(executores.map((nome) => vozDe(nome).nome))];

export function nomeDaAcao(acao) {
  return NOMES_DE_ACAO[acao] || acao.charAt(0).toUpperCase() + acao.slice(1);
}

export function acaoNaFrase(acao) {
  const nome = nomeDaAcao(acao);
  return nome.charAt(0).toLowerCase() + nome.slice(1);
}

export function numeroDaIssue(execucao) {
  const primeiro = execucao.acao && faseDoFluxo(execucao.acao)?.argumentos[0];
  return primeiro && !ARGUMENTO_DE_ISSUE.test(primeiro) ? null : execucao.alvo?.numero || null;
}

export function tituloDaExecucao(execucao) {
  const numero = numeroDaIssue(execucao);
  const item = numero && [...(estado.github?.issues || []), ...(estado.github?.prs || [])].find((i) => i.numero === numero);
  if (item) return item.titulo;
  if (execucao.alvo?.titulo) return execucao.alvo.titulo;
  if (!execucao.acao || !execucao.titulo.startsWith(execucao.acao)) return execucao.titulo;
  const resto = execucao.titulo.slice(execucao.acao.length).replace(MARCA_DE_SIMULACAO, "").trim();
  if (numero) return `${nomeDaAcao(execucao.acao)} #${numero}`;
  return /^\D/.test(resto) ? resto.charAt(0).toUpperCase() + resto.slice(1) : `${nomeDaAcao(execucao.acao)} ${resto}`.trim();
}

export function trechos(execucao, agora) {
  const fim = execucao.status === "sem confirmação" ? execucao.inicio : execucao.fim || agora;
  const lista = [];
  let cursor = execucao.inicio;
  for (const tentativa of execucao.tentativas || []) {
    const pulou = tentativa.status === "pulado";
    const termino = Math.min(cursor + (pulou ? 0 : tentativa.segundos || 0), fim);
    lista.push({ voz: vozDe(tentativa.agente), inicio: cursor, fim: termino, pulou, motivo: tentativa.motivo || "" });
    cursor = termino;
  }
  const ultimo = lista.findLast((t) => !t.pulou);
  if (execucao.status === "rodando" || !ultimo) lista.push({ voz: vozDaExecucao(execucao), inicio: cursor, fim, pulou: false, motivo: "" });
  else ultimo.fim = fim;
  return lista;
}
