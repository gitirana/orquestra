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


const { detalhePr } = await import("../web/abas/prs.js");
const pr96 = { numero: 96, titulo: "Perfil", sha: "a".repeat(40), base: "b".repeat(40), url: "https://github.com/gitirana/buffd/pull/96", branch: "feat/perfil", checks: "ok", revisao: "APPROVED" };
estado.github = { prs: [pr96], issues: [] };
const alvo96 = { ...pr96, tipo: "pr", total: 2, repositorio: "gitirana/buffd", assinatura: "abc", arquivos: 3 };
const parcial = { id: "revisao96", projeto:"a", agente: "claude:sonnet", titulo: "Revisar PR #96", acao: "auditar-pr", status: "pendente", inicio: 1000, fim: 1002, alvo: alvo96, tentativas: [],
  auditoria: { resultados: { 1: { decisao: "aprovada", motivo: "<motivo>" } }, revisao: { decisao: "parcial", motivo: "Continuar", achados: [] } } };
estado.execucoes = [parcial];
assert.match(detalhePr(pr96), /Retomar revisão/);
assert.doesNotMatch(detalhePr(pr96), /Delegar o merge/);
assert.match(htmlDetalhe(parcial), /1 de 2 partes revisadas/);
assert.match(htmlDetalhe(parcial), /&lt;motivo&gt;/);
assert.doesNotMatch(htmlDetalhe(parcial), /data-fase="corrigir"/);
parcial.status = "ok";
parcial.auditoria.revisao.decisao = "aprovada";
pr96.sha = "c".repeat(40);
assert.match(detalhePr(pr96), /Versão anterior/);
assert.doesNotMatch(detalhePr(pr96), /Delegar o merge/);
assert.match(htmlDetalhe(parcial), /Versão anterior/);
estado.execucoes = [];
assert.doesNotMatch(detalhePr({ ...pr96, checks: "sem checks" }), /Delegar o merge/);
const { aproveitaveis, htmlPrevia } = await import("../web/dialogos/auditoria.js");
assert.deepEqual(aproveitaveis(parcial, alvo96, "sonnet"), [1]);
assert.deepEqual(aproveitaveis(parcial, alvo96, "haiku"), []);
assert.deepEqual(aproveitaveis(parcial, { ...alvo96, base: "outro" }, "sonnet"), []);
assert.doesNotMatch(htmlPrevia({ alvo: alvo96, partes: ["diff --git a/x b/<script>"] }), /<script>/);

pr96.sha = alvo96.sha;
const corrigivel = { ...parcial, status: "pendente", auditoria: { ...parcial.auditoria, revisao } };
estado.execucoes = [corrigivel];
assert.match(htmlDetalhe(corrigivel), /data-acao="corrigir-achado"/);
pr96.base = "e".repeat(40);
assert.doesNotMatch(htmlDetalhe(corrigivel), /data-acao="corrigir-achado"/);
pr96.base = alvo96.base;
const isolada = { ...corrigivel, id: "isolada", acao: "corrigir-pr", auditoria: null, correcao: { origem: parcial.id, pasta: "<pasta>", achado: revisao.achados[0] } };
assert.match(htmlDetalhe(isolada), /Conferir correção/);
assert.match(htmlDetalhe(isolada), /&lt;pasta&gt;/);
assert.doesNotMatch(htmlDetalhe(isolada), /data-acao="seguir-fluxo"/);

const { htmlValidacao } = await import("../web/dialogos/auditoria.js");
const validacao = htmlValidacao(["buffd-unitarios", "buffd-servidor"]);
assert.match(validacao, /--concurrency=1/);
assert.doesNotMatch(validacao, /checked|value="python"/);
const ciclo = { ...isolada, correcao: { ...isolada.correcao, rodadas: [
  { numero: 1, testes: [{ comando: "<teste>", resultado: "falhou", segundos: 3 }], resultado: "falhou" },
  { numero: 2, revisao: { motivo: "<motivo>", achados: [] }, resultado: "aprovada" },
] } };
const relatorio = htmlDetalhe(ciclo);
assert.match(relatorio, /Tentativa 1 · falhou/);
assert.match(relatorio, /Tentativa 2 · aprovada/);
assert.match(relatorio, /&lt;teste&gt;/);
assert.doesNotMatch(relatorio, /<motivo>/);

estado.execucoes = [];
const limpo = { ...pr96, integracao: "CLEAN" };
assert.match(detalhePr(limpo), /Delegar o merge/);
assert.doesNotMatch(detalhePr({ ...limpo, integracao: "DIRTY" }), /Delegar o merge/);
const falha = { estado: "falhou", url: "https://github.com/gitirana/buffd/actions", nome: "<server>" };
const bloqueado = detalhePr({ ...limpo, checks: "falhou", pendencias: [falha] });
assert.ok(bloqueado.includes(falha.url));
assert.ok(bloqueado.includes("&lt;server&gt;"));
assert.doesNotMatch(bloqueado, /Delegar o merge/);

const { htmlDelegar } = await import("../web/dialogos/delegar.js");
estado.tarefas = { "pr-concluir": { alvo: "pr", rotulo: "Mesclar" } };
estado.agentes = {};
const aprovada = { ...parcial, status: "ok", auditoria: { revisao: { decisao: "aprovada" } } };
estado.execucoes = [aprovada];
assert.match(htmlDelegar("pr", limpo), /pr-concluir/);
assert.doesNotMatch(htmlDelegar("pr", { ...limpo, base: "f".repeat(40) }), /pr-concluir/);
for (const item of [corrigivel, { ...aprovada, auditoria: null, correcao: { origem: parcial.id } }]) {
  estado.execucoes = [item, aprovada];
  assert.doesNotMatch(htmlDelegar("pr", limpo), /pr-concluir/);
  assert.doesNotMatch(detalhePr(limpo), /Delegar o merge/);
}

