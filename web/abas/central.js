import { api } from "../nucleo/api.js";
import { $, esc, trocar } from "../nucleo/dom.js";
import { estado, faseDoFluxo, projetoAtual } from "../nucleo/estado.js";
import { dispensar, devolver, grupo, revisaoDe, situacao } from "../nucleo/fila.js";
import { duracao, normalizar, quantidade, tempoRelativo } from "../nucleo/formato.js";
import { carregarGithub } from "../nucleo/github.js";
import { ORDEM_DAS_VOZES, nomeDaAcao, numeroDaIssue, tituloDaExecucao, vozDaExecucao, vozDe } from "../nucleo/vozes.js";
import { avisoComDesfazer } from "../nucleo/aviso.js";
import { abrirAba, htmlAtualizar, renderLateral } from "../nucleo/navegacao.js";
import { carregarResumos } from "../componentes/resumo.js";
import { htmlPauta } from "../componentes/pauta.js";
import { icone } from "../componentes/icones.js";
import { atualizarDetalhe } from "./execucoes.js";
import { htmlRegras } from "./etapas.js";
import { rodarAcao } from "./fluxo.js";

const GRUPOS = [["atencao", "Esperando você"], ["curso", "Em curso"], ["fim", "Histórico"]];
const PAGINA = 20;
const TELA_LARGA = "(min-width: 1101px)";
const ICONE_PRIORIDADE = {
  risco: "espera",
  decisao: "espera",
  falha: "espera",
  ativo: "curso",
  disponivel: "parado",
  encerrado: "feito",
  bloqueada: "parado",
};
const CLASSE_PRIORIDADE = {
  risco: "atencao",
  decisao: "atencao",
  falha: "atencao",
  ativo: "curso",
  disponivel: "",
  encerrado: "feito",
};
const ROTULO_PROCESSO = {
  desconhecido: "Desconhecido",
  ativo: "Em execução",
  encerrado: "Encerrado",
  erro: "Com erro",
};
const ROTULO_ENTREGA = {
  ausente: "Ausente",
  registrada: "Registrada",
  verificada: "Verificada",
  desatualizada: "Desatualizada",
};
const ROTULO_DECISAO = {
  dispensada: "Dispensada",
  pendente: "Pendente",
  aprovada: "Aprovada",
  ajuste: "Pede ajuste",
  rejeitada: "Rejeitada",
};
const ROTULO_SESSAO = {
  atual: "Atual",
  trocar: "Troca necessária",
  "troca necessária": "Troca necessária",
};
let busca = "";
let projeto = null;
let limite = PAGINA;

const doProjeto = () => estado.execucoes.filter((e) => e.projeto === estado.atual);

function separar(lista) {
  const grupos = { atencao: [], curso: [], fim: [] };
  for (const e of [...lista].sort((a, b) => b.inicio - a.inicio)) grupos[grupo(e)].push(e);
  return grupos;
}

function corresponde(e) {
  const termo = normalizar(busca.trim());
  if (!termo) return true;
  return normalizar([tituloDaExecucao(e), e.titulo, e.agente, vozDaExecucao(e).nome, e.acao, e.id, e.alvo?.sha, e.alvo?.base, numeroDaIssue(e) ? `#${numeroDaIssue(e)}` : "", revisaoDe(e)?.motivo].join(" ")).includes(termo);
}

export function manchete({ atencao, curso }) {
  const ordem = (voz) => ORDEM_DAS_VOZES.indexOf(voz.id);
  const vozes = [...new Set(curso.map(vozDaExecucao).sort((a, b) => ordem(a) - ordem(b)).map((voz) => voz.nome))];
  const trabalhando = vozes.length ? `${new Intl.ListFormat("pt-BR").format(vozes)} ${vozes.length > 1 ? "seguem" : "segue"} trabalhando.` : "";
  if (atencao.length) {
    const titulo = atencao.length === 1 ? "Uma tarefa espera você" : `${quantidade(atencao.length)} tarefas esperam você`;
    return { titulo, apoio: trabalhando || "Nenhum agente trabalhando agora." };
  }
  if (curso.length) return { titulo: "Nada espera você", apoio: trabalhando };
  return { titulo: "Tudo em dia", apoio: "Nenhum agente trabalhando agora." };
}

