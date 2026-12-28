import { api } from "../nucleo/api.js";
import { aviso, avisoComDesfazer, tentar } from "../nucleo/aviso.js";
import { $, $$, esc, trocar } from "../nucleo/dom.js";
import { estado, faseDoFluxo } from "../nucleo/estado.js";
import { abrirExecucao, atualizarAbaAtual, carregarEstado, renderLateral, selecionar } from "../nucleo/navegacao.js";
import { tempoRelativo } from "../nucleo/formato.js";
import { acaoNaFrase, cadeiaDeVozes, nomeDaAcao, vozDe } from "../nucleo/vozes.js";
import { ligacoesDoFluxo, seguintesDe } from "../nucleo/ligacoes.js";
import { icone } from "../componentes/icones.js";
import { abrirLigacao, arrastando, desenharMapa, enquadrar, montarMapa, mostrarNo, mudarZoom, organizar } from "../componentes/mapa.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";
import { htmlControle } from "../componentes/controle.js";
import { htmlRegras } from "./etapas.js";

const ARGUMENTO_DE_ALVO = /issue|alvo|numero|número/i;
const STATUS_DO_MOTOR = { ok: "concluiu", pulado: "estava sem cota", falhou: "falhou" };
const LIMITE_TEXTO_ETAPA = 220;
const TIPOS_DE_ETAPA = { script: "Script", gate: "Bloqueio", confirmar: "Confirmação", manual: "Sua parte" };

function carregar(id) {
  return api(`/api/projetos/${id}/progresso?alvo=${encodeURIComponent(estado.alvoFluxo)}`).then((p) => (estado.progresso = p));
}

function rotuloExecutor(executor) {
  const voz = vozDe(executor.nome).nome;
  const origem = executor.terminal && executor.cli ? executor.cli : executor.nome;
  return `${voz} (${origem})${executor.interativo || executor.terminal ? ", no terminal" : ""}`;
}

function opcoesExecutor(atual) {
  const disponiveis = estado.fluxo.executores;
  const lista = disponiveis.some((d) => d.nome === atual) ? disponiveis : [{ nome: atual }, ...disponiveis];
  return lista.map((d) => `<option value="${esc(d.nome)}" ${d.nome === atual ? "selected" : ""}>${esc(rotuloExecutor(d))}</option>`).join("");
}

function linhaExecutor(executor, posicao, total, dados) {
  const papel = posicao === 0 ? "Começa" : `${posicao}ª reserva`;
  return `
    <li>
      <span class="papel">${papel}</span>
      <select data-acao="trocar-executor" aria-label="${papel}" ${dados} data-posicao="${posicao}">${opcoesExecutor(executor)}</select>
      ${posicao > 0 ? `<button type="button" class="so-icone" aria-label="Subir prioridade" title="Subir prioridade" data-acao="subir-executor" ${dados} data-posicao="${posicao}">${icone("subir", 16)}</button>` : ""}
      ${total > 1 ? `<button type="button" class="so-icone" aria-label="Remover da cadeia" title="Remover da cadeia" data-acao="remover-executor" ${dados} data-posicao="${posicao}">${icone("fechar", 16)}</button>` : ""}
    </li>`;
}

function htmlEtapa(fase, etapa) {
  if (etapa.tipo !== "ia") {
    const codigo = etapa.tipo === "script" || etapa.tipo === "gate";
    const texto = esc(etapa.texto.slice(0, LIMITE_TEXTO_ETAPA));
    return `<li class="etapa"><strong>${TIPOS_DE_ETAPA[etapa.tipo] || esc(etapa.tipo)}</strong>${codigo ? `<code>${texto}</code>` : `<p>${texto}</p>`}</li>`;
  }
  const dados = `data-fase="${esc(fase.nome)}" data-indice="${etapa.indice}"`;
  return `
    <li class="etapa etapa-ia"><strong>Agente</strong>
      <ol class="cadeia">${etapa.executores.map((e, i) => linhaExecutor(e, i, etapa.executores.length, dados)).join("")}</ol>
      <button type="button" class="discreto" data-acao="adicionar-executor" ${dados}>${icone("somar", 16)}Adicionar reserva</button>
    </li>`;
}

