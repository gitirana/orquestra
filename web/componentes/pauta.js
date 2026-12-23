import { esc } from "../nucleo/dom.js";
import { grupo, situacao } from "../nucleo/fila.js";
import { duracao, hora } from "../nucleo/formato.js";
import { ORDEM_DAS_VOZES, nomeDaAcao, numeroDaIssue, trechos } from "../nucleo/vozes.js";

const JANELA_MAXIMA = 8 * 3600;
const JANELA_MINIMA = 3600;
const FOLGA_DIREITA = 0.02;
const LARGURA_MINIMA = 2.6;
const LARGURA_COM_TEXTO = 7;
const ALTURA_NOTA = 26;
const RESPIRO = 3;
const MARCAS = [600, 900, 1800, 3600, 7200];
const LIMITE_MARCAS = 9;

function janela(execucoes, agora) {
  const fimDe = (e) => (e.status === "sem confirmação" ? e.inicio : e.fim || agora);
  const ultimo = Math.max(...execucoes.map(fimDe));
  const aoVivo = agora - ultimo < JANELA_MAXIMA / 2;
  const fim = aoVivo ? agora : ultimo;
  const primeiro = Math.min(...execucoes.map((e) => e.inicio).filter((inicio) => inicio > fim - JANELA_MAXIMA), fim - JANELA_MINIMA);
  return { inicio: primeiro, fim: fim + (fim - primeiro) * FOLGA_DIREITA, ultimo: fim, aoVivo };
}

function empilhar(notas) {
  const finais = [];
  for (const nota of notas.sort((a, b) => a.x - b.x)) {
    const livre = finais.findIndex((final) => final <= nota.x);
    nota.nivel = livre < 0 ? finais.length : livre;
    finais[nota.nivel] = nota.x + nota.largura + 0.3;
  }
  return Math.max(finais.length, 1);
}

function montarLinhas(execucoes, periodo, agora) {
  const posicao = (instante) => ((instante - periodo.inicio) / (periodo.fim - periodo.inicio)) * 100;
  const linhas = new Map();
  const passagens = [];
  for (const execucao of execucoes) {
    const partes = trechos(execucao, agora);
    partes.forEach((parte, indice) => {
      const seguinte = partes[indice + 1];
      if (parte.pulou) {
        if (seguinte) passagens.push({ de: parte.voz, para: seguinte.voz, x: posicao(seguinte.inicio), motivo: parte.motivo });
        if (!linhas.has(parte.voz.id)) linhas.set(parte.voz.id, { voz: parte.voz, notas: [] });
        return;
      }
      const largura = Math.max(posicao(parte.fim) - posicao(parte.inicio), LARGURA_MINIMA);
      const x = Math.max(Math.min(posicao(parte.inicio), 100 - largura), 0);
      if (!linhas.has(parte.voz.id)) linhas.set(parte.voz.id, { voz: parte.voz, notas: [] });
      linhas.get(parte.voz.id).notas.push({ execucao, x, largura, final: indice === partes.length - 1 });
    });
  }
  const ordenadas = [...linhas.values()].sort((a, b) => ORDEM_DAS_VOZES.indexOf(a.voz.id) - ORDEM_DAS_VOZES.indexOf(b.voz.id));
  let topo = 0;
  for (const linha of ordenadas) {
    linha.topo = topo;
    linha.altura = empilhar(linha.notas) * (ALTURA_NOTA + RESPIRO) + RESPIRO;
    topo += linha.altura;
  }
  return { linhas: ordenadas, passagens, altura: topo, posicao };
}