export function linha(e) {
  const s = situacao(e);
  const detalhe = [numeroDaIssue(e) ? `#${numeroDaIssue(e)}` : "", e.acao ? nomeDaAcao(e.acao) : "", vozDaExecucao(e).nome].filter(Boolean).join(" · ");
  const tempo = e.status === "rodando" ? duracao(e.inicio) : tempoRelativo(e.inicio);
  return `
    <button class="item ${s.grupo} ${e.id === estado.aberta ? "aberta" : ""}" data-acao="abrir-execucao" data-id="${esc(e.id)}" data-foco="item-${esc(e.id)}" ${e.id === estado.aberta ? 'aria-current="true"' : ""}>
      ${icone(s.icone)}
      <span class="item-corpo"><strong>${esc(tituloDaExecucao(e))}</strong><span>${esc(detalhe)}${e.simulada ? " · simulação" : ""}</span></span>
      <span class="item-lado"><span class="item-situacao">${esc(s.rotulo)}</span><span>${tempo}</span></span>
    </button>`;
}

export function htmlFila(lista) {
  const encontrados = lista.filter(corresponde);
  if (!encontrados.length) return `<div class="vazio">Nada encontrado para “${esc(busca.trim())}”.<br><button data-acao="limpar-central">Limpar busca</button></div>`;
  const grupos = separar(encontrados);
  return GRUPOS.filter(([chave]) => grupos[chave].length)
    .map(([chave, rotulo]) => {
      const visiveis = chave === "fim" ? grupos.fim.slice(0, limite) : grupos[chave];
      const sobra = grupos[chave].length - visiveis.length;
      return `<h2 class="grupo">${rotulo} <span>${grupos[chave].length}</span></h2>${visiveis.map(linha).join("")}${sobra ? `<button class="discreto" data-acao="mais-central">Mostrar mais ${Math.min(sobra, PAGINA)}</button>` : ""}`;
    })
    .join("");
}

function primeirosPassos(projeto, github) {
  if (!projeto?.repositorio) return ["Projeto local cadastrado", "Conecte o GitHub para revisar pull requests ou use o fluxo local.", "editar-projeto", "Conectar GitHub"];
  if (!github) return ["Consultando o GitHub…", "Você já pode conferir as ferramentas e definir o limite diário."];
  if (github.prs.length) return ["Comece por um pull request", "Escolha o PR e confira o diff antes de enviar qualquer parte ao revisor.", "prs", "Escolher PR"];
  if (github.issues.length) return ["Escolha a primeira tarefa", "Abra uma issue para conferir a próxima ação.", "issues", "Escolher issue"];
  if (github.erros.length) return ["Consulta incompleta", "Confira a conexão e o acesso ao repositório em Uso, na opção Verificar ambiente.", "atualizar", "Tentar de novo"];
  return ["Nenhuma tarefa aberta", "Quando houver um pull request ou uma issue, você poderá começar por aqui.", "atualizar", "Atualizar"];
}

export function htmlInicio(projeto, github) {
  const [titulo, texto, acao, rotulo] = primeirosPassos(projeto, github);
  const destino = ["prs", "issues"].includes(acao) ? `data-acao="aba" data-aba="${acao}"` : `data-acao="${acao}"`;
  return `
  <div class="vazio vazio-inicial">
    <svg width="220" height="96" viewBox="0 0 220 96" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
      <path d="M8 20h204M8 48h204M8 76h204" opacity=".25"/>
      <rect x="24" y="11" width="62" height="18" rx="5" class="mancha"/><rect x="96" y="39" width="38" height="18" rx="5"/><rect x="142" y="67" width="54" height="18" rx="5"/>
      <path d="M91 20v28M138 48v28" stroke-dasharray="3 5"/>
    </svg>
    <h2 role="status">${titulo}</h2>
    <p>${texto}</p>
    <div class="botoes">
      ${acao ? `<button class="primario" ${destino}>${rotulo}</button>` : ""}
      ${!projeto?.repositorio ? '<button data-acao="aba" data-aba="fluxo">Fluxo local</button>' : ""}
      <button data-acao="aba" data-aba="uso">Ambiente e orçamento</button>
    </div>
  </div>`;
}

