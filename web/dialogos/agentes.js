import { api } from "../nucleo/api.js";
import { aviso } from "../nucleo/aviso.js";
import { $, esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

const comoTexto = (agentes) => JSON.stringify(agentes, null, 2);

function lerConfiguracao(texto) {
  try {
    return JSON.parse(texto);
  } catch {
    throw new Error("JSON inválido");
  }
}

function dialogoAgentes() {
  abrirDialogo(
    `<h3>Agentes e modelos</h3>
    <p class="dica">Usados nas delegações feitas pelo app. <code>{modelo}</code> no comando vira <code>args_modelo</code> (some quando o modelo é "padrão"). <code>fallback</code> lista <code>agente</code> ou <code>agente:modelo</code>; opus nunca entra como reserva. <code>formato: claude-stream</code> lê tokens e custo. As rotas do fluxo de cada projeto ficam na aba Fluxo.</p>
    <textarea name="config" class="codigo" rows="22" spellcheck="false">${esc(comoTexto(estado.agentes))}</textarea>
    ${rodapeDialogo("Salvar", { esquerda: `<button type="button" data-acao="restaurar-agentes">Restaurar padrão</button>` })}`,
    async (form) => {
      estado.agentes = await api("/api/agentes", { metodo: "PUT", corpo: lerConfiguracao(form.elements.config.value) });
      aviso("Agentes salvos");
    },
  );
}

async function restaurarAgentes() {
  estado.agentes = await api("/api/agentes", { metodo: "DELETE" });
  $("#formulario").elements.config.value = comoTexto(estado.agentes);
  aviso("Padrão restaurado");
}

export const ACOES_AGENTES = {
  agentes: dialogoAgentes,
  "restaurar-agentes": restaurarAgentes,
};
