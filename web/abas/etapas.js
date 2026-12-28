import { api } from "../nucleo/api.js";
import { tentar } from "../nucleo/aviso.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado, faseDoFluxo } from "../nucleo/estado.js";
import { seguintesDe } from "../nucleo/ligacoes.js";
import { carregarAba, renderAbaAtual, renderLateral } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

const STATUS_ETAPA = { pendente: "Pendente", bloqueada: "Bloqueada", concluida: "Concluída", aprovada: "Aprovada" };

export function htmlRegras(fase) {
  const p = estado.progresso[fase.nome] || { status: "pendente", pendentes: [], criterios: [] };
  const dados = `data-fase="${esc(fase.nome)}"`;
  const semAlvo = fase.argumentos.length > 0 && !estado.alvoFluxo;
  const aberta = p.status === "pendente" || p.status === "bloqueada";
  const aguardando = Boolean(fase.aprovacao && p.status === "concluida");
  const totalCriterios = p.criterios.length;
  const okCriterios = p.criterios.filter((c) => c.ok).length;
  const chips = [
    ...fase.depende.map((d) => `<span class="chip-regra">Depois de <code>${esc(d)}</code></span>`),
    estado.alvoFluxo && fase.argumentos.length ? `<span class="chip-regra">Alvo #${esc(estado.alvoFluxo)}</span>` : "",
    fase.aprovacao ? `<span class="chip-regra">Requer aprovação</span>` : "",
  ].filter(Boolean);
  const motivoBloqueio = p.pendentes.length ? `Conclua antes: ${p.pendentes.join(", ")}` : "Marque todos os critérios";
  let acoesDecisao = "";
  if (p.pode_aprovar && !semAlvo) {
    acoesDecisao = `
      <div class="decisao-acoes">
        <span class="decisao-rotulo">Decisão pendente</span>
        <div class="botoes">
          <button class="primario" data-acao="etapa" data-operacao="aprovar" ${dados}>Aprovar etapa</button>
          <button data-acao="etapa" data-operacao="reabrir" ${dados}>Reabrir para ajuste</button>
        </div>
      </div>`;
  } else if (aberta && !semAlvo) {
    acoesDecisao = `
      <div class="decisao-acoes">
        <div class="botoes">
          <button class="${p.pode_concluir ? "primario" : ""}" data-acao="etapa" data-operacao="concluir" ${dados} ${p.pode_concluir ? "" : "disabled"} title="${esc(motivoBloqueio)}">Concluir etapa</button>
          ${!p.pode_concluir ? `<span class="dica">${esc(motivoBloqueio)}</span>` : ""}
        </div>
      </div>`;
  } else if (!aberta) {
    acoesDecisao = `
      <div class="decisao-acoes">
        <span class="decisao-rotulo">${p.status === "aprovada" ? "Etapa aprovada" : "Etapa concluída"}</span>
        <button class="discreto mini" data-acao="etapa" data-operacao="reabrir" ${dados}>Reabrir</button>
      </div>`;
  }
  const seloEstado = aguardando
    ? `<span class="contador-criterios espera">Aguardando aprovação</span>`
    : (p.status === "aprovada" ? `<span class="contador-criterios feito">Aprovada</span>` : "");
  return `
    <section class="secao-regras" aria-label="Critérios e decisão">
      <div class="secao-topo">
        <div class="secao-titulo-grupo">
          <h3>Critérios e decisão</h3>
          ${totalCriterios ? `<span class="contador-criterios">${okCriterios}/${totalCriterios} critérios</span>` : ""}
          ${seloEstado}
        </div>
        <button type="button" class="discreto mini" data-acao="regras-etapa" ${dados}>Editar regras</button>
      </div>
      ${chips.length ? `<div class="regras-chips">${chips.join("")}</div>` : ""}
      ${totalCriterios ? `<ul class="criterios-lista">${p.criterios.map((c) => `<li class="criterio-item ${c.ok ? "feito" : ""}"><label class="check"><input type="checkbox" ${dados} data-criterio="${esc(c.texto)}" ${c.ok ? "checked" : ""} ${aberta && !semAlvo ? "" : "disabled"}><span>${esc(c.texto)}</span></label></li>`).join("")}</ul>` : (!chips.length && p.status === "pendente" ? `<p class="dica">Sem critérios ou dependências configuradas.</p>` : "")}
      ${semAlvo ? `<p class="dica">Informe a issue no topo da lista para marcar os critérios.</p>` : ""}
      ${acoesDecisao}
    </section>`;
}