function prepararProjeto() {
  if (projeto === estado.atual) return;
  projeto = estado.atual;
  busca = "";
  limite = PAGINA;
}

function iconeEtapa(etapa) {
  if (etapa.bloqueada && etapa.eixos?.entrega === "ausente") return icone("parado");
  return icone(ICONE_PRIORIDADE[etapa.prioridade] || "parado");
}

function classeEtapa(etapa) {
  if (etapa.bloqueada && etapa.eixos?.entrega === "ausente") return "bloqueada";
  return CLASSE_PRIORIDADE[etapa.prioridade] || "";
}

function resumoAgenteEtapa(etapa) {
  const exec = etapa.executor || {};
  if (!exec.nome && !exec.cli) return "Sem agente";
  const voz = vozDe(exec.nome || exec.cli).nome;
  const modelo = exec.modelo_efetivo || exec.modelo_solicitado || "Padrão";
  return `${voz} · ${modelo}`;
}

function faixaEixos(eixos) {
  if (!eixos) return "";
  const itens = [
    ["Processo", ROTULO_PROCESSO[eixos.processo] || eixos.processo],
    ["Entrega", ROTULO_ENTREGA[eixos.entrega] || eixos.entrega],
    ["Decisão", ROTULO_DECISAO[eixos.decisao] || eixos.decisao],
    ["Sessão", ROTULO_SESSAO[eixos.sessao] || eixos.sessao],
  ];
  return `<div class="eixos-inline" aria-label="Eixos independentes">${itens.map(([k, v], i) => `${i ? '<span class="eixo-sep">·</span>' : ""}<span class="eixo-par"><span>${k}</span><strong>${esc(v)}</strong></span>`).join("")}</div>`;
}

function trilhaVisualEtapas(etapas, etapaAberta) {
  if (!etapas?.length) return "";
  const nos = etapas.map((e, i) => {
    const classe = classeEtapa(e);
    const aberta = e.nome === etapaAberta;
    const seta = i ? `<span class="trilha-seta" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M2 8h11M9.5 4.5 13 8l-3.5 3.5"/></svg></span>` : "";
    return `${seta}<button type="button" class="trilha-no ${classe} ${aberta ? "ativa" : ""}" data-acao="abrir-etapa" data-fase="${esc(e.nome)}" ${aberta ? 'aria-current="true"' : ""}>
      <span class="trilha-no-topo">
        <span class="trilha-ponto" aria-hidden="true"></span>
        <code>${esc(e.nome)}</code>
        <span class="trilha-situacao">${esc(e.texto_situacao || "")}</span>
      </span>
      <strong>${esc(e.titulo)}</strong>
      <span class="trilha-chips">
        ${e.papel ? `<span class="chip-papel">${esc(e.papel)}</span>` : ""}
        <span class="chip-modelo">${esc(resumoAgenteEtapa(e))}</span>
      </span>
    </button>`;
  }).join("");
  return `<div class="trilha-agora" role="list" aria-label="Mapa das etapas">${nos}</div>`;
}

