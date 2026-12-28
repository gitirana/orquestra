import { api } from "../nucleo/api.js";
import { aviso } from "../nucleo/aviso.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { vozDe } from "../nucleo/vozes.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

const comoTexto = (agentes) => JSON.stringify(agentes, null, 2);
let rascunho = {};
let jsonEditado = false;

function lerConfiguracao(texto) {
  try {
    return JSON.parse(texto);
  } catch {
    throw new Error("JSON inválido");
  }
}

export function opcoesReserva(agentes, chaveAtual) {
  const lista = [];
  const vistos = new Set();
  for (const [chave, cfg] of Object.entries(agentes || {})) {
    if (chave === chaveAtual || !cfg || typeof cfg !== "object") continue;
    const nome = cfg.rotulo || vozDe(chave).nome;
    const modelos = Array.isArray(cfg.modelos) && cfg.modelos.length ? cfg.modelos : ["padrão"];
    for (const modelo of modelos) {
      if (String(modelo).toLowerCase() === "opus") continue;
      const valor = modelo === "padrão" ? chave : `${chave}:${modelo}`;
      if (vistos.has(valor)) continue;
      vistos.add(valor);
      const rotulo = modelo === "padrão" ? nome : `${vozDe(chave).nome} · ${modelo}`;
      lista.push({ valor, rotulo });
    }
  }
  const extras = agentes?.[chaveAtual]?.fallback || [];
  for (const item of extras) {
    if (!vistos.has(item)) {
      vistos.add(item);
      lista.push({ valor: item, rotulo: item });
    }
  }
  return lista;
}

export function htmlEditorAgentes(agentes) {
  const cards = Object.entries(agentes || {}).map(([chave, cfg]) => {
    const rotulo = cfg.rotulo || vozDe(chave).nome;
    const voz = vozDe(chave);
    const modelos = Array.isArray(cfg.modelos) && cfg.modelos.length ? cfg.modelos : ["padrão"];
    const reservas = opcoesReserva(agentes, chave);
    const atuais = new Set(Array.isArray(cfg.fallback) ? cfg.fallback : []);
    const chipsModelos = modelos.map((m) => `
      <span class="chip-modelo-edit">
        <span>${esc(m)}</span>
        ${modelos.length > 1 ? `<button type="button" class="chip-remover" data-acao="remover-modelo-agente" data-agente="${esc(chave)}" data-modelo="${esc(m)}" aria-label="Remover modelo ${esc(m)}">×</button>` : ""}
      </span>`).join("");
    const opcoesHtml = reservas.length
      ? reservas.map((r) => `
          <label class="reserva-opcao">
            <input type="checkbox" name="fallback-${esc(chave)}" value="${esc(r.valor)}" ${atuais.has(r.valor) ? "checked" : ""}>
            <span>${esc(r.rotulo)}</span>
          </label>`).join("")
      : `<span class="dica">Nenhum outro agente disponível como reserva.</span>`;
    return `
      <section class="agente-card" data-agente="${esc(chave)}">
        <div class="agente-topo">
          <div class="agente-ident">
            <span class="amostra voz-${esc(voz.id)}" aria-hidden="true"></span>
            <strong>${esc(rotulo)}</strong>
            <code>${esc(chave)}</code>
          </div>
          <div class="agente-selos">
            <span class="selo">Leitura + Edição</span>
            ${cfg.formato === "claude-stream" ? `<span class="selo">Custo automático</span>` : ""}
          </div>
        </div>
        <div class="agente-secao">
          <span class="rotulo-campo">Modelos disponíveis</span>
          <div class="agente-chips">${chipsModelos}</div>
          <div class="agente-adicionar">
            <input type="text" data-novo-modelo="${esc(chave)}" placeholder="Novo modelo (ex: sonnet)" autocomplete="off">
            <button type="button" class="mini" data-acao="adicionar-modelo-agente" data-agente="${esc(chave)}">Adicionar</button>
          </div>
        </div>
        <div class="agente-secao">
          <span class="rotulo-campo">Reserva automática (quando acabar a cota)</span>
          <div class="agente-reservas">${opcoesHtml}</div>
        </div>
      </section>`;
  }).join("");
  return `<div class="agentes-grade" id="agentes-grade">${cards}</div>`;
}

