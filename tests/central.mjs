import assert from "node:assert/strict";

globalThis.localStorage = { getItem: () => null, setItem: () => {} };
const { htmlEtapasAgora, htmlFila, htmlOrientacao, manchete } = await import("../web/abas/central.js");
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

const orientacaoA = {
  esquema: 1,
  projeto: { id: "projeto-exemplo", nome: "Projeto Exemplo" },
  entrega: { id: "EST-001", versao: "V02" },
  andamento: { entregues: 3, total: 4 },
  destaque: {
    prioridade: "decisao",
    titulo: "Conferir ergonomia",
    acao: "Revisar encaixe",
    texto: "Aguardar Tau sobre o encaixe da superfície.",
    etapa: "SUP-03",
    disparo: false,
    aviso_sessao: "Nova sessão antes de executar",
    bloqueio_seguinte: "SUP-04 bloqueada até resolver SUP-03",
    eixos: { processo: "encerrado", entrega: "registrada", decisao: "pendente", sessao: "troca necessária" },
  },
  etapas: [
    { nome: "SUP-03", titulo: "Conferir ergonomia", papel: "QA", prioridade: "decisao", texto_situacao: "Sua decisão", bloqueada: false, executor: { nome: "claude", modelo_solicitado: null, modelo_efetivo: null }, eixos: { entrega: "registrada" } },
    { nome: "SUP-04", titulo: "Registrar decisão", papel: "Design", prioridade: "disponivel", texto_situacao: "Bloqueada", bloqueada: true, executor: { nome: "claude", modelo_solicitado: null, modelo_efetivo: null }, eixos: { entrega: "ausente" } },
  ],
  auxiliares: [{ nome: "controle", titulo: "Controle", descricao: "Conferir sessão" }],
  observabilidade: { hooks_configurados: 3, execucoes_confirmadas: null, delegacao: "Sem confirmação", origem_delegacao: "relatada" },
};
const htmlA = htmlOrientacao(orientacaoA, false);
assert.match(htmlA, /3 de 4 entregas registradas/);
assert.match(htmlA, /Nova sessão antes de executar/);
assert.match(htmlA, /SUP-04 bloqueada/);
assert.match(htmlA, /data-acao="acao-destaque"/);
const listaA = htmlEtapasAgora(orientacaoA, "SUP-03");
assert.match(listaA, /execuções confirmadas: Desconhecido/);
assert.match(listaA, /Ações auxiliares \(1\)/);

const htmlB = htmlOrientacao({
  ...orientacaoA,
  destaque: {
    prioridade: "ativo",
    titulo: "Produzir prova",
    acao: "Acompanhar",
    texto: "claude trabalha em SUP-02 · nenhuma ação necessária",
    etapa: "SUP-02",
    disparo: false,
    aviso_sessao: "",
    bloqueio_seguinte: "",
    eixos: { processo: "ativo", entrega: "ausente", decisao: "dispensada", sessao: "atual" },
  },
}, false);
assert.match(htmlB, /nenhuma ação necessária/);
assert.doesNotMatch(htmlB, /data-acao="acao-destaque"/);

const htmlC = htmlOrientacao({
  ...orientacaoA,
  destaque: {
    prioridade: "decisao",
    titulo: "Conferir ergonomia",
    acao: "Fechar terminal",
    texto: "Entrega registrada · feche o terminal",
    etapa: "SUP-03",
    disparo: false,
    aviso_sessao: "",
    bloqueio_seguinte: "",
    eixos: { processo: "ativo", entrega: "registrada", decisao: "pendente", sessao: "atual" },
  },
}, false);
assert.match(htmlC, /Entrega registrada · feche o terminal/);
assert.doesNotMatch(htmlC, /data-acao="acao-destaque"/);

const htmlDesc = htmlOrientacao(orientacaoA, true);
assert.match(htmlDesc, /Sem comunicação com o servidor/);
assert.doesNotMatch(htmlDesc, /data-acao="acao-destaque"/);

