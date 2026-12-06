import { api } from "../nucleo/api.js";
import { aviso, tentar } from "../nucleo/aviso.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado, faseDoFluxo } from "../nucleo/estado.js";
import { abrirExecucao, atualizarAbaAtual, carregarEstado, renderLateral, selecionar } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";
import { htmlRegras } from "./etapas.js";

const ARGUMENTO_DE_ALVO = /issue|alvo|numero|número/i;
const LIMITE_TEXTO_ETAPA = 160;

function carregar(id) {
  return api(`/api/projetos/${id}/progresso?alvo=${encodeURIComponent(estado.alvoFluxo)}`).then((p) => (estado.progresso = p));
}

function rotuloExecutor(executor) {
  const detalhes = [executor.cli, executor.modelo].filter(Boolean).join(" ");
  return `${executor.nome}${detalhes && detalhes !== executor.nome ? ` · ${detalhes}` : ""}${executor.interativo ? " · terminal" : ""}`;
}

function opcoesExecutor(atual) {
  const disponiveis = estado.fluxo.executores;
  const lista = disponiveis.some((d) => d.nome === atual) ? disponiveis : [{ nome: atual }, ...disponiveis];
  return lista.map((d) => `<option value="${esc(d.nome)}" ${d.nome === atual ? "selected" : ""}>${esc(rotuloExecutor(d))}</option>`).join("");
}

function htmlEtapa(fase, etapa) {
  if (etapa.tipo !== "ia") {
    return `<div class="etapa-outra"><span class="tipo">${esc(etapa.tipo)}</span><span>${esc(etapa.texto.slice(0, LIMITE_TEXTO_ETAPA))}</span></div>`;
  }
  const dados = `data-fase="${esc(fase.nome)}" data-indice="${etapa.indice}"`;
  const cadeia = etapa.executores
    .map((executor, posicao) => `
      <span class="executor">
        <select data-acao="trocar-executor" ${dados} data-posicao="${posicao}">${opcoesExecutor(executor)}</select>
        ${posicao > 0 ? `<button type="button" title="Subir prioridade" data-acao="subir-executor" ${dados} data-posicao="${posicao}">↑</button>` : ""}
        ${etapa.executores.length > 1 ? `<button type="button" title="Remover" data-acao="remover-executor" ${dados} data-posicao="${posicao}">✕</button>` : ""}
      </span>`)
    .join(`<span class="seta">→</span>`);
  return `<div class="etapa-ia"><span class="rotulo">IA</span>${cadeia}<button class="mini" title="Adicionar fallback" data-acao="adicionar-executor" ${dados}>+</button></div>`;
}

function semWorkflow() {
  const outros = estado.projetos.filter((p) => p.id !== estado.atual && p.rotas);
  const copiar = outros.length
    ? `<div class="botoes centro"><select id="origem-workflow" class="compacto">${outros.map((p) => `<option value="${p.id}">${esc(p.nome)}</option>`).join("")}</select><button class="primario" data-acao="importar-workflow">Copiar workflow</button></div>`
    : "";
  return `
    <div class="vazio">
      <h3>Este projeto ainda não tem um workflow (rotas.json)</h3>
      <p>Informe o caminho do rotas.json em Editar ou copie o workflow de outro projeto. Arquivos que já existem não são sobrescritos.</p><br>
      ${copiar}
    </div>`;
}

function ultimaExecucao(ultima) {
  if (!ultima) return "ainda não rodou";
  return `último: ${esc(ultima.executor)} · ${esc(ultima.status)} · ${esc((ultima.quando || "").replace("T", " "))}`;
}

function botoesRodar(fase) {
  const progresso = estado.progresso[fase.nome];
  const argumentos = fase.argumentos
    .map((a, i) => `<input placeholder="${esc(a)}" data-argumento="${esc(fase.nome)}" value="${i === 0 && ARGUMENTO_DE_ALVO.test(a) ? esc(estado.alvoFluxo) : ""}">`)
    .join("");
  const bloqueado = progresso?.status === "bloqueada" ? "bloqueado" : "";
  const dica = progresso?.pendentes.length ? `title="Depende de ${esc(progresso.pendentes.join(", "))}"` : "";
  return `
    <div class="rodar">
      ${argumentos}
      <button class="mini" data-acao="rodar-acao" data-fase="${esc(fase.nome)}" data-simular="1">Simular</button>
      <button class="mini primario ${bloqueado}" data-acao="rodar-acao" data-fase="${esc(fase.nome)}" ${dica}>${fase.terminal ? "Abrir no terminal" : "Rodar"}</button>
    </div>`;
}

function cartaoFase(fase) {
  return `
    <article class="fase-cartao">
      <div><h3>${esc(fase.nome)}</h3><p>${esc(fase.descricao)}</p><div class="ultima">${ultimaExecucao(fase.ultima)}</div>${htmlRegras(fase)}</div>
      <div class="etapas">
        ${fase.etapas.map((e) => htmlEtapa(fase, e)).join("")}
        ${fase.encadeia.length ? `<div class="etapa-outra"><span class="tipo">encadeia</span><span>${fase.encadeia.map(esc).join(" → ")}</span></div>` : ""}
      </div>
      ${botoesRodar(fase)}
    </article>`;
}

export function renderFluxo() {
  const f = estado.fluxo;
  if (!f || !f.existe) {
    $("#conteudo").innerHTML = semWorkflow();
    return;
  }
  const temRegras = f.fases.some((fase) => fase.depende.length || fase.criterios.length || fase.aprovacao);
  $("#conteudo").innerHTML = `
    <div class="barra"><span>A ordem da cadeia é a ordem de tentativa; o próximo só roda quando o anterior fica sem cota. As mudanças vão direto para o rotas.json e valem também para o <code>ia</code> no terminal.</span><button class="mini" data-acao="atualizar">Recarregar</button></div>
    <div class="alvo-fluxo">
      <label>Acompanhar etapas de<input id="alvo-fluxo" placeholder="nº da issue ou outro alvo" value="${esc(estado.alvoFluxo)}"></label>
      <button class="mini" data-acao="acompanhar-alvo">Ver</button>
      <span class="dica">${temRegras ? "Dependências, critérios e aprovações são guardados por alvo. Etapas sem argumento valem para o projeto todo." : "Use “Regras” numa etapa para definir dependências, critérios de conclusão e aprovação."}</span>
    </div>
    ${f.fases.map(cartaoFase).join("")}`;
}

async function salvarCadeia(fase, indice, executores) {
  estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo`, { metodo: "PUT", corpo: { acao: fase, indice: Number(indice), executores } });
  renderFluxo();
  aviso(`${fase}: ${executores.join(" → ")}`);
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

export const ABA_FLUXO = { id: "fluxo", rotulo: "Fluxo", carregar, render: renderFluxo };

export const ACOES_FLUXO = {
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