export function coletarAgentesDoFormulario(form, base, usarJson = false) {
  if (usarJson) return lerConfiguracao(form.elements.config.value);
  const saida = structuredClone(base || {});
  const caixas = $$('input[type="checkbox"]', form);
  for (const [chave, cfg] of Object.entries(saida)) {
    const doAgente = caixas.filter((c) => c.name === `fallback-${chave}`);
    if (doAgente.length) cfg.fallback = doAgente.filter((c) => c.checked).map((c) => c.value);
  }
  return saida;
}

function sincronizarVisualComJson(form) {
  if (!form) return;
  const grade = $("#agentes-grade", form);
  if (grade) grade.outerHTML = htmlEditorAgentes(rascunho);
  if (form.elements.config) form.elements.config.value = comoTexto(rascunho);
  jsonEditado = false;
}

function dialogoAgentes() {
  rascunho = structuredClone(estado.agentes || {});
  jsonEditado = false;
  abrirDialogo(
    `<h3>Agentes e modelos</h3>
    <p class="dica">Escolha os modelos e as reservas automáticas por cota para as delegações. As rotas de cada etapa ficam na aba Fluxo.</p>
    ${htmlEditorAgentes(rascunho)}
    <details class="agentes-avancado">
      <summary>Configuração avançada (JSON)</summary>
      <textarea name="config" class="codigo" rows="12" spellcheck="false">${esc(comoTexto(rascunho))}</textarea>
    </details>
    ${rodapeDialogo("Salvar", { esquerda: `<button type="button" data-acao="restaurar-agentes">Restaurar padrão</button>` })}`,
    async (form) => {
      const dados = coletarAgentesDoFormulario(form, rascunho, jsonEditado);
      estado.agentes = await api("/api/agentes", { metodo: "PUT", corpo: dados });
      aviso("Agentes salvos");
    },
  );
  const form = $("#formulario");
  form?.addEventListener("change", (ev) => {
    const alvo = ev.target;
    if (!alvo?.name?.startsWith("fallback-")) return;
    const chave = alvo.name.slice("fallback-".length);
    if (!rascunho[chave]) return;
    rascunho[chave].fallback = $$('input[type="checkbox"]', form).filter((c) => c.name === `fallback-${chave}` && c.checked).map((c) => c.value);
    if (form.elements.config) form.elements.config.value = comoTexto(rascunho);
    jsonEditado = false;
  });
  form?.elements?.config?.addEventListener("input", () => {
    jsonEditado = true;
  });
}

function adicionarModeloAgente(d) {
  const form = $("#formulario");
  const campo = $(`[data-novo-modelo="${CSS.escape(d.agente)}"]`, form);
  const valor = campo?.value.trim();
  if (!valor || !rascunho[d.agente]) return;
  const atuais = Array.isArray(rascunho[d.agente].modelos) ? rascunho[d.agente].modelos : [];
  if (!atuais.includes(valor)) rascunho[d.agente].modelos = [...atuais, valor];
  sincronizarVisualComJson(form);
}

function removerModeloAgente(d) {
  const form = $("#formulario");
  const cfg = rascunho[d.agente];
  if (!cfg || !Array.isArray(cfg.modelos) || cfg.modelos.length <= 1) return;
  cfg.modelos = cfg.modelos.filter((m) => m !== d.modelo);
  sincronizarVisualComJson(form);
}

async function restaurarAgentes() {
  estado.agentes = await api("/api/agentes", { metodo: "DELETE" });
  rascunho = structuredClone(estado.agentes || {});
  sincronizarVisualComJson($("#formulario"));
  aviso("Padrão restaurado");
}

export const ACOES_AGENTES = {
  agentes: dialogoAgentes,
  "adicionar-modelo-agente": adicionarModeloAgente,
  "remover-modelo-agente": removerModeloAgente,
  "restaurar-agentes": restaurarAgentes,
};
