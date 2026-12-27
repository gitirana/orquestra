import { estado, faseDoFluxo } from "./estado.js";
import { numeroDaIssue } from "./vozes.js";

const CHAVE_DISPENSADAS = "orquestra.dispensadas";
const LIMITE_DISPENSADAS = 500;
const EXIGEM_ATENCAO = ["erro", "pendente", "sem executor", "sem confirmação"];

function lerDispensadas() {
  try {
    return new Set(JSON.parse(localStorage.getItem(CHAVE_DISPENSADAS)) || []);
  } catch {
    return new Set();
  }
}

const dispensadas = lerDispensadas();

function gravarDispensadas() {
  try {
    localStorage.setItem(CHAVE_DISPENSADAS, JSON.stringify([...dispensadas].slice(-LIMITE_DISPENSADAS)));
  } catch {
    return;
  }
}

export function dispensar(id) {
  dispensadas.add(id);
  gravarDispensadas();
}

export function devolver(id) {
  dispensadas.delete(id);
  gravarDispensadas();
}

export const revisaoDe = (e) => e.auditoria?.revisao || e.tentativas?.findLast((t) => t.revisao)?.revisao;

const mesmaTarefa = (a, b) => a.projeto === b.projeto && !b.simulada && a.alvo?.numero === b.alvo?.numero && (a.acao || a.titulo) === (b.acao || b.titulo);

export function superada(e) {
  if (e.correcao) return false;
  return estado.execucoes.some((outra) => outra.inicio > e.inicio && ["ok", "rodando", "na fila", ...EXIGEM_ATENCAO].includes(outra.status) && mesmaTarefa(e, outra));
}

export function corrigidaDepois(e) {
  return !e.auditoria && Boolean(e.alvo?.numero) && estado.execucoes.some((outra) => outra.acao === "corrigir" && outra.status === "ok" && !outra.simulada && outra.inicio > e.inicio && outra.projeto === e.projeto && outra.alvo?.numero === e.alvo.numero);
}

export function grupo(e) {
  if (["rodando", "na fila"].includes(e.status)) return "curso";
  if (e.simulada || !EXIGEM_ATENCAO.includes(e.status) || dispensadas.has(e.id) || superada(e)) return "fim";
  return "atencao";
}

export function podeRepetir(e) {
  const fase = e.acao && faseDoFluxo(e.acao);
  if (!fase) return false;
  if (!fase.argumentos.length) return true;
  const numero = numeroDaIssue(e);
  if (!numero) return false;
  const conhecida = estado.github?.issues.some((i) => i.numero === numero);
  return fase.argumentos.length === 1 || (conhecida && fase.argumentos.slice(1).every((a) => /titulo|título/i.test(a)));
}

const SITUACOES = {
  rodando: ["Em curso", "curso"],
  "na fila": ["Na fila", "espera"],
  ok: ["Concluída", "feito"],
  erro: ["Falhou", "espera"],
  pendente: ["Parou na revisão", "espera"],
  cancelada: ["Cancelada", "parado"],
  "sem executor": ["Sem agente disponível", "espera"],
  "sem confirmação": ["Sem confirmação", "duvida"],
};
const DECISOES = { parcial: ["Revisão parcial", "espera"], desatualizada: ["Versão anterior", "duvida"], aprovada: ["Aprovada", "feito"], corrigir: ["Pede correção", "espera"], bloqueada: ["Bloqueada", "espera"], invalida: ["Resposta inválida", "espera"] };

export function auditoriaDoPr(pr) {
  return estado.execucoes.find((e) => e.auditoria && e.projeto === estado.atual && e.alvo.numero === pr.numero);
}

export function revisaoPendente(pr) {
  const ultima = estado.execucoes.find((e) => (e.auditoria || e.correcao) && e.projeto === estado.atual && e.alvo.numero === pr.numero);
  return Boolean(ultima && (ultima.status !== "ok" || ultima.auditoria?.revisao?.decisao !== "aprovada"
    || ultima.alvo.sha !== pr.sha || ultima.alvo.base !== pr.base));
}

export function versaoAnterior(e) {
  const pr = (e.auditoria || e.correcao) && estado.github?.prs?.find((p) => p.numero === e.alvo.numero);
  return Boolean(pr && (pr.sha !== e.alvo.sha || pr.base !== e.alvo.base));
}

export function situacao(e) {
  if (e.uso?.limite_atingido) return { rotulo: "Limite diário", icone: "espera", grupo: grupo(e) };
  if (["ok", "pendente"].includes(e.status) && versaoAnterior(e)) return { rotulo: "Versão anterior", icone: "duvida", grupo: grupo(e) };
  if (e.correcao && e.status === "pendente") return { rotulo: "Conferir correção", icone: "espera", grupo: grupo(e) };
  const revisao = ["pendente", "ok"].includes(e.status) && revisaoDe(e);
  const [rotulo, icone] = (revisao && DECISOES[revisao.decisao]) || SITUACOES[e.status] || [e.status, "parado"];
  return { rotulo, icone, grupo: grupo(e) };
}