const htmlHostil = htmlOrientacao({
  ...orientacaoA,
  projeto: { id: "x", nome: "<script>alert(1)</script>" },
  destaque: { ...orientacaoA.destaque, titulo: "<img src=x onerror=alert(1)>" },
}, false);
assert.doesNotMatch(htmlHostil, /<script>|<img /);
assert.match(htmlA, /eixos-inline/);

const { htmlProjetos, htmlPlanejador } = await import("../web/abas/projetos.js");
const htmlProj = htmlProjetos([{ id: "p1", nome: "Projeto Exemplo", caminho: "/tmp/a" }], [{ id: "r1", nome: "<script>Ideia</script>", receita: "mvp", descricao: "Sem pasta" }]);
assert.match(htmlProj, /Rascunho sem pasta/);
assert.match(htmlProj, /&lt;script&gt;Ideia&lt;\/script&gt;/);
assert.doesNotMatch(htmlProj, /<script>Ideia/);
const htmlPlan = htmlPlanejador({ id: "r1", nome: "Teste", receita: "mvp", respostas: { revisao: "Sim, revisão cruzada" } });
assert.match(htmlPlan, /REVISOR/);

assert.match(htmlA, /trilha-agora/);
assert.match(htmlA, /chip-papel/);
assert.match(htmlA, /chip-modelo/);
assert.match(htmlA, /eixos-detalhe/);

const { ACOES_CENTRAL, renderCentral } = await import("../web/abas/central.js");
const conteudoFake = {
  _html: "",
  childNodes: [],
  contains: () => false,
  get innerHTML() { return this._html; },
  set innerHTML(v) { this._html = v; this.childNodes = v ? [1] : []; },
};
globalThis.matchMedia = () => ({ matches: true });
globalThis.document = {
  querySelector: (s) => (s === "#conteudo" ? conteudoFake : null),
  activeElement: null,
};
estado.atual = "projeto-exemplo";
estado.projetos = [{ id: "projeto-exemplo", nome: "Projeto Exemplo", caminho: "/tmp/projeto-exemplo" }];
estado.execucoes = [];
estado.orientacao = orientacaoA;
estado.visaoCentral = "etapas";
renderCentral();
assert.match(conteudoFake.innerHTML, /etapas-agora/);
ACOES_CENTRAL["visao-central"]({ visao: "execucoes" });
assert.match(conteudoFake.innerHTML, /Nenhuma execução registrada/);
ACOES_CENTRAL["visao-central"]({ visao: "etapas" });
assert.match(conteudoFake.innerHTML, /etapas-agora/);

const { coletarAgentesDoFormulario, htmlEditorAgentes, opcoesReserva } = await import("../web/dialogos/agentes.js");
const agentesTeste = {
  claude: { rotulo: "Claude Code", modelos: ["haiku", "sonnet", "opus"], fallback: [], formato: "claude-stream", args_modelo: ["--model", "{modelo}"] },
  codex: { rotulo: "<Codex>", modelos: ["padrão"], fallback: ["claude:haiku"], formato: "texto", comando_edicao: ["codex"] },
};
const reservasCodex = opcoesReserva(agentesTeste, "codex");
assert.ok(reservasCodex.some((r) => r.valor === "claude:haiku"));
assert.ok(!reservasCodex.some((r) => r.valor.includes("opus")));
const editorHtml = htmlEditorAgentes(agentesTeste);
assert.match(editorHtml, /&lt;Codex&gt;/);
assert.doesNotMatch(editorHtml, /<Codex>/);
assert.doesNotMatch(editorHtml, /args_modelo/);
const formFake = { querySelectorAll: () => [], elements: {} };
const coletado = coletarAgentesDoFormulario(formFake, agentesTeste, false);
assert.deepEqual(coletado.codex.comando_edicao, ["codex"]);
assert.deepEqual(coletado.claude.args_modelo, ["--model", "{modelo}"]);

