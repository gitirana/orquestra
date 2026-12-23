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

export const revisaoDe = (e) => e.tentativas?.findLast((t) => t.revisao)?.revisao;

const mesmaTarefa = (a, b) => a.projeto === b.projeto && !b.simulada && a.alvo?.numero === b.alvo?.numero && (a.acao || a.titulo) === (b.acao || b.titulo);

export function superada(e) {
  return estado.execucoes.some((outra) => outra.inicio > e.inicio && ["ok", "rodando", ...EXIGEM_ATENCAO].includes(outra.status) && mesmaTarefa(e, outra));
}

export function corrigidaDepois(e) {
  return Boolean(e.alvo?.numero) && estado.execucoes.some((outra) => outra.acao === "corrigir" && outra.status === "ok" && !outra.simulada && outra.inicio > e.inicio && outra.projeto === e.projeto && outra.alvo?.numero === e.alvo.numero);
}

export function grupo(e) {
  if (e.status === "rodando") return "curso";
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
  ok: ["Concluída", "feito"],
  erro: ["Falhou", "espera"],
  pendente: ["Parou na revisão", "espera"],
  cancelada: ["Cancelada", "parado"],
  "sem executor": ["Sem agente disponível", "espera"],
  "sem confirmação": ["Sem confirmação", "duvida"],
};
const DECISOES = { aprovada: ["Aprovada", "feito"], corrigir: ["Pede correção", "espera"], bloqueada: ["Bloqueada", "espera"], invalida: ["Resposta inválida", "espera"] };

export function situacao(e) {
  const revisao = ["pendente", "ok"].includes(e.status) && revisaoDe(e);
  const [rotulo, icone] = (revisao && DECISOES[revisao.decisao]) || SITUACOES[e.status] || [e.status, "parado"];
  return { rotulo, icone, grupo: grupo(e) };
}
