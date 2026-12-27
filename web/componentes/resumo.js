import { api } from "../nucleo/api.js";
import { aviso } from "../nucleo/aviso.js";
import { esc } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { renderAbaAtual } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "./dialogo.js";

const ORIGEM = { agente: "escrito pelo agente", automatico: "deduzido do log", editado: "editado por você" };

export async function carregarResumos(id) {
  const sessao = estado.sessao;
  const dados = await api(`/api/projetos/${id}/resumos`);
  if (id === estado.atual && sessao === estado.sessao) estado.resumos = dados;
}

export const resumoDaExecucao = (id) => estado.resumos?.resumos.find((r) => r.execucao === id);

function itensDoCampo(resumo, campo) {
  if (campo !== "aprendizados") return resumo[campo].map((item) => `<li>${esc(item)}</li>`).join("");
  return resumo[campo]
    .map((item, indice) => `<li>${esc(item)} <button class="mini" data-acao="aprendizado-ao-cerebro" data-execucao="${esc(resumo.execucao)}" data-indice="${indice}" >Guardar no cérebro</button></li>`)
    .join("");
}

export function cartaoResumo(resumo) {
  const campos = Object.entries(estado.resumos.campos).filter(([campo]) => resumo[campo].length);
  return `
    <div class="resumo-execucao">
      <div class="cartao-topo">
        <h3>Resumo <span>${esc(ORIGEM[resumo.origem] || resumo.origem)}</span></h3>
        <div class="botoes"><button class="mini" data-acao="editar-resumo" data-execucao="${esc(resumo.execucao)}">Editar</button></div>
      </div>
      ${campos.map(([campo, rotulo]) => `<div class="campo-resumo"><span>${esc(rotulo)}</span><ul>${itensDoCampo(resumo, campo)}</ul></div>`).join("") || `<div class="dica">Sem conteúdo. Use Editar para registrar o que foi feito.</div>`}
    </div>`;
}

function dialogoResumo(resumo) {
  const campos = Object.entries(estado.resumos.campos);
  abrirDialogo(
    `<h3>Resumo de ${esc(resumo.titulo)}</h3>
    <p class="dica">Um item por linha. O resumo entra nas próximas delegações quando você marca “Incluir resumos anteriores”.</p>
    ${campos.map(([campo, rotulo]) => `<label>${esc(rotulo)}<textarea name="${campo}" rows="3">${esc(resumo[campo].join("\n"))}</textarea></label>`).join("")}
    ${rodapeDialogo("Salvar")}`,
    async (form) => {
      const corpo = Object.fromEntries(campos.map(([campo]) => [campo, form.elements[campo].value]));
      await api(`/api/projetos/${estado.atual}/resumos/${resumo.execucao}`, { metodo: "PUT", corpo });
      return async () => {
        await carregarResumos(estado.atual);
        renderAbaAtual();
      };
    },
  );
}

async function aprendizadoAoCerebro(execucao, indice) {
  const resumo = resumoDaExecucao(execucao);
  const fontes = [`exec:${execucao}`, resumo.alvo.numero ? `#${resumo.alvo.numero}` : ""].filter(Boolean);
  await api(`/api/projetos/${estado.atual}/cerebro`, {
    metodo: "POST",
    corpo: { tipo: "aprendizado", titulo: resumo.aprendizados[Number(indice)], fontes },
  });
  aviso("Aprendizado registrado no segundo cérebro");
}

export const ACOES_RESUMO = {
  "editar-resumo": (d) => dialogoResumo(resumoDaExecucao(d.execucao)),
  "aprendizado-ao-cerebro": (d) => aprendizadoAoCerebro(d.execucao, d.indice),
};