function semWorkflow() {
  const outros = estado.projetos.filter((p) => p.id !== estado.atual && p.rotas);
  const copiar = outros.length
    ? `<div class="botoes centro"><select id="origem-workflow" class="compacto" aria-label="Projeto de origem">${outros.map((p) => `<option value="${p.id}">${esc(p.nome)}</option>`).join("")}</select><button class="primario" data-acao="importar-workflow">Copiar fluxo</button></div>`
    : `<button data-acao="editar-projeto">Editar projeto</button>`;
  return `
    <div class="vazio vazio-inicial">
      <h2>Este projeto ainda não tem um fluxo</h2>
      <p>Informe o caminho do <code>rotas.json</code> em Editar projeto ou copie o fluxo de outro projeto. Nenhum arquivo existente é sobrescrito.</p>
      ${copiar}
    </div>`;
}

function ultimaExecucao(ultima) {
  if (!ultima) return "Ainda não rodou";
  const instante = Date.parse(ultima.quando) / 1000;
  const autor = ultima.autor_ia || ultima.executor;
  const auxiliar = ultima.ultimo_script ? ` · script ${ultima.ultimo_script.status || "ok"}` : "";
  return `${esc(vozDe(String(autor)).nome)}, ${STATUS_DO_MOTOR[ultima.status] || esc(ultima.status)}${instante ? `, ${tempoRelativo(instante)}` : ""}${auxiliar}`;
}

function podeAgirPelasRegras(progresso) {
  return Boolean(progresso?.pode_aprovar);
}

function botoesRodar(fase) {
  const progresso = estado.progresso[fase.nome];
  const semAlvo = fase.argumentos.length > 0 && !estado.alvoFluxo;
  const temPrimarioRegras = !semAlvo && podeAgirPelasRegras(progresso);
  const argumentos = fase.argumentos
    .map((a, i) => `<label>${esc(a)}<input data-argumento="${esc(fase.nome)}" value="${i === 0 && ARGUMENTO_DE_ALVO.test(a) ? esc(estado.alvoFluxo) : ""}"></label>`)
    .join("");
  const pendentes = progresso?.pendentes?.length ? `<p class="dica">Depende de ${esc(progresso.pendentes.join(", "))}.</p>` : "";
  return `
    <h3>Rodar</h3>
    ${argumentos ? `<div class="argumentos">${argumentos}</div>` : ""}${pendentes}
    <div class="botoes acoes">
      <button class="${temPrimarioRegras ? "" : "primario"}" data-acao="rodar-acao" data-fase="${esc(fase.nome)}">${fase.terminal ? "Abrir no terminal" : "Rodar agora"}</button>
      <button data-acao="rodar-acao" data-fase="${esc(fase.nome)}" data-simular="1">Simular sem gastar cota</button>
    </div>`;
}

function resumoDaFase(fase) {
  if (fase.encadeia.length) return fase.encadeia.map((n) => acaoNaFrase(n)).join(", depois ");
  const etapa = fase.etapas.find((e) => e.tipo === "ia");
  return etapa ? cadeiaDeVozes(etapa.executores).join(", depois ") : "Motor local, sem gastar cota";
}

function linhaFase(fase) {
  const aberta = fase.nome === estado.faseAberta;
  return `
    <button class="item item-fase ${aberta ? "aberta" : ""}" data-acao="abrir-fase" data-fase="${esc(fase.nome)}" data-foco="fase-${esc(fase.nome)}" ${aberta ? 'aria-current="true"' : ""}>
      <span class="item-corpo"><strong>${esc(nomeDaAcao(fase.nome))}</strong><span>${esc(resumoDaFase(fase))}</span></span>
      <span class="item-lado"><code>${esc(fase.nome)}</code></span>
    </button>`;
}