const interrompida = { ...parcial, status: "sem confirmação", auditoria: { resultados: parcial.auditoria.resultados } };
estado.execucoes = [interrompida];
assert.deepEqual(aproveitaveis(interrompida, alvo96, "sonnet"), [1]);
assert.deepEqual(aproveitaveis({ ...interrompida, status: "rodando" }, alvo96, "sonnet"), []);
assert.match(htmlPrevia({ alvo: alvo96, partes: ["a", "b"] }, interrompida), /name="parada" required/);
assert.match(htmlDetalhe(interrompida), /Conferir e retomar/);

const { htmlOrcamento } = await import("../web/abas/uso.js");
const consumo = { dia: "2026-12-23", claude: 2, codex: 1, limite: 4 };
assert.match(htmlOrcamento(consumo), /1 chamada disponível/);
assert.match(htmlOrcamento({ ...consumo, limite: 0 }), /0 chamadas disponíveis/);
assert.match(htmlOrcamento({ ...consumo, limite: null }), /sem limite/);
const aguardando = { ...interrompida, status: "na fila" };
estado.execucoes = [aguardando];
assert.equal(grupo(aguardando), "curso");
assert.match(htmlDetalhe(aguardando), /Retirar da fila/);
assert.match(htmlDetalhe({ ...aguardando, status: "pendente", uso: { limite_atingido: true } }), /Limite diário/);

const { htmlAmbiente } = await import("../web/abas/uso.js");
const { modeloDeRevisao } = await import("../web/nucleo/estado.js");
const ambiente = htmlAmbiente([{ nome: "git", uso: "Pasta", aviso: "<teste>" }]);
assert.match(ambiente, /&lt;teste&gt;/);
assert.doesNotMatch(ambiente, /<teste>/);
localStorage.getItem = (chave) => chave === "orquestra.revisor.a" ? "haiku" : "outro";
assert.equal(modeloDeRevisao("a"), "haiku");
assert.equal(modeloDeRevisao("b"), "sonnet");

const { htmlInicio } = await import("../web/abas/central.js");
const { trocarProjeto } = await import("../web/nucleo/estado.js");
const { carregarGithub, GITHUB_VAZIO } = await import("../web/nucleo/github.js");
const local = { repositorio: "" };
const remoto = { repositorio: "gitirana/buffd" };
assert.match(htmlInicio(local, null), /editar-projeto/);
assert.doesNotMatch(htmlInicio(local, null), /Escolher issue/);
assert.match(htmlInicio(remoto, null), /Consultando/);
assert.match(htmlInicio(remoto, GITHUB_VAZIO), /Nenhuma tarefa aberta/);
assert.match(htmlInicio(remoto, { ...GITHUB_VAZIO, erros: ["erro"] }), /Tentar de novo/);
assert.match(htmlInicio(remoto, { ...GITHUB_VAZIO, issues: [{}] }), /Escolher issue/);
assert.match(htmlInicio(remoto, { ...GITHUB_VAZIO, prs: [pr96], erros: ["status"] }), /Escolher PR/);

globalThis.window = { TOKEN: "teste" };
const respostas = [];
globalThis.fetch = () => new Promise((resolve) => respostas.push((valor) => resolve({ ok: true, json: async () => valor })));
trocarProjeto("a");
const antigo = carregarGithub("a");
assert.equal(carregarGithub("a"), antigo);
trocarProjeto("b");
trocarProjeto("a");
const recente = carregarGithub("a");
respostas[1]({ ...GITHUB_VAZIO, prs: [pr96] });
await recente;
respostas[0](GITHUB_VAZIO);
await antigo;
assert.equal(estado.github.prs[0].numero, 96);
globalThis.fetch = async () => { throw new Error("offline"); };
await carregarGithub("a", true);
assert.equal(estado.github.erros.length, 1);

const { ACOES_PROJETO } = await import("../web/dialogos/projeto.js");
const campos = { "#estado-deteccao": {}, "#salvar-projeto": { disabled: true }, "#campos-projeto": { disabled: true } };
const formProjeto = { elements: { caminho: { value: "/pasta" } }, dataset: {}, isConnected: true, querySelector: (id) => campos[id] };
globalThis.document = { querySelector: () => formProjeto };
await ACOES_PROJETO.detectar();
assert.equal(campos["#salvar-projeto"].disabled, false);
assert.match(campos["#estado-deteccao"].textContent, /manualmente/);
globalThis.fetch = async () => ({ ok: true, json: async () => ({ nome: "antigo" }) });
const deteccao = ACOES_PROJETO.detectar();
formProjeto.elements.caminho.value = "/outra";
campos["#estado-deteccao"].textContent = "novo";
await deteccao;
assert.equal(campos["#estado-deteccao"].textContent, "novo");

const { carregarResumos } = await import("../web/componentes/resumo.js");
estado.execucoes = [interrompida];
globalThis.fetch = async () => ({ ok: true, json: async () => ({ resumos: ["antigo"] }) });
const atrasado = carregarResumos("a");
trocarProjeto("b");
trocarProjeto("a");
await atrasado;
assert.equal(estado.resumos, null);
assert.deepEqual(estado.execucoes, []);

await import("./controle.mjs");
