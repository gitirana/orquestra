import { abrirCorrecao } from "../dialogos/auditoria.js";
import { api } from "../nucleo/api.js";
import { aviso } from "../nucleo/aviso.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, faseDoFluxo, rodando } from "../nucleo/estado.js";
import { corrigidaDepois, grupo, podeRepetir, revisaoDe, situacao, superada, versaoAnterior } from "../nucleo/fila.js";
import { duracao, numero as formatarNumero, quando } from "../nucleo/formato.js";
import { abaGithubAberta } from "../nucleo/github.js";
import { abrirExecucao, renderAbaAtual, renderLateral } from "../nucleo/navegacao.js";
import { acaoNaFrase, nomeDaAcao, numeroDaIssue, tituloDaExecucao, trechos, vozDaExecucao, vozDe } from "../nucleo/vozes.js";
import { icone } from "../componentes/icones.js";
import { linkExterno } from "../componentes/links.js";
import { carregarResumos, cartaoResumo, resumoDaExecucao } from "../componentes/resumo.js";
import { argumentosDaEtapa, entregaPendente } from "./issues.js";
import { rodarAcao } from "./fluxo.js";

const MARGEM_ROLAGEM = 30;
let desenhado = "";

const execucaoPorId = (id) => estado.execucoes.find((e) => e.id === id);
const issueDa = (e) => estado.github?.issues.find((i) => i.numero === numeroDaIssue(e));

export function resumoUso(uso) {
  if (!uso) return "";
  if (uso.entrada !== undefined) {
    const total = (uso.entrada || 0) + (uso.cache_lido || 0) + (uso.cache_criado || 0);
    return `${formatarNumero(total)} tokens lidos · ${formatarNumero(uso.saida)} escritos${uso.custo ? ` · US$ ${Number(uso.custo).toFixed(2).replace(".", ",")}` : ""}`;
  }
  return uso.prompt_caracteres ? `prompt de ${formatarNumero(uso.prompt_caracteres)} caracteres` : "";
}

const RESULTADOS = {
  manual: "Confira o diff e rode a suíte do projeto.",
  testada: "Os testes passaram. A revisão independente ainda está pendente.",
  aprovada: "Os testes passaram e o Codex aprovou o diff local. A decisão de publicar é sua.",
  corrigir: "O Codex encontrou problemas. Confira os achados antes de continuar.",
  falhou: "A suíte falhou. Confira o registro dos testes.",
  ambiente: "A execução dos testes falhou. Verifique a configuração e as dependências.",
  "sem testes": "Nenhum teste executado foi confirmado.",
  bloqueada: "O Codex não conseguiu concluir a revisão.",
  invalida: "A resposta do Codex não passou na validação.",
};

function evidencias(correcao) {
  return (correcao.rodadas || []).map((r) => {
    const testes = (r.testes || []).map((t) => `<p><code>${esc(t.comando)}</code> · ${esc(t.resultado)} · ${esc(t.segundos)} s</p>`).join("");
    const achados = (r.revisao?.achados || []).map((a) => `<p><code>${esc(a.arquivo)}:${esc(a.linha)}</code> ${esc(a.problema)}</p>`).join("");
    return `<details open><summary>Tentativa ${r.numero} · ${esc(r.resultado)}${r.segundos != null ? " · " + r.segundos + " s" : ""}</summary>
      ${r.pasta ? `<code>${esc(r.pasta)}</code>` : ""}
      ${testes}
      ${r.custo_sonnet != null ? `<p class="meta">Sonnet · US$ ${Number(r.custo_sonnet).toFixed(4)}</p>` : ""}
      ${r.tokens_codex != null ? `<p class="meta">Codex · ${formatarNumero(r.tokens_codex)} tokens</p>` : ""}
      ${r.revisao ? `<p>Codex · ${esc(r.revisao.motivo)}</p>${achados}` : ""}
      ${r.checks ? `<p class="meta">Checks no PR · ${esc(r.checks)}</p>` : ""}
    </details>`;
  }).join("");
}

