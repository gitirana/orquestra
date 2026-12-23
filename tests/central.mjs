import assert from "node:assert/strict";

globalThis.localStorage = { getItem: () => null, setItem: () => {} };
const { htmlFila, manchete } = await import("../web/abas/central.js");
const { estado } = await import("../web/nucleo/estado.js");
const { dispensar, devolver, grupo, podeRepetir } = await import("../web/nucleo/fila.js");
const { htmlPauta } = await import("../web/componentes/pauta.js");
const { htmlDetalhe } = await import("../web/abas/execucoes.js");
const { numeroDaIssue, trechos, vozDe } = await import("../web/nucleo/vozes.js");

const etapa = (...executores) => [{ indice: 0, tipo: "ia", executores }];
estado.atual = "a";
estado.fluxo = {
  existe: true,
  executores: [{ nome: "revisor", cli: "claude", modelo: null }, { nome: "opus-interativo", cli: "claude", modelo: "opus", interativo: true }],
  fases: [
    { nome: "revisar", argumentos: ["issue"], etapas: etapa("codex-leitura", "revisor"), encadeia: [], seguinte: null },
    { nome: "corrigir", argumentos: ["issue"], etapas: etapa("opus-interativo"), encadeia: [], seguinte: null },
    { nome: "spec", argumentos: ["spec"], etapas: etapa("agy"), encadeia: [], seguinte: null },
  ],
};
const execucao = (id, dados) => ({ id, projeto: "a", titulo: `revisar ${id}`, acao: "revisar", agente: "revisor", alvo: { numero: 7 }, status: "ok", inicio: 1000, fim: 1060, tentativas: [], ...dados });
const revisao = { versao: "1", decisao: "corrigir", motivo: "<erro>", achados: [{ arquivo: "ci.yml", linha: 12, problema: "<falta>" }] };
const total = (html) => html.match(/data-acao="abrir-execucao"/g)?.length || 0;

const pendente = execucao("p1", { status: "pendente", tentativas: [{ agente: "codex-leitura", status: "pulado", motivo: "sem cota" }, { agente: "revisor", status: "ok", segundos: 60, revisao }] });
estado.execucoes = [pendente];
assert.equal(grupo(pendente), "atencao");
assert.match(htmlFila(estado.execucoes), /Esperando você[\s\S]*Pede correção/);
assert.equal(manchete({ atencao: [pendente], curso: [] }).titulo, "Uma tarefa espera você");

let detalhe = htmlDetalhe(pendente);
assert.match(detalhe, /data-fase="corrigir"/);
assert.match(detalhe, /Corrigir com Opus/);
assert.match(detalhe, /&lt;erro&gt;/);
assert.match(detalhe, /ci\.yml:12/);
assert.doesNotMatch(detalhe, /<erro>|<falta>/);

const partes = trechos(pendente, 2000);
assert.deepEqual(partes.map((p) => [p.voz.id, p.pulou]), [["codex", true], ["claude", false]]);
assert.equal(partes[1].fim, 1060);
const pauta = htmlPauta(estado.execucoes, "p1", 1100);
assert.match(pauta, /nota atencao/);
assert.match(pauta, /class="passagem/);

estado.execucoes = [pendente, execucao("c1", { acao: "corrigir", titulo: "corrigir 7", inicio: 1100, fim: 1200 })];
detalhe = htmlDetalhe(pendente);
assert.equal(grupo(pendente), "atencao");
assert.match(detalhe, /Revisar de novo/);
estado.execucoes.push(execucao("p2", { inicio: 1300, fim: 1350 }));
assert.equal(grupo(pendente), "fim");

const incerta = execucao("s1", { status: "sem confirmação", fim: null, alvo: { numero: 9 } });
estado.execucoes = [incerta];
assert.equal(grupo(incerta), "atencao");
assert.match(htmlDetalhe(incerta), /Confira o terminal/);
assert.doesNotMatch(htmlDetalhe(incerta), /class="primario"/);
dispensar("s1");
assert.equal(grupo(incerta), "fim");
devolver("s1");
assert.equal(grupo(incerta), "atencao");

const spec = execucao("e1", { acao: "spec", titulo: "spec 003", alvo: { numero: 3 }, status: "erro" });
assert.equal(numeroDaIssue(spec), null);
assert.equal(podeRepetir(spec), false);
assert.equal(vozDe("agy").nome, "Antigravity");

const { chamadasDoFluxo, ligacoesDoFluxo, posicionar, seguintesDe } = await import("../web/nucleo/ligacoes.js");
const fase = (nome, dados) => ({ nome, argumentos: [], etapas: [], encadeia: [], depende: [], seguinte: null, ...dados });
const fluxoAnterior = estado.fluxo;
estado.fluxo = { ...fluxoAnterior, fases: [
  fase("tarefa"), fase("revisar", { depende: ["tarefa"], seguinte: ["corrigir", "sumiu"] }), fase("corrigir", { seguinte: ["revisar"] }),
  fase("pr"), fase("entregar", { encadeia: ["revisar", "confirmar", "pr"] }), fase("solta", { seguinte: [] }),
] };
assert.deepEqual(seguintesDe("tarefa"), ["entregar"]);
assert.deepEqual(seguintesDe("revisar"), ["corrigir"]);
assert.deepEqual(ligacoesDoFluxo().find((l) => l.de === "tarefa" && l.para === "revisar"), { de: "tarefa", para: "revisar", sugere: false, exige: true });
assert.deepEqual(chamadasDoFluxo().map((c) => [c.para, c.linha]), [["revisar", 0], ["pr", 2]]);
const nomes = estado.fluxo.fases.map((f) => f.nome);
const lugares = posicionar(nomes, [...ligacoesDoFluxo(), ...chamadasDoFluxo()], { largura: 200, altura: () => 100, vaoX: 50, vaoY: 20 });
assert.equal(Object.keys(lugares).length, nomes.length);
assert.ok(lugares.tarefa.x < lugares.entregar.x && lugares.entregar.x < lugares.revisar.x && lugares.revisar.x < lugares.corrigir.x);
assert.equal(new Set(Object.values(lugares).map((p) => `${p.x},${p.y}`)).size, nomes.length);
estado.fluxo = fluxoAnterior;

estado.execucoes = Array.from({ length: 35 }, (_, i) => execucao(`h${i}`, { titulo: "<nome>", acao: "", alvo: {}, inicio: i }));
const fila = htmlFila(estado.execucoes);
assert.equal(total(fila), 20);
assert.match(fila, /Mostrar mais 15/);
assert.doesNotMatch(fila, /<nome>/);
assert.equal(htmlPauta([], null), "");