function htmlNota(nota, linha, aberta) {
  const { execucao: e } = nota;
  const cabe = nota.largura >= LARGURA_COM_TEXTO;
  const classe = nota.final ? grupo(e) : "fim";
  const estado = situacao(e);
  const numero = numeroDaIssue(e);
  const alvo = numero ? `#${numero}` : nomeDaAcao(e.acao || "") || e.titulo;
  const topo = linha.topo + RESPIRO + nota.nivel * (ALTURA_NOTA + RESPIRO);
  const descricao = `${alvo}, ${e.acao ? nomeDaAcao(e.acao) : e.titulo}, ${linha.voz.nome}, ${estado.rotulo}, ${hora(e.inicio)}${e.status === "sem confirmação" ? "" : `, ${duracao(e.inicio, e.fim)}`}`;
  return `<button class="nota ${classe} ${e.status === "cancelada" ? "parada" : ""} ${e.id === aberta ? "aberta" : ""}" style="left:${nota.x.toFixed(1)}%;width:${nota.largura.toFixed(1)}%;top:${topo}px" data-acao="abrir-execucao" data-id="${esc(e.id)}" data-foco="nota-${esc(e.id)}-${linha.voz.id}" aria-label="${esc(descricao)}" title="${esc(descricao)}">${cabe ? `<span>${esc(alvo)}</span>` : ""}</button>${!cabe && classe === "atencao" ? `<span class="rotulo-nota" style="left:${(nota.x + nota.largura).toFixed(1)}%;top:${topo}px">${esc(alvo)}</span>` : ""}`;
}

function htmlPassagem(passagem, linhas) {
  const meio = (voz) => {
    const linha = linhas.find((l) => l.voz.id === voz.id);
    return linha.topo + RESPIRO + ALTURA_NOTA / 2;
  };
  const de = meio(passagem.de);
  const para = meio(passagem.para);
  const texto = `${passagem.de.nome} sem cota, ${passagem.para.nome} assumiu`;
  return `<span class="passagem ${de < para ? "desce" : "sobe"}" style="left:${passagem.x.toFixed(1)}%;top:${Math.min(de, para)}px;height:${Math.abs(de - para)}px" title="${esc(passagem.motivo || texto)}"></span>`;
}

function htmlMarcas(periodo, posicao) {
  const passo = MARCAS.find((m) => (periodo.fim - periodo.inicio) / m <= LIMITE_MARCAS) || MARCAS.at(-1);
  const fuso = new Date(periodo.inicio * 1000).getTimezoneOffset() * 60;
  const marcas = [];
  for (let t = Math.ceil((periodo.inicio - fuso) / passo) * passo + fuso; t < periodo.fim; t += passo) {
    const x = posicao(t);
    if (x < 95 && x > 1) marcas.push(`<span class="marca-hora" style="left:${x.toFixed(1)}%">${hora(t)}</span>`);
  }
  return marcas.join("");
}

export function htmlPauta(execucoes, aberta, agora = Date.now() / 1000) {
  const reais = execucoes.filter((e) => !e.simulada);
  if (!reais.length) return "";
  const periodo = janela(reais, agora);
  const visiveis = reais.filter((e) => (e.fim || (e.status === "sem confirmação" ? e.inicio : agora)) > periodo.inicio);
  const { linhas, passagens, altura, posicao } = montarLinhas(visiveis, periodo, agora);
  return `
    <div class="pauta" style="--altura:${altura}px">
      <div class="pauta-vozes">${linhas.map((l) => `<span style="height:${l.altura}px">${esc(l.voz.nome)}</span>`).join("")}</div>
      <div class="pauta-rolagem"><div class="pauta-area">
        ${linhas.map((l) => `<span class="pauta-linha" style="top:${l.topo}px;height:${l.altura}px"></span>`).join("")}
        ${periodo.aoVivo ? `<span class="agora-linha" style="left:${posicao(periodo.ultimo).toFixed(1)}%"></span>` : ""}
        ${passagens.map((p) => htmlPassagem(p, linhas)).join("")}
        ${linhas.map((l) => l.notas.map((n) => htmlNota(n, l, aberta)).join("")).join("")}
        <div class="pauta-horas">${htmlMarcas(periodo, posicao)}</div>
      </div></div>
    </div>`;
}
