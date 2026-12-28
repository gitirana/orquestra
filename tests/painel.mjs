import assert from "node:assert/strict";

globalThis.localStorage = { getItem: () => null, setItem: () => {} };
const { htmlPainelAgentes, medianaDaAcao, mediana, avatar } = await import("../web/componentes/painel-agentes.js");
const { estado } = await import("../web/nucleo/estado.js");

const agora = Date.now() / 1000;
estado.atual = "a";
estado.fluxo = { existe: true, executores: [{ nome: "opus-interativo", cli: "claude", modelo: "opus" }], fases: [] };
const execucao = (id, dados) => ({ id, projeto: "a", titulo: `tarefa ${id}`, acao: "revisar", agente: "opus-interativo", alvo: { numero: 7 }, status: "ok", inicio: agora - 600, fim: agora - 540, tentativas: [], ...dados });

estado.execucoes = [];
assert.match(htmlPainelAgentes([]), /Nada rodando agora/);
assert.doesNotMatch(htmlPainelAgentes([]), /faixa-espera/);

const historico = [60, 120, 180].map((s, i) => execucao(`h${i}`, { inicio: agora - 5000 - i * 100, fim: agora - 5000 - i * 100 + s, alvo: { numero: 100 + i } }));
const rodando = execucao("r1", { status: "rodando", inicio: agora - 30, fim: null, titulo: "<perigo>", alvo: { numero: 9 } });
estado.execucoes = [rodando, ...historico];
assert.equal(mediana([1, 3, 2]), 2);
assert.equal(mediana([]), null);
assert.equal(medianaDaAcao(estado.execucoes, rodando), 120);
assert.equal(medianaDaAcao([rodando, historico[0]], rodando), null);

let html = htmlPainelAgentes(estado.execucoes);
assert.match(html, /1 em curso/);
assert.match(html, /Opus/);
assert.match(html, /Típico 2 min/);
assert.match(html, /barra-agente/);
assert.match(html, /data-acao="ir-execucao" data-id="r1"/);
assert.doesNotMatch(html, /<perigo>/);

const falha = execucao("e1", { status: "erro", inicio: agora - 100, fim: agora - 90 });
estado.execucoes = [falha];
html = htmlPainelAgentes(estado.execucoes);
assert.match(html, /faixa-espera/);
assert.match(html, /Falhou/);
assert.match(html, /1 espera você/);

estado.orientacao = {
  projeto: { id: "a" },
  andamento: { entregues: 1, total: 2 },
  destaque: { acao: "Revisar", texto: "Confira o diff", prioridade: "disponivel" },
  etapas: [
    { nome: "spec", titulo: "Spec", eixos: { entrega: "verificada" }, texto_situacao: "Entregue" },
    { nome: "plano", titulo: "Plano", eixos: { entrega: "ausente", processo: "ativo" }, texto_situacao: "Em curso" },
  ],
};
estado.execucoes = [];
html = htmlPainelAgentes(estado.execucoes);
assert.match(html, /1 de 2 etapas/);
assert.match(html, /etapa-painel feita/);
assert.match(html, /etapa-painel curso/);
assert.match(html, /Próximo passo[\s\S]*Confira o diff/);

assert.match(avatar("codex"), /<svg/);
assert.match(avatar("desconhecido"), /<rect/);