function detalheFase(fase) {
  return `
    <div class="detalhe-topo"><span class="situacao">${ultimaExecucao(fase.ultima)}</span><button class="so-icone fechar-detalhe" data-acao="fechar-detalhe" aria-label="Fechar detalhe">${icone("fechar")}</button></div>
    <h2>${esc(nomeDaAcao(fase.nome))}</h2>
    <p class="explicacao">${esc(fase.descricao)}</p>
    ${htmlControle(estado.fluxo.controle)}
    ${botoesRodar(fase)}
    <h3>Etapas</h3>
    ${fase.encadeia.length ? `<p class="explicacao">Roda em sequência: ${fase.encadeia.map((n) => `<code>${esc(n)}</code>`).join(", ")}.</p>` : `<ol class="etapas">${fase.etapas.map((e) => htmlEtapa(fase, e)).join("")}</ol>`}
    ${htmlRegras(fase)}`;
}

const CHAVE_VISAO = "orquestra.fluxo";
const TELA_ESTREITA = "(max-width: 760px)";

function lerVisao() {
  try {
    return localStorage.getItem(CHAVE_VISAO) || (matchMedia(TELA_ESTREITA).matches ? "lista" : "mapa");
  } catch {
    return "mapa";
  }
}

let visao = null;

function htmlFerramentas() {
  const opcao = (id, nome, rotulo) => `<button type="button" class="opcao" data-acao="visao-fluxo" data-visao="${id}" aria-pressed="${visao === id}">${icone(nome, 16)}${rotulo}</button>`;
  return `
    <div class="fluxo-ferramentas">
      <div class="botoes">${opcao("mapa", "fluxo", "Mapa")}${opcao("lista", "lista", "Lista")}</div>
      <div class="botoes acompanhar"><label class="busca">${icone("issues", 16)}<input id="alvo-fluxo" aria-label="Issue acompanhada" placeholder="Acompanhar a issue nº" value="${esc(estado.alvoFluxo)}"></label><button data-acao="acompanhar-alvo">Acompanhar</button></div>
      ${visao === "mapa" ? `<div class="botoes" style="margin-left:auto"><button type="button" class="opcao" data-acao="alternar-colunas-fluxo" aria-pressed="${estado.colunasFluxo}">${icone("lista", 16)}3ª coluna</button><button type="button" class="organizar" data-acao="mapa-organizar">Organizar cards</button></div>` : ""}
    </div>`;
}

const ACOES_DO_MAPA = {
  reordenar: (dados, destino) => tentar(reordenarExecutor)(dados, destino),
  ligar: (de, para) => tentar(criarLigacao)(de, para),
  limpar: () => {
    estado.detalheAberto = false;
    abrirLigacao(null);
    renderFluxo();
  },
};

function montarVisao() {
  $("#conteudo").innerHTML = visao === "mapa"
    ? `${htmlFerramentas()}<div class="fluxo-mapa"><aside class="lista-fluxo-lateral" id="lista-fluxo-lateral" aria-label="Etapas do fluxo" ${estado.colunasFluxo ? "" : "hidden"}></aside><div id="area-mapa"></div><section class="detalhe" id="detalhe" aria-label="Detalhe da ação"></section></div>`
    : `${htmlFerramentas()}<div class="duas-colunas largas"><section class="lista" aria-label="Ações do fluxo"><div id="lista-fases"></div></section><section class="detalhe" id="detalhe" aria-label="Detalhe da ação"></section></div>`;
  if (visao === "mapa") montarMapa($("#area-mapa"), ACOES_DO_MAPA);
}

function desenharVisao(fases) {
  if (visao !== "mapa") {
    trocar($("#lista-fases"), fases.map(linhaFase).join(""));
    return;
  }
  const lateral = $("#lista-fluxo-lateral");
  if (lateral) {
    lateral.hidden = !estado.colunasFluxo;
    if (estado.colunasFluxo) trocar(lateral, fases.map(linhaFase).join(""));
  }
  const btnCol = $(`[data-acao="alternar-colunas-fluxo"]`);
  if (btnCol) btnCol.setAttribute("aria-pressed", String(estado.colunasFluxo));
  desenharMapa();
}