function explicacao(e) {
  if (e.uso?.limite_atingido) return "Orçamento diário esgotado. Confira a aba Uso antes de continuar.";
  if (e.correcao?.impedimento) return e.correcao.impedimento;
  if (e.correcao && e.status === "pendente" && versaoAnterior(e)) return "A base ou o PR mudou. Esta correção pertence à versão anterior.";
  if (e.correcao && e.status === "pendente") return RESULTADOS[e.correcao.rodadas?.at(-1)?.resultado] || RESULTADOS.manual;
  if (e.status === "na fila") return "Aguardando a tarefa anterior. Nenhum agente foi chamado.";
  const revisao = revisaoDe(e);
  if (versaoAnterior(e) && e.status !== "rodando") return "Esta revisão pertence a outra versão. Confira o diff atual antes de continuar.";
  if (e.status === "pendente" && corrigidaDepois(e)) return "A correção já foi feita. Falta revisar de novo para liberar a entrega.";
  if (revisao && ["pendente", "ok"].includes(e.status)) return revisao.motivo;
  if (e.status === "erro") return "O agente parou com erro. O registro abaixo mostra onde.";
  if (e.status === "sem executor") return "Todos os agentes desta etapa estavam sem cota ou não instalados.";
  if (e.status === "sem confirmação") return "O painel fechou antes do fim. Confira o terminal, a branch e o diff antes de repetir.";
  if (e.status === "rodando" && e.agente === "terminal") return "A sessão está aberta numa janela de terminal. Termina quando a janela fechar.";
  return "";
}

function botaoFluxo(rotulo, fase, e, principal) {
  return `<button class="${principal ? "primario" : ""}" data-acao="seguir-fluxo" data-fase="${esc(fase)}" data-id="${esc(e.id)}">${esc(rotulo)}</button>`;
}

function botoesDaExecucao(e) {
  if (e.status === "na fila") return `<button data-acao="cancelar-execucao" data-id="${esc(e.id)}">Retirar da fila</button>`;
  if (e.status === "rodando") return `<button data-acao="cancelar-execucao" data-id="${esc(e.id)}">Cancelar execução</button>`;
  if (e.correcao) {
    const origem = execucaoPorId(e.correcao.origem);
    const ver = origem ? `<button data-acao="ir-execucao" data-id="${esc(origem.id)}">Ver revisão original</button>` : "";
    return ver + (grupo(e) === "atencao" ? `<button data-acao="dispensar" data-id="${esc(e.id)}">Arquivar aviso</button>` : "");
  }
  if (e.auditoria) {
    const deixar = grupo(e) === "atencao" ? `<button data-acao="dispensar" data-id="${esc(e.id)}">Deixar para lá</button>` : "";
    if (superada(e)) return deixar;
    const rotulo = versaoAnterior(e) || e.status === "ok" ? "Nova revisão" : "Conferir e retomar";
    return `<button class="primario" data-acao="auditar-pr" data-numero="${e.alvo.numero}" data-id="${esc(e.id)}">${rotulo}</button>` + deixar;
  }
  if (grupo(e) === "atencao") {
    const deixar = `<button data-acao="dispensar" data-id="${esc(e.id)}">Deixar para lá</button>`;
    const corrigir = revisaoDe(e)?.decisao === "corrigir" && e.status === "pendente" && e.alvo?.numero && faseDoFluxo("corrigir");
    if (corrigir && !corrigidaDepois(e)) {
      const etapa = corrigir.etapas.find((i) => i.tipo === "ia");
      return botaoFluxo(etapa ? `Corrigir com ${vozDe(etapa.executores[0]).nome}` : "Corrigir", "corrigir", e, true) + deixar;
    }
    if (podeRepetir(e)) return botaoFluxo(corrigidaDepois(e) ? `${nomeDaAcao(e.acao)} de novo` : "Rodar de novo", e.acao, e, e.status !== "sem confirmação") + deixar;
    return deixar;
  }
  const issue = issueDa(e);
  const seguinte = issue && e.status === "ok" && !superada(e) ? entregaPendente(issue, e.id) : null;
  return seguinte ? botaoFluxo(`Seguir: ${acaoNaFrase(seguinte.nome)}`, seguinte.nome, e, true) : "";
}