export function htmlOrientacao(orientacao, desconectado = false, etapaAberta = null) {
  const d = orientacao.destaque || {};
  const entrega = orientacao.entrega;
  const andamento = orientacao.andamento || { entregues: 0, total: 0 };
  const migalha = [orientacao.projeto?.nome, entrega?.id, entrega?.versao].filter(Boolean).join(" · ");
  const classe = CLASSE_PRIORIDADE[d.prioridade] || "";
  const simbolo = icone(ICONE_PRIORIDADE[d.prioridade] || "feito", 18);
  const podeBotaoHero = !desconectado && d.etapa && (d.disparo || ["decisao", "risco"].includes(d.prioridade)) && d.acao !== "Fechar terminal";
  const pct = andamento.total ? Math.round((andamento.entregues / andamento.total) * 100) : 0;
  return `
    <section class="orientacao" aria-label="Orientação atual">
      <div class="orientacao-topo">
        <div>
          <span class="orientacao-migalha">${esc(migalha)}</span>
          <h1>${esc(d.titulo || "Tudo em dia")}</h1>
        </div>
        <div class="orientacao-meta">
          ${d.aviso_sessao ? `<span class="sessao-selo" role="status">${icone("espera", 14)}<span>${esc(d.aviso_sessao)}</span></span>` : ""}
          <div class="orientacao-progresso">
            <div class="progresso-trilho" aria-hidden="true"><div class="progresso-preenchido" style="width:${pct}%"></div></div>
            <p class="orientacao-andamento">${andamento.entregues} de ${andamento.total} entregas registradas</p>
          </div>
        </div>
      </div>
      ${desconectado ? `<div class="faixa faixa-discreta" role="status"><span>Sem comunicação com o servidor · exibindo última leitura. Reconcilie antes de executar.</span><button data-acao="atualizar">Atualizar dados</button></div>` : ""}
      ${trilhaVisualEtapas(orientacao.etapas, etapaAberta ?? d.etapa)}
      <div class="orientacao-hero ${classe}">
        <div class="orientacao-corpo">
          <div class="orientacao-acao-linha">
            <span class="situacao ${classe}">${simbolo}<span>${esc(d.acao || "Orientação")}</span></span>
            ${d.bloqueio_seguinte ? `<span class="bloqueio-pill">${esc(d.bloqueio_seguinte)}</span>` : ""}
          </div>
          <p class="explicacao">${esc(d.texto || "")}</p>
        </div>
        ${podeBotaoHero ? `<div class="botoes"><button data-acao="acao-destaque" data-etapa="${esc(d.etapa)}">${esc(d.acao)}</button></div>` : ""}
      </div>
      ${d.eixos ? `<details class="eixos-detalhe"><summary>Detalhes de estado (4 eixos)</summary>${faixaEixos(d.eixos)}</details>` : ""}
    </section>`;
}

export function htmlEtapasAgora(orientacao, etapaAberta) {
  const etapas = orientacao.etapas || [];
  const auxiliares = orientacao.auxiliares || [];
  const obs = orientacao.observabilidade || {};
  const controle = orientacao.controle;
  const linhas = etapas.map((e) => {
    const aberta = e.nome === etapaAberta;
    const classe = classeEtapa(e);
    return `
      <button class="etapa-linha ${classe} ${aberta ? "aberta" : ""}" data-acao="abrir-etapa" data-fase="${esc(e.nome)}" data-foco="etapa-${esc(e.nome)}" ${aberta ? 'aria-current="true"' : ""}>
        ${iconeEtapa(e)}
        <span class="item-corpo"><strong>${esc(e.titulo)}</strong><span class="etapa-sub">${esc(e.nome)}${e.papel ? ` · <span class="chip-papel">${esc(e.papel)}</span>` : ""}</span></span>
        <span class="etapa-agente"><span class="chip-modelo">${esc(resumoAgenteEtapa(e))}</span></span>
        <span class="item-lado"><span class="item-situacao">${esc(e.texto_situacao)}</span></span>
      </button>`;
  }).join("");

  const blocoAux = auxiliares.length ? `
    <details class="etapa-auxiliares">
      <summary>Ações auxiliares (${auxiliares.length}) · não contam como entregas</summary>
      <div class="auxiliares-lista">
        ${auxiliares.map((a) => `<button class="discreto" data-acao="abrir-etapa" data-fase="${esc(a.nome)}">${esc(a.nome)} · ${esc(a.descricao || a.titulo)}</button>`).join("")}
      </div>
    </details>` : "";

  const hooksTxt = obs.hooks_configurados == null
    ? "Desconhecido"
    : `${obs.hooks_configurados} configurado(s) · execuções confirmadas: ${obs.execucoes_confirmadas == null ? "Desconhecido" : obs.execucoes_confirmadas}`;

  const blocoObs = `
    <details class="observabilidade">
      <summary>Agentes, hooks e registros</summary>
      <dl class="fatos">
        <div><dt>Hooks</dt><dd>${esc(hooksTxt)}</dd></div>
        <div><dt>Delegação</dt><dd>${esc(obs.delegacao || "Desconhecida")} (${esc(obs.origem_delegacao || "desconhecida")})</dd></div>
        ${controle?.sessao ? `<div><dt>Controle local</dt><dd>${esc(controle.sessao)}</dd></div>` : ""}
        ${controle?.regras?.length ? `<div><dt>Regras indexadas</dt><dd>${controle.regras.length} (leitura informativa)</dd></div>` : ""}
      </dl>
    </details>`;

  return `<div class="etapas-agora">${linhas}</div>${blocoAux}${blocoObs}`;
}

