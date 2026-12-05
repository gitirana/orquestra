import { api } from "../nucleo/api.js";
import { tentar } from "../nucleo/aviso.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado, faseDoFluxo } from "../nucleo/estado.js";
import { carregarAba, renderAbaAtual } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

const STATUS_ETAPA = { pendente: ["pendente", ""], bloqueada: ["bloqueada", "falhou"], concluida: ["concluída", "ok"], aprovada: ["aprovada", "ok"] };

export function htmlRegras(fase) {
  const p = estado.progresso[fase.nome] || { status: "pendente", pendentes: [], criterios: [] };
  const [rotulo, classe] = STATUS_ETAPA[p.status] || [p.status, ""];
  const aguardando = fase.aprovacao && p.status === "concluida";
  const dados = `data-fase="${esc(fase.nome)}"`;
  const semAlvo = fase.argumentos.length > 0 && !estado.alvoFluxo;
  const aberta = p.status === "pendente" || p.status === "bloqueada";
  if (!fase.depende.length && !fase.criterios.length && !fase.aprovacao && p.status === "pendente") {
    return `<div class="regras"><div class="botoes"><button class="mini" data-acao="regras-etapa" ${dados}>Regras</button></div></div>`;
  }
  return `
    <div class="regras">
      <div class="selos">
        <span class="selo ${classe}">${esc(rotulo)}${aguardando ? " · aguardando aprovação" : ""}</span>
        ${fase.aprovacao ? `<span class="selo info">pede aprovação</span>` : ""}
        ${fase.depende.map((d) => `<span class="selo ${p.pendentes.includes(d) ? "alerta" : ""}">depois de ${esc(d)}</span>`).join("")}
      </div>
      ${p.criterios.length ? `<ul class="criterios">${p.criterios.map((c) => `<li><label class="check"><input type="checkbox" ${dados} data-criterio="${esc(c.texto)}" ${c.ok ? "checked" : ""} ${aberta && !semAlvo ? "" : "disabled"}> ${esc(c.texto)}</label></li>`).join("")}</ul>` : ""}
      ${semAlvo ? `<div class="dica">Informe o alvo acima para concluir esta etapa.</div>` : ""}
      <div class="botoes">
        ${aberta ? `<button class="mini" data-acao="etapa" data-operacao="concluir" ${dados} ${p.pode_concluir && !semAlvo ? "" : "disabled"} title="${p.pendentes.length ? `Conclua antes: ${esc(p.pendentes.join(", "))}` : "Marque todos os critérios"}">Concluir</button>` : ""}
        ${p.pode_aprovar && !semAlvo ? `<button class="mini primario" data-acao="etapa" data-operacao="aprovar" ${dados}>Aprovar</button>` : ""}
        ${p.status === "concluida" || p.status === "aprovada" ? `<button class="mini" data-acao="etapa" data-operacao="reabrir" ${dados}>Reabrir</button>` : ""}
        <button class="mini" data-acao="regras-etapa" ${dados}>Regras</button>
      </div>
    </div>`;
}

async function alterarEtapa(fase, operacao, extra = {}) {
  estado.progresso = await api(`/api/projetos/${estado.atual}/progresso`, { metodo: "POST", corpo: { alvo: estado.alvoFluxo, acao: fase, operacao, ...extra } });
  renderAbaAtual();
}

function dialogoRegras(nome) {
  const fase = faseDoFluxo(nome);
  const outras = estado.fluxo.fases.filter((f) => f.nome !== nome);
  abrirDialogo(
    `<h3>Regras da etapa ${esc(nome)}</h3>
    <div class="campo"><span class="rotulo-campo">Só pode rodar depois de</span>
      <div class="opcoes-dependencia">${outras.map((f) => `<label class="check"><input type="checkbox" name="depende" value="${esc(f.nome)}" ${fase.depende.includes(f.nome) ? "checked" : ""}> ${esc(f.nome)}</label>`).join("") || `<span class="dica">Não há outras etapas</span>`}</div>
    </div>
    <label>Critérios de conclusão <span class="dica">um por linha</span><textarea name="criterios" rows="4" placeholder="Testes passam&#10;PR aberto com descrição">${esc(fase.criterios.join("\n"))}</textarea></label>
    <label class="check"><input type="checkbox" name="aprovacao" ${fase.aprovacao ? "checked" : ""}> Pede aprovação do autor depois de concluída</label>
    <p class="dica">Fica gravado no rotas.json (chaves <code>depende</code>, <code>criterios</code> e <code>aprovacao</code>), que o fluxo.py ignora.</p>
    ${rodapeDialogo("Salvar")}`,
    async (form) => {
      estado.fluxo = await api(`/api/projetos/${estado.atual}/fluxo/regras`, {
        metodo: "PUT",
        corpo: { acao: nome, depende: $$("input[name=depende]:checked", form).map((i) => i.value), criterios: form.elements.criterios.value.split("\n"), aprovacao: form.elements.aprovacao.checked },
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
