import { api } from "../nucleo/api.js";
import { tentar } from "../nucleo/aviso.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado, faseDoFluxo } from "../nucleo/estado.js";
import { seguintesDe } from "../nucleo/ligacoes.js";
import { carregarAba, renderAbaAtual } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

const STATUS_ETAPA = { pendente: "Pendente", bloqueada: "Bloqueada", concluida: "Concluída", aprovada: "Aprovada" };

export function htmlRegras(fase) {
  const p = estado.progresso[fase.nome] || { status: "pendente", pendentes: [], criterios: [] };
  const dados = `data-fase="${esc(fase.nome)}"`;
  const semAlvo = fase.argumentos.length > 0 && !estado.alvoFluxo;
  const aberta = p.status === "pendente" || p.status === "bloqueada";
  const editar = `<button data-acao="regras-etapa" ${dados}>Editar regras</button>`;
  if (!fase.depende.length && !fase.criterios.length && !fase.aprovacao && p.status === "pendente") {
    return `<h3>Regras</h3><p class="dica">Sem dependências, critérios nem aprovação.</p><div class="botoes">${editar}</div>`;
  }
  const aguardando = fase.aprovacao && p.status === "concluida";
  return `
    <h3>Regras</h3>
    <p class="explicacao">${STATUS_ETAPA[p.status] || esc(p.status)}${aguardando ? ", aguardando sua aprovação" : ""}${estado.alvoFluxo && fase.argumentos.length ? ` para #${esc(estado.alvoFluxo)}` : ""}.${fase.depende.length ? ` Roda depois de ${fase.depende.map((d) => `<code>${esc(d)}</code>`).join(", ")}.` : ""}${fase.aprovacao && !aguardando ? " Pede sua aprovação no fim." : ""}</p>
    ${p.criterios.length ? `<ul class="criterios">${p.criterios.map((c) => `<li><label class="check"><input type="checkbox" ${dados} data-criterio="${esc(c.texto)}" ${c.ok ? "checked" : ""} ${aberta && !semAlvo ? "" : "disabled"}> ${esc(c.texto)}</label></li>`).join("")}</ul>` : ""}
    ${semAlvo ? `<p class="dica">Informe a issue no topo da lista para marcar os critérios.</p>` : ""}
    <div class="botoes">
      ${p.pode_aprovar && !semAlvo ? `<button class="primario" data-acao="etapa" data-operacao="aprovar" ${dados}>Aprovar</button>` : ""}
      ${aberta && !semAlvo ? `<button data-acao="etapa" data-operacao="concluir" ${dados} ${p.pode_concluir ? "" : "disabled"} title="${p.pendentes.length ? `Conclua antes: ${esc(p.pendentes.join(", "))}` : "Marque todos os critérios"}">Concluir</button>` : ""}
      ${!aberta ? `<button data-acao="etapa" data-operacao="reabrir" ${dados}>Reabrir</button>` : ""}
      ${editar}
    </div>`;
}

async function alterarEtapa(fase, operacao, extra = {}) {
  estado.progresso = await api(`/api/projetos/${estado.atual}/progresso`, { metodo: "POST", corpo: { alvo: estado.alvoFluxo, acao: fase, operacao, ...extra } });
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