const { configurarAbas, htmlAtalho, opcoesPaleta } = await import("../web/nucleo/navegacao.js");
configurarAbas([{ id: "projetos", rotulo: "Projetos" }, { id: "central", rotulo: "Agora" }, { id: "fluxo", rotulo: "Fluxo" }]);
const opcoes = opcoesPaleta();
assert.deepEqual(opcoes.find((o) => o.rotulo === "Ir para Fluxo")?.atalho, ["G", "F"]);
assert.deepEqual(opcoes.find((o) => o.rotulo === "Atualizar dados")?.atalho, ["R"]);
assert.deepEqual(opcoes.find((o) => o.rotulo === "Recolher / expandir barra lateral")?.atalho, ["["]);
assert.match(htmlAtalho(["G", "F"]), /<kbd class="kbd">G<\/kbd><kbd class="kbd">F<\/kbd>/);

const { htmlDetalheEtapa } = await import("../web/abas/central.js");
estado.fluxo = {
  existe: true,
  executores: [],
  fases: [
    { nome: "SUP-03", argumentos: [], depende: ["SUP-02"], criterios: ["<criterio>", "Prova"], aprovacao: true, encadeia: [], seguinte: null },
  ],
};
estado.progresso = {
  "SUP-03": {
    status: "concluida",
    pode_aprovar: true,
    pode_concluir: false,
    pendentes: [],
    criterios: [{ texto: "<criterio>", ok: true }, { texto: "Prova", ok: true }],
  },
};
const detalheEtapaHtml = htmlDetalheEtapa(
  {
    nome: "SUP-03",
    titulo: "<Examinar>",
    papel: "QA",
    prioridade: "decisao",
    texto_situacao: "Sua decisão",
    bloqueada: false,
    disparo: true,
    executor: { nome: "claude", modelo_solicitado: null, modelo_efetivo: null },
    eixos: { processo: "encerrado", entrega: "registrada", decisao: "pendente", sessao: "atual" },
  },
  estado.fluxo.fases[0],
  orientacaoA,
  false,
);
assert.match(detalheEtapaHtml, /secao-regras/);
assert.match(detalheEtapaHtml, /criterios-lista/);
assert.match(detalheEtapaHtml, /Aprovar etapa/);
assert.match(detalheEtapaHtml, /Reabrir para ajuste/);
assert.match(detalheEtapaHtml, /Editar regras/);
assert.match(detalheEtapaHtml, /detalhe-tecnico/);
assert.match(detalheEtapaHtml, /&lt;criterio&gt;/);
assert.match(detalheEtapaHtml, /&lt;Examinar&gt;/);
assert.doesNotMatch(detalheEtapaHtml, /<criterio>|<Examinar>/);
assert.equal((detalheEtapaHtml.match(/class="primario"/g) || []).length, 1);

const planoRico = {
  id: "p2",
  nome: "<Plano M2>",
  receita: "mvp",
  perfil: { id: "interface", versao: "v1" },
  revisao_aprovada: 1,
  revisoes: [{ numero: 1, estado: "aprovada", congelada: true, nota: "R1" }],
  ficha: {
    objetivo: "<Objetivo>",
    publico: "Devs",
    problema: "Lento",
    evidencia_sucesso: "Testes",
    restricoes: "RAM baixa",
    escopo_v1: ["<Item1>"],
    exclusoes: [],
    hipoteses: [],
    pendencias: [],
  },
  respostas: { revisao: "Sim, revisão cruzada" },
  lacunas: { rodada: [{ chave: "ambiente", destino: "respostas", titulo: "Onde roda?", valor: "", opcoes: ["Local"] }], total_abertas: 1, respondidas: 7, total: 8 },
};
const htmlEntrevista = htmlPlanejador(planoRico, { aba: "entrevista" });
assert.match(htmlEntrevista, /Entrevista por lacunas/);
assert.match(htmlEntrevista, /7\/8 respondidas/);
assert.match(htmlEntrevista, /&lt;Plano M2&gt;/);
assert.doesNotMatch(htmlEntrevista, /<Plano M2>/);
const htmlFicha = htmlPlanejador(planoRico, { aba: "ficha" });
assert.match(htmlFicha, /Escopo v1 \(confirmado\)/);
assert.match(htmlFicha, /&lt;Item1&gt;/);
const htmlRevisoes = htmlPlanejador(planoRico, {
  aba: "revisoes",
  comparacao: { de: "R1", para: "atual", diferencas: [{ campo: "ficha.objetivo", rotulo: "Objetivo", tipo: "alterado", antes: "A", depois: "<B>" }] },
});
assert.match(htmlRevisoes, /Aprovada · Congelada/);
assert.match(htmlRevisoes, /&lt;B&gt;/);
const htmlExportar = htmlPlanejador(planoRico, { aba: "exportar", exportacao: { markdown: "# <Plano M2>", excluidos: ["notas_privadas"] } });
assert.match(htmlExportar, /Copiar Markdown/);
assert.match(htmlExportar, /Excluído: notas_privadas/);