export function htmlDetalheEtapa(etapa, fase, orientacao, desconectado = false) {
  if (!etapa) return `<div class="vazio">Escolha uma etapa para ver objetivo, evidência e próxima ação.</div>`;
  const classe = classeEtapa(etapa);
  const exec = etapa.executor || {};
  const script = etapa.ultima_evento?.ultimo_script;
  const podeRodar = !desconectado && !etapa.bloqueada && etapa.disparo && fase;
  const progressoFase = fase ? (estado.progresso[fase.nome] || { status: "pendente", pendentes: [], criterios: [] }) : null;
  const semAlvo = Boolean(fase && fase.argumentos.length > 0 && !estado.alvoFluxo);
  const temPrimarioRegras = Boolean(progressoFase && !semAlvo && (progressoFase.pode_aprovar || ((progressoFase.status === "pendente" || progressoFase.status === "bloqueada") && progressoFase.pode_concluir)));
  const descNorm = (etapa.descricao || "").trim();
  const tituloNorm = (etapa.titulo || "").trim();
  const descComPapel = etapa.papel ? `${etapa.papel} · ${tituloNorm}` : "";
  const mostrarDesc = Boolean(descNorm && descNorm !== tituloNorm && descNorm !== descComPapel);
  return `
    <div class="detalhe-topo">
      <div class="detalhe-ident">
        <span class="situacao ${classe}">${iconeEtapa(etapa)}${esc(etapa.texto_situacao)}</span>
        <code>${esc(etapa.nome)}</code>
      </div>
      <button class="so-icone fechar-detalhe" data-acao="fechar-detalhe" aria-label="Fechar detalhe">${icone("fechar")}</button>
    </div>
    <h2>${esc(etapa.titulo)}</h2>
    ${mostrarDesc ? `<p class="explicacao">${esc(descNorm)}</p>` : ""}
    <div class="detalhe-chips">
      ${etapa.papel ? `<span class="chip-papel">${esc(etapa.papel)}</span>` : ""}
      <span class="chip-modelo">${esc(resumoAgenteEtapa(etapa))}</span>
    </div>
    ${etapa.bloqueada_por?.length ? `
      <div class="bloqueio-caixa" role="status">
        <div><strong>Bloqueada</strong><p>${esc(etapa.motivo_bloqueio || `Depende de ${etapa.bloqueada_por.join(", ")}`)}</p></div>
        <button data-acao="abrir-etapa" data-fase="${esc(etapa.bloqueada_por[0])}">Ir para ${esc(etapa.bloqueada_por[0])}</button>
      </div>` : ""}
    ${fase ? htmlRegras(fase) : ""}
    <div class="detalhe-execucao">
      <span class="detalhe-execucao-rotulo">Execução</span>
      <div class="detalhe-execucao-acoes">
        ${podeRodar ? `<button class="${temPrimarioRegras ? "" : "primario"}" data-acao="rodar-etapa-agora" data-fase="${esc(etapa.nome)}">${etapa.terminal ? "Abrir no terminal" : "Rodar agora"}</button>` : ""}
        ${!desconectado && fase ? `<button data-acao="rodar-etapa-agora" data-fase="${esc(etapa.nome)}" data-simular="1">Simular sem cota</button>` : ""}
        <button class="discreto" data-acao="ir-fase-mapa" data-fase="${esc(etapa.nome)}">Abrir no mapa</button>
      </div>
    </div>
    <details class="detalhe-tecnico">
      <summary>Detalhes técnicos (agente, modelo e 4 eixos)</summary>
      ${faixaEixos(etapa.eixos)}
      <dl class="fatos">
        <div><dt>Agente</dt><dd>${esc(exec.nome ? vozDe(exec.nome).nome : "Não definido")} (${esc(exec.origem || "desconhecida")})</dd></div>
        ${exec.terminal ? `<div><dt>Terminal</dt><dd><code>${esc(exec.terminal)}</code></dd></div>` : ""}
        ${exec.cli ? `<div><dt>Cliente</dt><dd><code>${esc(exec.cli)}</code></dd></div>` : ""}
        <div><dt>Modelo solicitado</dt><dd>${esc(exec.modelo_solicitado || "Padrão")}</dd></div>
        <div><dt>Modelo efetivo</dt><dd>${esc(exec.modelo_efetivo || "Desconhecido")}</dd></div>
      </dl>
      ${script ? `<p class="dica">Script auxiliar recente (${esc(script.status || "ok")}): não altera o autor de IA registrado.</p>` : ""}
    </details>`;
}