function htmlAchados(e) {
  const achados = revisaoDe(e)?.achados || [];
  if (e.correcao) {
    const { achado, pasta } = e.correcao;
    return `<p><code>${esc(achado.arquivo)}:${achado.linha}</code> · ${esc(achado.problema)}</p>${evidencias(e.correcao) || (pasta ? `<h3>Pasta isolada</h3><code>${esc(pasta)}</code>` : "")}`;
  }
  if (!achados.length) return "";
  const pode = e.auditoria && e.status === "pendente" && revisaoDe(e)?.decisao === "corrigir" && !versaoAnterior(e) && !superada(e);
  const corrigir = (i) => pode ? `<button class="mini" data-acao="corrigir-achado" data-id="${esc(e.id)}" data-indice="${i}">Preparar correção</button>` : "";
  return `<h3>${achados.length === 1 ? "O que corrigir" : `${achados.length} pontos para corrigir`}</h3><ul class="achados">${achados.map((a, i) => `<li><code>${esc(a.arquivo)}:${esc(a.linha)}</code><span>${esc(a.problema)}</span>${corrigir(i)}</li>`).join("")}</ul>`;
}

function htmlAuditoria(e) {
  if (!e.auditoria) return "";
  const { sha, base, total, repositorio } = e.alvo;
  const { resultados, checks } = e.auditoria;
  const validas = Object.values(resultados).filter((r) => ["aprovada", "corrigir"].includes(r.decisao)).length;
  const linhas = Object.entries(resultados).map(([i, r]) => `<li><strong>Parte ${esc(i)} · ${esc(r.decisao)}</strong><span>${esc(r.motivo)}</span></li>`);
  return `<p class="meta">${esc(repositorio)} · base <code title="${esc(base)}">${esc(base.slice(0, 10))}</code> → <code title="${esc(sha)}">${esc(sha.slice(0, 10))}</code>${checks ? " · Checks: " + esc(checks) : ""}</p>
    <details><summary>${validas} de ${total} partes revisadas</summary><ol class="achados">${linhas.join("")}</ol></details>`;
}

function htmlCaminho(e) {
  if (e.auditoria) return "";
  const partes = trechos(e, Date.now() / 1000);
  if (partes.length < 2) return "";
  const texto = (parte, ultimo) => {
    if (parte.pulou) return /instalad/.test(parte.motivo) ? "não instalado" : "sem cota, passou a vez";
    if (ultimo && e.status === "rodando") return "trabalhando agora";
    return `${partes.some((p) => p.pulou) && ultimo ? "assumiu, " : ""}${duracao(parte.inicio, parte.fim)}`;
  };
  return `<h3>Quem tocou</h3><ol class="caminho">${partes.map((p, i) => `<li class="${p.pulou ? "pulou" : ""}"><strong>${esc(p.voz.nome)}</strong><span>${texto(p, i === partes.length - 1)}</span></li>`).join("")}</ol>`;
}

export function htmlDetalhe(e) {
  const s = situacao(e);
  const tempo = e.status === "sem confirmação" ? "" : duracao(e.inicio, e.fim);
  const meta = [e.acao ? nomeDaAcao(e.acao) : "", vozDaExecucao(e).nome, quando(e.inicio), tempo].filter(Boolean);
  const numero = numeroDaIssue(e);
  const url = issueDa(e)?.url || e.alvo?.url;
  const botoes = botoesDaExecucao(e);
  const texto = explicacao(e);
  const resumo = resumoDaExecucao(e.id);
  return `
    <div class="detalhe-topo"><span class="situacao ${s.grupo}">${icone(s.icone, 16)}${esc(s.rotulo)}</span><button class="so-icone fechar-detalhe" data-acao="fechar-detalhe" aria-label="Fechar detalhe">${icone("fechar")}</button></div>
    <h2>${esc(tituloDaExecucao(e))}</h2>
    <p class="meta">${numero ? `${url ? linkExterno(url, `#${numero}`) : `#${numero}`} · ` : ""}${esc(meta.join(" · "))}</p>
    ${texto ? `<p class="explicacao">${esc(texto)}</p>` : ""}
    ${htmlAuditoria(e)}
    ${htmlAchados(e)}
    ${botoes ? `<div class="botoes acoes">${botoes}</div>` : ""}
    ${htmlCaminho(e)}
    ${resumo ? cartaoResumo(resumo) : ""}
    <div class="registro-topo"><h3>Registro</h3><span id="uso-aberta">${esc(resumoUso(e.uso))}</span></div>
    <pre id="log" tabindex="0"></pre>`;
}