export function renderFluxo() {
  if (arrastando()) return;
  const f = estado.fluxo;
  if (!f || !f.existe) {
    $("#conteudo").innerHTML = semWorkflow();
    return;
  }
  visao ??= lerVisao();
  if (!faseDoFluxo(estado.faseAberta)) estado.faseAberta = f.fases[0]?.nome;
  if (!$(visao === "mapa" ? "#mapa" : "#lista-fases")) montarVisao();
  const fase = faseDoFluxo(estado.faseAberta);
  const detalhe = $("#detalhe");
  detalhe.classList.toggle("aberto", Boolean(fase) && estado.detalheAberto);
  desenharVisao(f.fases);
  if (fase) trocar(detalhe, detalheFase(fase));
}

async function gravarRegras(acao, mudancas) {
  const { depende, criterios, aprovacao } = faseDoFluxo(acao);
  estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo/regras`, { metodo: "PUT", corpo: { acao, depende, criterios, aprovacao, ...mudancas } });
  api(`/api/projetos/${estado.atual}/orientacao?alvo=${encodeURIComponent(estado.alvoFluxo)}`).then((o) => { estado.orientacao = o; }).catch(() => {});
}

async function definirLigacao(de, para, { sugere, exige }) {
  const { depende } = faseDoFluxo(para);
  const seguintes = seguintesDe(de);
  if (exige !== undefined && exige !== depende.includes(de)) await gravarRegras(para, { depende: exige ? [...depende, de] : depende.filter((n) => n !== de) });
  if (sugere !== undefined && sugere !== seguintes.includes(para)) await gravarRegras(de, { seguinte: sugere ? [...seguintes, para] : seguintes.filter((n) => n !== para) });
  estado.progresso = await api(`/api/projetos/${estado.atual}/progresso?alvo=${encodeURIComponent(estado.alvoFluxo)}`);
}

async function criarLigacao(de, para) {
  const existe = ligacoesDoFluxo().some((l) => l.de === de && l.para === para);
  if (!existe) await definirLigacao(de, para, { sugere: true });
  abrirLigacao(de, para);
  renderFluxo();
}

async function reordenarExecutor(dados, destino) {
  const cadeia = cadeiaDe(dados);
  const [movido] = cadeia.splice(Number(dados.posicao), 1);
  cadeia.splice(destino, 0, movido);
  await salvarCadeia(dados.fase, dados.indice, cadeia);
  $(`[data-foco="${CSS.escape(`ordem-${dados.fase}-${dados.indice}-${destino}`)}"]`)?.focus({ preventScroll: true });
}

export function aoMudarLigacao(evento) {
  const caixa = evento.target.closest("[data-ligacao]");
  if (!caixa) return;
  const { de, para, ligacao } = caixa.dataset;
  tentar(async () => {
    try {
      await definirLigacao(de, para, { [ligacao]: caixa.checked });
    } catch (erro) {
      caixa.checked = !caixa.checked;
      throw erro;
    }
    renderFluxo();
  })();
}

async function salvarCadeia(fase, indice, executores) {
  estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo`, { metodo: "PUT", corpo: { acao: fase, indice: Number(indice), executores } });
  api(`/api/projetos/${estado.atual}/orientacao?alvo=${encodeURIComponent(estado.alvoFluxo)}`).then((o) => { estado.orientacao = o; }).catch(() => {});
  renderFluxo();
  aviso(`${nomeDaAcao(fase)}: ${cadeiaDeVozes(executores).join(", depois ")}`);
}

function cadeiaDe(dados) {
  return [...faseDoFluxo(dados.fase).etapas.find((e) => e.indice === Number(dados.indice)).executores];
}

function confirmarDependencia(mensagem, rodarMesmoAssim) {
  abrirDialogo(
    `<h3>Etapa com dependência pendente</h3><p>${esc(mensagem)}</p>${rodapeDialogo("Rodar mesmo assim")}`,
    async () => rodarMesmoAssim,
  );
}

export async function rodarAcao(acao, argumentos, simular, forcar = false, alvo = estado.alvoFluxo) {
  let resposta;
  try {
    resposta = await api(`/api/projetos/${estado.atual}/fluxo/rodar`, { metodo: "POST", corpo: { acao, argumentos, simular, forcar, alvo: alvo || undefined } });
  } catch (erro) {
    if (erro.status !== 409) throw erro;
    confirmarDependencia(erro.message, () => rodarAcao(acao, argumentos, simular, true, alvo));
    return false;
  }
  if (resposta.terminal) {
    aviso(`Aberto no terminal: ${resposta.comando}`);
    estado.execucoes = [resposta.execucao, ...estado.execucoes.filter((e) => e.id !== resposta.execucao.id)];
    renderLateral();
    atualizarAbaAtual();
    return;
  }
  await abrirExecucao(resposta.execucao.id);
}

