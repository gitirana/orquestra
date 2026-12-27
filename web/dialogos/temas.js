import { $$ } from "../nucleo/dom.js";
import { renderLateral } from "../nucleo/navegacao.js";
import { TEMAS, escolherTema, temaAtual } from "../nucleo/tema.js";
import { abrirDialogo } from "../componentes/dialogo.js";

const cartaoTema = ({ id, nome, resumo }) => `
  <button type="button" class="tema" data-tema="${id}" data-acao="escolher-tema" aria-pressed="${id === temaAtual()}">
    <span class="tema-amostra" aria-hidden="true"><span></span><span class="tema-tela"><span class="tema-pauta"><i></i><i></i><i></i></span><span class="tema-linhas"><i></i><i></i></span></span></span>
    <span class="tema-nome">${nome}<small>${resumo}</small></span>
  </button>`;

export const ACOES_TEMAS = {
  temas: () => abrirDialogo(`<h3>Tema</h3><div class="temas">${TEMAS.map(cartaoTema).join("")}</div><div class="rodape-dialogo"><div class="direita"><button type="button" data-acao="fechar">Fechar</button></div></div>`, () => {}),
  "escolher-tema": (d) => {
    escolherTema(d.tema);
    $$(".tema").forEach((botao) => botao.setAttribute("aria-pressed", String(botao.dataset.tema === d.tema)));
    renderLateral();
  },
};
