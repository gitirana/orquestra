import { esc } from "../nucleo/dom.js";
import { faseDoFluxo, rodando } from "../nucleo/estado.js";

function execucaoNoAlvo(numeroAlvo) {
  return rodando().find((e) => e.alvo && Number(e.alvo.numero) === Number(numeroAlvo));
}

export function responsavel(acao, numeroAlvo) {
  const ativa = execucaoNoAlvo(numeroAlvo);
  if (ativa) return `<span class="em-execucao">● ${esc(ativa.agente)}</span><span>${esc(ativa.titulo)}</span>`;
  const fase = faseDoFluxo(acao);
  if (!fase) return "";
  const etapa = fase.etapas.find((e) => e.tipo === "ia");
  const quem = etapa ? etapa.executores.join(" → ") : fase.etapas.map((e) => e.tipo).join(" → ");
  return `<span class="fase">${esc(acao)}</span><span>${esc(quem)}</span>`;
}