export function aoTrocarExecutor(evento) {
  const campo = evento.target.closest("[data-acao='trocar-executor']");
  if (!campo) return;
  const cadeia = cadeiaDe(campo.dataset);
  cadeia[Number(campo.dataset.posicao)] = campo.value;
  tentar(salvarCadeia)(campo.dataset.fase, campo.dataset.indice, cadeia);
}

export const ABA_FLUXO = { id: "fluxo", rotulo: "Fluxo", icone: "fluxo", carregar, render: renderFluxo };

export const ACOES_FLUXO = {
  "visao-fluxo": (d) => {
    visao = d.visao;
    estado.detalheAberto = false;
    try {
      localStorage.setItem(CHAVE_VISAO, visao);
    } finally {
      montarVisao();
      renderFluxo();
    }
  },
  "alternar-colunas-fluxo": () => {
    estado.colunasFluxo = !estado.colunasFluxo;
    renderFluxo();
    if (visao === "mapa") enquadrar();
  },
  "mapa-zoom": (d) => mudarZoom(Number(d.fator)),
  "mapa-enquadrar": () => enquadrar(),
  "mapa-organizar": () => avisoComDesfazer("Cards organizados.", organizar()),
  "abrir-ligacao": (d) => abrirLigacao(d.de, d.para),
  "fechar-ligacao": () => abrirLigacao(null),
  "priorizar-ligacao": async (d) => {
    await gravarRegras(d.de, { seguinte: [d.para, ...seguintesDe(d.de).filter((n) => n !== d.para)] });
    renderFluxo();
    aviso(`${nomeDaAcao(d.para)} será a primeira sugestão`);
  },
  "remover-ligacao": async (d) => {
    const { sugere, exige } = ligacoesDoFluxo().find((l) => l.de === d.de && l.para === d.para);
    await definirLigacao(d.de, d.para, { sugere: false, exige: false });
    abrirLigacao(null);
    renderFluxo();
    avisoComDesfazer("Ligação removida.", tentar(async () => {
      await definirLigacao(d.de, d.para, { sugere, exige });
      renderFluxo();
    }));
  },
  "abrir-fase": (d) => {
    estado.faseAberta = d.fase;
    estado.detalheAberto = true;
    renderFluxo();
    if (visao === "mapa") mostrarNo(d.fase);
  },
  "rodar-acao": (d) => rodarAcao(d.fase, $$(`[data-argumento="${CSS.escape(d.fase)}"]`).map((i) => i.value), Boolean(d.simular)),
  "subir-executor": (d) => {
    const cadeia = cadeiaDe(d);
    const posicao = Number(d.posicao);
    [cadeia[posicao - 1], cadeia[posicao]] = [cadeia[posicao], cadeia[posicao - 1]];
    return salvarCadeia(d.fase, d.indice, cadeia);
  },
  "remover-executor": (d) => {
    const cadeia = cadeiaDe(d);
    cadeia.splice(Number(d.posicao), 1);
    return salvarCadeia(d.fase, d.indice, cadeia);
  },
  "adicionar-executor": (d) => {
    const cadeia = cadeiaDe(d);
    const livre = estado.fluxo.executores.find((e) => !cadeia.includes(e.nome) && !e.interativo) || estado.fluxo.executores[0];
    return salvarCadeia(d.fase, d.indice, [...cadeia, livre.nome]);
  },
  "importar-workflow": async () => {
    const resultado = await api(`/api/projetos/${estado.atual}/importar`, { metodo: "POST", corpo: { origem: $("#origem-workflow").value } });
    await carregarEstado();
    await selecionar(estado.atual);
    aviso(`${resultado.copiados.length} arquivo(s) copiado(s)`);
  },
};