function alternadorCentral(visao) {
  const btn = (id, rotulo, nomeIcone) => `<button type="button" class="opcao" data-acao="visao-central" data-visao="${id}" aria-pressed="${visao === id}">${icone(nomeIcone, 16)}${rotulo}</button>`;
  return `
    <div class="central-barra">
      <div class="botoes">${btn("etapas", "Etapas", "lista")}${btn("execucoes", "Execuções", "agora")}</div>
      ${htmlAtualizar()}
    </div>`;
}

function escolherAberta(grupos) {
  if (estado.execucoes.some((e) => e.id === estado.aberta) || !matchMedia(TELA_LARGA).matches) return;
  estado.aberta = (grupos.atencao[0] || grupos.curso[0] || grupos.fim[0])?.id || null;
}

function htmlEstrutura() {
  return `
    <section class="palco" id="palco">
      <div class="palco-topo"><div id="manchete"></div>${htmlAtualizar(`<button data-acao="aba" data-aba="issues">${icone("somar", 16)}Iniciar tarefa</button>`)}</div>
      <div id="pauta"></div>
    </section>
    <div class="duas-colunas">
      <section class="lista" aria-label="Fila de trabalho">
        <label class="busca">${icone("busca", 16)}<input type="search" id="busca-fila" aria-label="Buscar na fila" placeholder="Buscar tarefa, agente ou #issue" value="${esc(busca)}"></label>
        <div id="fila"></div>
      </section>
      <section class="detalhe" id="detalhe" aria-label="Detalhe da execução"></section>
    </div>`;
}