async function alterarEtapa(fase, operacao, extra = {}) {
  estado.progresso = await api(`/api/projetos/${estado.atual}/progresso`, { metodo: "POST", corpo: { alvo: estado.alvoFluxo, acao: fase, operacao, ...extra } });
  estado.orientacao = await api(`/api/projetos/${estado.atual}/orientacao?alvo=${encodeURIComponent(estado.alvoFluxo)}`).catch(() => estado.orientacao);
  renderLateral();
  renderAbaAtual();
}

function dialogoRegras(nome) {
  const fase = faseDoFluxo(nome);
  const outras = estado.fluxo.fases.filter((f) => f.nome !== nome);
  const seguintes = seguintesDe(nome);
  abrirDialogo(
    `<h3>Regras da etapa ${esc(nome)}</h3>
    <div class="campo"><span class="rotulo-campo">Só pode rodar depois de</span>
      <div class="opcoes-dependencia">${outras.map((f) => `<label class="check"><input type="checkbox" name="depende" value="${esc(f.nome)}" ${fase.depende.includes(f.nome) ? "checked" : ""}> ${esc(f.nome)}</label>`).join("") || `<span class="dica">Não há outras etapas</span>`}</div>
    </div>
    <div class="campo"><span class="rotulo-campo">Quando terminar, sugerir</span>
      <div class="opcoes-dependencia">${outras.map((f) => `<label class="check"><input type="checkbox" name="seguinte" value="${esc(f.nome)}" ${seguintes.includes(f.nome) ? "checked" : ""}> ${esc(f.nome)}</label>`).join("")}</div>
    </div>
    <label>Critérios de conclusão <span class="dica">um por linha</span><textarea name="criterios" rows="4" placeholder="Testes passam&#10;PR aberto com descrição">${esc(fase.criterios.join("\n"))}</textarea></label>
    <label class="check"><input type="checkbox" name="aprovacao" ${fase.aprovacao ? "checked" : ""}> Pede aprovação do autor depois de concluída</label>
    <p class="dica">Fica gravado no rotas.json (chaves <code>depende</code>, <code>seguinte</code>, <code>criterios</code> e <code>aprovacao</code>), que o fluxo.py ignora.</p>
    ${rodapeDialogo("Salvar")}`,
    async (form) => {
      const marcadas = $$("input[name=seguinte]:checked", form).map((i) => i.value);
      const mudou = marcadas.length !== seguintes.length || marcadas.some((n) => !seguintes.includes(n));
      const seguinte = mudou ? [...seguintes.filter((n) => marcadas.includes(n)), ...marcadas.filter((n) => !seguintes.includes(n))] : undefined;
      estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo/regras`, {
        metodo: "PUT",
        corpo: { acao: nome, depende: $$("input[name=depende]:checked", form).map((i) => i.value), criterios: form.elements.criterios.value.split("\n"), aprovacao: form.elements.aprovacao.checked, seguinte },
      });
      return () => carregarAba();
    },
  );
}

export function aoMarcarCriterio(evento) {
  const caixa = evento.target.closest("input[data-criterio]");
  if (!caixa) return;
  tentar(alterarEtapa)(caixa.dataset.fase, "criterio", { criterio: caixa.dataset.criterio, valor: caixa.checked });
}

export const ACOES_ETAPAS = {
  "acompanhar-alvo": () => {
    estado.alvoFluxo = $("#alvo-fluxo").value.trim().replace(/^#/, "");
    return carregarAba();
  },
  etapa: (d) => alterarEtapa(d.fase, d.operacao),
  "regras-etapa": (d) => dialogoRegras(d.fase),
};
