import { $, esc, trocar } from "../nucleo/dom.js";
import { estado, projetoAtual } from "../nucleo/estado.js";
import { dispensar, devolver, grupo, revisaoDe, situacao } from "../nucleo/fila.js";
import { duracao, normalizar, quantidade, tempoRelativo } from "../nucleo/formato.js";
import { carregarGithub } from "../nucleo/github.js";
import { ORDEM_DAS_VOZES, nomeDaAcao, numeroDaIssue, tituloDaExecucao, vozDaExecucao } from "../nucleo/vozes.js";
import { avisoComDesfazer } from "../nucleo/aviso.js";
import { htmlAtualizar } from "../nucleo/navegacao.js";
import { carregarResumos } from "../componentes/resumo.js";
import { htmlPauta } from "../componentes/pauta.js";
import { icone } from "../componentes/icones.js";
import { atualizarDetalhe } from "./execucoes.js";

const GRUPOS = [["atencao", "Esperando você"], ["curso", "Em curso"], ["fim", "Histórico"]];
const PAGINA = 20;
const TELA_LARGA = "(min-width: 1101px)";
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

function escolherAberta(grupos) {
  if (estado.execucoes.some((e) => e.id === estado.aberta) || !matchMedia(TELA_LARGA).matches) return;
  estado.aberta = (grupos.atencao[0] || grupos.curso[0] || grupos.fim[0])?.id || null;
}

function montarEstrutura(alvo) {
  alvo.innerHTML = `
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
  if (!lista.length) {
    alvo.innerHTML = htmlInicio(projetoAtual(), estado.github);
    return;
  }
  if (!$("#palco")) montarEstrutura(alvo);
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
  return carregarResumos(id);
}

export function buscarNaFila(evento) {
  if (evento.target.id !== "busca-fila" || evento.isComposing) return;
  busca = evento.target.value;
  limite = PAGINA;
  trocar($("#fila"), htmlFila(doProjeto()));
}

export const ABA_CENTRAL = { id: "central", rotulo: "Agora", icone: "agora", semTitulo: true, carregar, render: renderCentral };

export const ACOES_CENTRAL = {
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