const htmlPreparar = htmlPlanejador(planoRico, {
  aba: "preparar",
  preparacao: {
    modo: "github",
    caminho: "/tmp/<pasta>",
    conta: "tau",
    repositorio: "app",
    visibilidade: "privado",
    branch: "main",
    pedir_remoto: true,
    autorizacoes: { escrita_local: "concedida", criar_remoto: "concedida" },
    remoto: { status: "pendente_reconciliacao", dono: "<dono>", repositorio: "app" },
    arquivos: [{ caminho: "README.md", acao: "preservar", motivo: "Arquivo existente" }],
    resumo: { criar: 0, preservar: 1, custos: "0 chamadas de IA", efeitos_remotos: "GitHub (privado)" },
    operacoes: [],
  },
});
assert.match(htmlPreparar, /Preservar · colisão/);
assert.match(htmlPreparar, /Reconciliar dono e ID/);
assert.match(htmlPreparar, /&lt;pasta&gt;/);
assert.match(htmlPreparar, /&lt;dono&gt;/);
assert.doesNotMatch(htmlPreparar, /<pasta>|<dono>/);

const contarPrimarios = (html) => (html.match(/class="[^"]*\bprimario\b/g) || []).length;
assert.ok(contarPrimarios(`${htmlA}${detalheEtapaHtml}`) <= 1);
assert.ok(contarPrimarios(htmlEntrevista) <= 1);
assert.ok(contarPrimarios(htmlFicha) <= 1);
assert.ok(contarPrimarios(htmlRevisoes) <= 1);
assert.ok(contarPrimarios(htmlExportar) <= 1);
assert.ok(contarPrimarios(htmlPreparar) <= 1);
const htmlPrepararPronto = htmlPlanejador(planoRico, {
  aba: "preparar",
  preparacao: {
    modo: "local",
    caminho: "/tmp/app",
    pedir_remoto: true,
    autorizacoes: { escrita_local: "concedida", criar_remoto: "pendente" },
    remoto: { status: "nao_criado" },
    arquivos: [],
    resumo: { criar: 0, preservar: 0, custos: "0", efeitos_remotos: "Só local" },
    operacoes: [],
  },
});
assert.equal(contarPrimarios(htmlPrepararPronto), 1);

const htmlOrganizar = htmlPlanejador(planoRico, {
  aba: "organizar",
  erroCiclo: "Dependência circular detectada: <T1 -> T2 -> T1>",
  autorizarSinc: true,
  organizacao: {
    marcos: [{ id: "M1", titulo: "<Marco 1>", demonstracao: "Prova", orcamento_chamadas: 2 }],
    tarefas: [
      { id: "T1", marco_id: "M1", titulo: "<Tarefa 1>", responsavel: "BUILDER", requisitos: ["<Req>"], teste: "Unit", depende: [] },
    ],
    sincronizacao: {},
    validacao: {
      valido: true,
      ciclos: [],
      ordem_topologica: ["T1"],
      cobertura: [{ requisito: "<Req>", status: "coberto", tarefas: ["T1"] }],
      descobertos: [],
    },
  },
});
assert.match(htmlOrganizar, /Marcos e tarefas/);
assert.match(htmlOrganizar, /Cobertura de requisitos v1/);
assert.match(htmlOrganizar, /&lt;Marco 1&gt;/);
assert.match(htmlOrganizar, /&lt;T1 -&gt; T2 -&gt; T1&gt;/);
assert.doesNotMatch(htmlOrganizar, /<Marco 1>|<Tarefa 1>/);
assert.ok(contarPrimarios(htmlOrganizar) <= 1);

await import("./controle.mjs");
await import("./painel.mjs");