function assinatura(e) {
  return JSON.stringify([e.id, e.status, e.tentativas, e.correcao?.rodadas, versaoAnterior(e), grupo(e), superada(e), corrigidaDepois(e), resumoDaExecucao(e.id), tituloDaExecucao(e), Boolean(estado.fluxo), entregaPendente({ numero: e.alvo?.numero }, e.id)?.nome]);
}

export function atualizarDetalhe() {
  const alvo = $("#detalhe");
  if (!alvo) return;
  const aberta = execucaoPorId(estado.aberta);
  alvo.classList.toggle("aberto", Boolean(aberta) && estado.detalheAberto);
  if (!aberta) {
    desenhado = "";
    alvo.innerHTML = `<div class="vazio">Escolha uma execução para ver o que aconteceu.</div>`;
    return;
  }
  const nova = assinatura(aberta);
  if (nova === desenhado && $("#log")) return;
  desenhado = nova;
  alvo.innerHTML = htmlDetalhe(aberta);
  estado.cursor = 0;
  acompanharExecucao().catch((erro) => aviso(erro.message, true));
}

async function acompanharExecucao() {
  const id = estado.aberta;
  const log = $("#log");
  if (!id || !log) return;
  const desde = estado.cursor;
  const dados = await api(`/api/execucoes/${id}?desde=${desde}`);
  if (id !== estado.aberta || log !== $("#log") || desde !== estado.cursor) return;
  const noFim = log.scrollTop + log.clientHeight >= log.scrollHeight - MARGEM_ROLAGEM;
  if (dados.linhas.length) log.textContent += (desde ? "\n" : "") + dados.linhas.join("\n");
  else if (!log.textContent) log.textContent = "Sem saída registrada.";
  estado.cursor = dados.proximo;
  if (noFim) log.scrollTop = log.scrollHeight;
  $("#uso-aberta").textContent = resumoUso(dados.uso);
  const indice = estado.execucoes.findIndex((e) => e.id === id);
  if (indice >= 0 && estado.execucoes[indice].status !== dados.status) {
    estado.execucoes[indice] = { ...estado.execucoes[indice], ...dados, linhas: undefined };
    await carregarResumos(estado.atual).catch((erro) => aviso(`Resumo indisponível: ${erro.message}`, true));
    renderLateral();
    renderAbaAtual();
  }
}

export async function acompanharRodando() {
  if (!estado.atual || document.hidden || !rodando().length) return;
  const id = estado.atual;
  const sessao = estado.sessao;
  if (estado.aba === "central" && execucaoPorId(estado.aberta)?.status === "rodando") await acompanharExecucao();
  if (sessao !== estado.sessao) return;
  const execucoes = await api(`/api/execucoes?projeto=${id}`);
  if (sessao !== estado.sessao) return;
  estado.execucoes = execucoes;
  renderLateral();
  if (estado.aba === "central" || (abaGithubAberta() && estado.github)) renderAbaAtual();
}

function seguirFluxo(d) {
  const e = execucaoPorId(d.id);
  const fase = faseDoFluxo(d.fase);
  if (!e || !fase) return aviso("Atualize os dados e tente de novo");
  const alvo = e.alvo?.numero ? String(e.alvo.numero) : "";
  const issue = issueDa(e);
  const argumentos = issue ? argumentosDaEtapa(fase, issue) : fase.argumentos.map(() => alvo);
  return rodarAcao(fase.nome, argumentos, false, false, alvo);
}

export const ACOES_EXECUCOES = {
  "corrigir-achado": abrirCorrecao,
  "ir-execucao": (d) => abrirExecucao(d.id),
  "abrir-execucao": (d) => {
    estado.aberta = d.id;
    estado.detalheAberto = true;
    renderAbaAtual();
  },
  "fechar-detalhe": () => {
    estado.detalheAberto = false;
    renderAbaAtual();
  },
  "seguir-fluxo": seguirFluxo,
  "cancelar-execucao": async (d) => {
    await api(`/api/execucoes/${d.id}/cancelar`, { metodo: "POST" });
    aviso("Cancelando a execução…");
  },
};
