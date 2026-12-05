import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { normalizar, tempoRelativo } from "../nucleo/formato.js";
import { abrirExecucao, carregarAba } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";
import { linkExterno } from "../componentes/links.js";

function carregar(id) {
  return api(`/api/projetos/${id}/cerebro`).then((c) => (estado.cerebro = c));
}

function htmlFonte(fonte) {
  if (fonte.tipo === "execucao") return `<button class="chip" data-acao="ir-execucao" data-id="${esc(fonte.id)}">${esc(fonte.texto)}</button>`;
  if (fonte.url) return linkExterno(fonte.url, fonte.texto, "chip");
  return `<span class="chip ${fonte.tipo === "arquivo" ? "arquivo" : "ferramenta"}">${esc(fonte.texto)}</span>`;
}

function registrosCerebro() {
  const f = estado.filtroCerebro;
  const termos = normalizar(f.busca).split(/\s+/).filter(Boolean);
  return (estado.cerebro?.registros || []).filter((r) => {
    if (f.tipo && r.tipo !== f.tipo) return false;
    if (f.situacao && r.situacao !== f.situacao) return false;
    const alvo = normalizar([r.titulo, r.texto, ...r.fontes].join(" "));
    return termos.every((t) => alvo.includes(t));
  });
}

function cartaoRegistro(r) {
  const tipos = estado.cerebro.tipos;
  return `
    <div class="cartao registro ${r.situacao === "resolvido" ? "resolvido" : ""}">
      <div class="cartao-topo">
        <div class="cartao-titulo">${esc(r.titulo)}</div>
        <div class="botoes">
          <button class="mini" data-acao="editar-registro" data-id="${r.id}">Editar</button>
          <button class="mini" data-acao="alternar-registro" data-id="${r.id}">${r.situacao === "aberto" ? "Resolver" : "Reabrir"}</button>
          <button class="mini perigo" data-acao="remover-registro" data-id="${r.id}" title="Remover">✕</button>
        </div>
      </div>
      <div class="selos"><span class="selo tipo-${esc(r.tipo)}">${esc(tipos[r.tipo] || r.tipo)}</span>${r.situacao === "resolvido" ? `<span class="selo ok">resolvido</span>` : ""}<span class="selo">${tempoRelativo(r.atualizado)}</span></div>
      ${r.texto ? `<p class="texto-registro">${esc(r.texto)}</p>` : ""}
      ${r.fontes_resolvidas.length ? `<div class="fontes"><span>Fontes</span>${r.fontes_resolvidas.map(htmlFonte).join("")}</div>` : ""}
    </div>`;
}

function listaCerebro() {
  const lista = registrosCerebro();
  if (!lista.length) return `<div class="vazio">${estado.cerebro.registros.length ? "Nenhum registro com esses filtros" : "Registre requisitos, decisões, riscos, dúvidas e aprendizados, sempre com a fonte (#issue, PR #n, link, arquivo ou exec:id)."}</div>`;
  return Object.entries(estado.cerebro.tipos)
    .map(([tipo, rotulo]) => {
      const grupo = lista.filter((r) => r.tipo === tipo).sort((a, b) => b.atualizado - a.atualizado);
      return grupo.length ? `<h2>${esc(rotulo)} <span class="contador">${grupo.length}</span></h2>${grupo.map(cartaoRegistro).join("")}` : "";
    })
    .join("");
}

function renderCerebro() {
  const c = estado.cerebro || { tipos: {}, registros: [] };
  const f = estado.filtroCerebro;
  const abertos = (tipo) => c.registros.filter((r) => r.tipo === tipo && r.situacao === "aberto").length;
  const ativo = document.activeElement?.dataset?.filtroCerebro;
  $("#conteudo").innerHTML = `
    <div class="barra">
      <div class="botoes">
        <button class="mini ${f.tipo ? "" : "primario"}" data-acao="filtrar-cerebro" data-tipo="">Todos</button>
        ${Object.entries(c.tipos).map(([tipo, rotulo]) => `<button class="mini ${f.tipo === tipo ? "primario" : ""}" data-acao="filtrar-cerebro" data-tipo="${tipo}">${esc(rotulo)}${abertos(tipo) ? ` · ${abertos(tipo)}` : ""}</button>`).join("")}
      </div>
      <button class="mini primario" data-acao="novo-registro">+ Novo registro</button>
    </div>
    <div class="filtros em-linha">
      <input type="search" data-filtro-cerebro="busca" placeholder="Buscar em títulos, textos e fontes…" value="${esc(f.busca)}">
      <select data-filtro-cerebro="situacao">${[["aberto", "Abertos"], ["resolvido", "Resolvidos"], ["", "Todos"]].map(([v, r]) => `<option value="${v}" ${v === f.situacao ? "selected" : ""}>${r}</option>`).join("")}</select>
    </div>
    <div id="lista-cerebro">${listaCerebro()}</div>
    <p class="dica">Ao delegar, marque “Incluir o segundo cérebro” para mandar ao agente as decisões, requisitos, riscos, dúvidas e aprendizados em aberto, priorizando os que citam a issue ou o PR.</p>`;
  if (ativo) $(`[data-filtro-cerebro="${ativo}"]`)?.focus();
}