export function renderCentral() {
  prepararProjeto();
  const alvo = $("#conteudo");
  const lista = doProjeto();
  const orientacao = estado.orientacao;
  const temEtapas = Boolean(orientacao?.etapas?.length);
  if (temEtapas) {
    estado.visaoCentral ??= "etapas";
    const visao = estado.visaoCentral;
    if (visao === "etapas") {
      const todas = [...orientacao.etapas, ...(orientacao.auxiliares || [])];
      if (!todas.some((e) => e.nome === estado.etapaAberta) && matchMedia(TELA_LARGA).matches) {
        estado.etapaAberta = orientacao.destaque?.etapa || orientacao.etapas[0]?.nome || null;
      }
      const etapa = todas.find((e) => e.nome === estado.etapaAberta) || null;
      const fase = etapa ? faseDoFluxo(etapa.nome) : null;
      trocar(alvo, `
        ${htmlOrientacao(orientacao, estado.desconectado, estado.etapaAberta)}
        ${alternadorCentral("etapas")}
        <div class="duas-colunas">
          <section class="lista" aria-label="Etapas da entrega">${htmlEtapasAgora(orientacao, estado.etapaAberta)}</section>
          <section class="detalhe ${etapa && estado.detalheAberto ? "aberto" : ""}" id="detalhe" aria-label="Detalhe da etapa">${htmlDetalheEtapa(etapa, fase, orientacao, estado.desconectado)}</section>
        </div>`);
      return;
    }
    if (!lista.length) {
      trocar(alvo, `${htmlOrientacao(orientacao, estado.desconectado, estado.etapaAberta)}${alternadorCentral("execucoes")}<div class="vazio">Nenhuma execução registrada para este projeto ainda.</div>`);
      return;
    }
  } else if (!lista.length) {
    trocar(alvo, htmlInicio(projetoAtual(), estado.github));
    return;
  }

  if (!$("#palco")) {
    trocar(alvo, `${temEtapas ? `${alternadorCentral("execucoes")}` : ""}${htmlEstrutura()}`);
  }
  const grupos = separar(lista);
  escolherAberta(grupos);
  const { titulo, apoio } = manchete(grupos);
  const rolagem = $(".pauta-rolagem")?.scrollLeft;
  trocar($("#manchete"), `<h1>${titulo}</h1><p>${esc(apoio)}</p>`);
  trocar($("#pauta"), htmlPauta(lista, estado.aberta));
  const pauta = $(".pauta-rolagem");
  if (pauta) pauta.scrollLeft = rolagem ?? pauta.scrollWidth;
  trocar($("#fila"), htmlFila(lista));
  atualizarDetalhe();
}

function carregar(id, forcar) {
  const sessao = estado.sessao;
  const github = projetoAtual()?.repositorio && carregarGithub(id, forcar);
  if (github) github.then(() => sessao === estado.sessao && estado.aba === "central" && $("#conteudo") && renderCentral()).catch(() => {});
  const prog = api(`/api/projetos/${id}/progresso?alvo=${encodeURIComponent(estado.alvoFluxo)}`)
    .then((p) => { if (id === estado.atual && sessao === estado.sessao) estado.progresso = p; })
    .catch(() => {});
  return Promise.allSettled([carregarResumos(id), prog]);
}

export function buscarNaFila(evento) {
  if (evento.target.id !== "busca-fila" || evento.isComposing) return;
  busca = evento.target.value;
  limite = PAGINA;
  trocar($("#fila"), htmlFila(doProjeto()));
}

export const ABA_CENTRAL = { id: "central", rotulo: "Agora", icone: "agora", semTitulo: true, carregar, render: renderCentral };

export const ACOES_CENTRAL = {
  "visao-central": (d) => {
    estado.visaoCentral = d.visao;
    estado.detalheAberto = false;
    renderCentral();
  },
  "abrir-etapa": (d) => {
    estado.etapaAberta = d.fase;
    estado.detalheAberto = true;
    renderCentral();
    $(`[data-foco="${CSS.escape(`etapa-${d.fase}`)}"]`)?.focus({ preventScroll: true });
  },
  "acao-destaque": (d) => {
    if (!d.etapa) return;
    estado.etapaAberta = d.etapa;
    estado.detalheAberto = true;
    renderCentral();
    const detalhe = $("#detalhe");
    detalhe?.querySelector("button, input")?.focus({ preventScroll: true });
  },
  "ir-fase-mapa": (d) => {
    estado.faseAberta = d.fase;
    estado.detalheAberto = true;
    return abrirAba("fluxo");
  },
  "rodar-etapa-agora": (d) => {
    const fase = faseDoFluxo(d.fase);
    if (!fase) return;
    const args = fase.argumentos.length && estado.alvoFluxo ? [estado.alvoFluxo] : [];
    return rodarAcao(d.fase, args, Boolean(d.simular));
  },
  "limpar-central": () => {
    busca = "";
    $("#busca-fila").value = "";
    renderCentral();
  },
  "mais-central": () => {
    limite += PAGINA;
    renderCentral();
  },
  dispensar: (d) => {
    dispensar(d.id);
    estado.aberta = null;
    renderCentral();
    avisoComDesfazer("Fora da fila. Continua no histórico.", () => {
      devolver(d.id);
      estado.aberta = d.id;
      renderCentral();
    });
  },
};