function dialogoRegistro(registro) {
  const tipos = estado.cerebro.tipos;
  const r = registro || { tipo: estado.filtroCerebro.tipo || "decisao", titulo: "", texto: "", fontes: [], situacao: "aberto" };
  abrirDialogo(
    `<h3>${registro ? "Editar registro" : "Novo registro"}</h3>
    <div class="linha"><label>Tipo<select name="tipo">${Object.entries(tipos).map(([v, rotulo]) => `<option value="${v}" ${v === r.tipo ? "selected" : ""}>${esc(rotulo)}</option>`).join("")}</select></label>
    <label>Situação<select name="situacao"><option value="aberto" ${r.situacao === "aberto" ? "selected" : ""}>Aberto</option><option value="resolvido" ${r.situacao === "resolvido" ? "selected" : ""}>Resolvido</option></select></label></div>
    <label>Título<input name="titulo" value="${esc(r.titulo)}" required placeholder="Ex.: Usar só a biblioteca padrão do Python"></label>
    <label>Detalhe<textarea name="texto" rows="4" placeholder="O que foi decidido, por quê, impacto, alternativa descartada…">${esc(r.texto)}</textarea></label>
    <label>Fontes <span class="dica">uma por linha: #12, PR #8, https://…, docs/arquivo.md, exec:abc123</span><textarea name="fontes" rows="3">${esc(r.fontes.join("\n"))}</textarea></label>
    ${rodapeDialogo("Salvar")}`,
    async (form) => {
      await api(`/api/projetos/${estado.atual}/cerebro`, {
        metodo: "POST",
        corpo: { id: registro?.id, tipo: form.elements.tipo.value, situacao: form.elements.situacao.value, titulo: form.elements.titulo.value, texto: form.elements.texto.value, fontes: form.elements.fontes.value },
      });
      return () => carregarAba();
    },
  );
}

async function alterarRegistro(id, mudanca) {
  const registro = estado.cerebro.registros.find((r) => r.id === id);
  await api(`/api/projetos/${estado.atual}/cerebro`, { metodo: "POST", corpo: { ...registro, ...mudanca } });
  await carregarAba();
}

export function aoFiltrarCerebro(evento) {
  const campo = evento.target.closest("[data-filtro-cerebro]");
  if (!campo) return;
  estado.filtroCerebro[campo.dataset.filtroCerebro] = campo.value;
  $("#lista-cerebro").innerHTML = listaCerebro();
}

export const ABA_CEREBRO = { id: "cerebro", rotulo: "Cérebro", carregar, render: renderCerebro };

export const ACOES_CEREBRO = {
  "novo-registro": () => dialogoRegistro(null),
  "editar-registro": (d) => dialogoRegistro(estado.cerebro.registros.find((r) => r.id === d.id)),
  "alternar-registro": (d) => {
    const registro = estado.cerebro.registros.find((r) => r.id === d.id);
    return alterarRegistro(d.id, { situacao: registro.situacao === "aberto" ? "resolvido" : "aberto" });
  },
  "remover-registro": async (d) => {
    await api(`/api/projetos/${estado.atual}/cerebro/${d.id}`, { metodo: "DELETE" });
    await carregarAba();
  },
  "filtrar-cerebro": (d) => {
    estado.filtroCerebro.tipo = d.tipo;
    renderCerebro();
  },
  "ir-execucao": (d) => abrirExecucao(d.id),
};
