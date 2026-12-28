import { $, $$, esc, trocar } from "../nucleo/dom.js";
import { estado, faseDoFluxo } from "../nucleo/estado.js";
import { situacao } from "../nucleo/fila.js";
import { chamadasDoFluxo, ligacoesDoFluxo, posicionar, seguintesDe } from "../nucleo/ligacoes.js";
import { nomeDaAcao, nomeDoExecutor, numeroDaIssue, vozDe } from "../nucleo/vozes.js";
import { icone } from "./icones.js";

const LARGURA = 222;
const TOPO = 58;
const LINHA = 38;
const VAO_X = 58;
const VAO_Y = 34;
const PASSO_TECLADO = 20;
const LIMITE_CLIQUE = 4;
const ZOOM = { minimo: 0.35, maximo: 1.5, inicial: 0.7 };
const ESPACO_DO_DETALHE = 444;
const TELA_LARGA = "(min-width: 1101px)";
const TIPOS = { script: "Script", gate: "Bloqueio", confirmar: "Confirma", manual: "Você" };
const CHAVE = "orquestra.mapa.";

let vista = { x: 24, y: 24, z: 1 };
let posicoes = {};
let projeto = null;
let gesto = null;
let ligacaoAberta = null;
let opcoes = {};

export const arrastando = () => Boolean(gesto);

function lerPosicoes() {
  try {
    return JSON.parse(localStorage.getItem(CHAVE + estado.atual)) || {};
  } catch {
    return {};
  }
}

function gravarPosicoes() {
  try {
    localStorage.setItem(CHAVE + estado.atual, JSON.stringify(posicoes));
  } catch {
    return;
  }
}

function situacaoDaFase(fase) {
  const alvo = Number(estado.alvoFluxo) || null;
  const execucoes = estado.execucoes.filter((e) => e.acao === fase.nome && !e.simulada && (!alvo || numeroDaIssue(e) === alvo)).sort((a, b) => b.inicio - a.inicio);
  if (alvo) return execucoes[0] ? { ...situacao(execucoes[0]), id: execucoes[0].id } : null;
  const ativas = execucoes.map((e) => ({ ...situacao(e), id: e.id, numero: numeroDaIssue(e) }));
  const destaque = ativas.find((s) => s.grupo === "atencao") || ativas.find((s) => s.grupo === "curso");
  return destaque ? { ...destaque, rotulo: destaque.numero ? `${destaque.rotulo} #${destaque.numero}` : destaque.rotulo } : null;
}

function opcoesDeAgente(atual) {
  const lista = estado.fluxo.executores;
  const nomes = lista.some((e) => e.nome === atual) ? lista.map((e) => e.nome) : [atual, ...lista.map((e) => e.nome)];
  return nomes.map((nome) => `<option value="${esc(nome)}" ${nome === atual ? "selected" : ""}>${esc(nomeDoExecutor(nome))}</option>`).join("");
}

function linhasDaFase(fase) {
  if (fase.encadeia.length) {
    return fase.encadeia.map((nome, i) => `<div class="no-linha"><span class="no-ordem">${i + 1}</span><span class="no-texto">${esc(nomeDaAcao(nome))}</span></div>`);
  }
  return fase.etapas.flatMap((etapa) => {
    if (etapa.tipo !== "ia") return [`<div class="no-linha no-passo" title="${esc(etapa.texto)}"><span class="no-tipo">${TIPOS[etapa.tipo] || esc(etapa.tipo)}</span><span class="no-texto">${esc(etapa.texto)}</span></div>`];
    const dados = `data-fase="${esc(fase.nome)}" data-indice="${etapa.indice}"`;
    const total = etapa.executores.length;
    const linhas = etapa.executores.map((nome, i) => `
      <div class="no-linha no-agente" ${dados} data-posicao="${i}">
        <button type="button" class="no-ordem" data-puxar ${total > 1 ? "" : "disabled"} data-foco="ordem-${esc(fase.nome)}-${etapa.indice}-${i}" aria-label="${esc(vozDe(nome).nome)}, posição ${i + 1} de ${total}. Use as setas para mudar a ordem." title="Arraste para mudar a ordem">${i + 1}</button>
        <select data-acao="trocar-executor" aria-label="Agente ${i + 1} de ${esc(nomeDaAcao(fase.nome))}" ${dados} data-posicao="${i}">${opcoesDeAgente(nome)}</select>
        ${total > 1 ? `<button type="button" class="so-icone no-remover" data-acao="remover-executor" aria-label="Remover ${esc(vozDe(nome).nome)}" title="Remover" ${dados} data-posicao="${i}">${icone("fechar", 14)}</button>` : ""}
      </div>`);
    return [...linhas, `<button type="button" class="no-somar" data-acao="adicionar-executor" ${dados}>${icone("somar", 14)}Agente reserva</button>`];
  });
}

function htmlNo(fase) {
  const s = situacaoDaFase(fase);
  const aberta = estado.detalheAberto && fase.nome === estado.faseAberta;
  const nome = nomeDaAcao(fase.nome);
  return `
    <article class="no ${aberta ? "aberta" : ""} ${s?.grupo || ""}" data-no="${esc(fase.nome)}">
      <button type="button" class="no-topo" data-acao="abrir-fase" data-fase="${esc(fase.nome)}" data-foco="no-${esc(fase.nome)}" aria-label="${esc(nome)}. Enter abre, setas movem o card.">
        <strong>${esc(nome)}</strong>
        ${s ? `<span class="no-situacao ${s.grupo}">${icone(s.icone, 14)}${esc(s.rotulo)}</span>` : `<code>${esc(fase.nome)}</code>`}
      </button>
      <div class="no-linhas">${linhasDaFase(fase).join("")}</div>
      <span class="porta porta-entrada"></span>
      <span class="porta porta-saida" data-porta title="Arraste até outro card para ligar"></span>
    </article>`;
}

function caminho(sx, sy, tx, ty, fundo, desvio) {
  if (Math.abs(sy - ty) < 1 && tx > sx) return `M${sx} ${sy}H${tx}`;
  const curva = (pontos) => {
    let d = `M${pontos[0][0]} ${pontos[0][1]}`;
    for (let i = 1; i < pontos.length - 1; i++) {
      const [ax, ay] = pontos[i - 1];
      const [bx, by] = pontos[i];
      const [cx, cy] = pontos[i + 1];
      const r = Math.min(10, Math.hypot(bx - ax, by - ay) / 2, Math.hypot(cx - bx, cy - by) / 2);
      d += `L${bx - Math.sign(bx - ax) * r} ${by - Math.sign(by - ay) * r}Q${bx} ${by} ${bx + Math.sign(cx - bx) * r} ${by + Math.sign(cy - by) * r}`;
    }
    const fim = pontos.at(-1);
    return `${d}L${fim[0]} ${fim[1]}`;
  };
  if (tx - sx > 40) {
    const meio = tx - 26 - desvio;
    return curva([[sx, sy], [meio, sy], [meio, ty], [tx, ty]]);
  }
  const baixo = fundo + desvio;
  return curva([[sx, sy], [sx + 22 + desvio, sy], [sx + 22 + desvio, baixo], [tx - 26 - desvio, baixo], [tx - 26 - desvio, ty], [tx, ty]]);
}

function geometria(de, para, linha) {
  const origem = posicoes[de];
  const destino = posicoes[para];
  const sy = origem.y + (linha === undefined ? TOPO / 2 : TOPO + linha * LINHA + LINHA / 2);
  const fimDaOrigem = origem.y + alturaDoNo(de);
  const fundo = destino.y - fimDaOrigem > VAO_Y / 2 ? destino.y - VAO_Y / 2 : Math.max(fimDaOrigem, destino.y + alturaDoNo(para)) + 14;
  return { sx: origem.x + LARGURA, sy, tx: destino.x, ty: destino.y + TOPO / 2, fundo };
}

const alturaDoNo = (nome) => $(`[data-no="${CSS.escape(nome)}"]`)?.offsetHeight || 150;

function htmlFio(classe, g, desvio, extra = "") {
  const d = caminho(g.sx, g.sy, g.tx - 7, g.ty, g.fundo, desvio);
  const pulso = classe.includes("ativo") ? `<circle r="4" class="fio-pulso"><animateMotion dur="1.4s" repeatCount="indefinite" path="${d}"/></circle>` : "";
  return `<g class="fio ${classe}">${extra ? `<path class="fio-alvo" d="${d}" ${extra}/>` : ""}<path class="fio-traco" d="${d}"/>${pulso}<path class="fio-ponta" d="M${g.tx - 9} ${g.ty - 5}l8 5l-8 5z"/></g>`;
}

function classeEstadoFio(de, para) {
  const sDe = situacaoDaFase(faseDoFluxo(de) || { nome: de })?.grupo;
  const sPara = situacaoDaFase(faseDoFluxo(para) || { nome: para })?.grupo;
  if (sDe === "curso" || sPara === "curso") return "ativo";
  if (sDe === "atencao" || sPara === "atencao") return "espera";
  return "";
}

function desenharFios() {
  const chegadas = new Map();
  const desvio = (para) => {
    const n = chegadas.get(para) || 0;
    chegadas.set(para, n + 1);
    return n * 9;
  };
  const fios = ligacoesDoFluxo().map((l) => {
    const aberta = ligacaoAberta?.de === l.de && ligacaoAberta.para === l.para;
    const estadoFio = classeEstadoFio(l.de, l.para);
    const texto = `${nomeDaAcao(l.de)} liga em ${nomeDaAcao(l.para)}, ${l.exige ? "obrigatória" : "sugestão"}. Enter edita.`;
    return htmlFio(`${l.exige ? "exige" : "sugere"} ${estadoFio} ${aberta ? "aberta" : ""}`, geometria(l.de, l.para), desvio(l.para),
      `data-acao="abrir-ligacao" data-de="${esc(l.de)}" data-para="${esc(l.para)}" data-foco="fio-${esc(l.de)}-${esc(l.para)}" tabindex="0" role="button" aria-label="${esc(texto)}"`);
  });
  const chamadas = chamadasDoFluxo().map((c) => htmlFio(`chama ${classeEstadoFio(c.de, c.para)}`, geometria(c.de, c.para, c.linha), desvio(c.para)));
  trocar($("#mapa-fios"), chamadas.join("") + fios.join(""));
}

function desenharLigacao() {
  const alvo = $("#mapa-ligacao");
  const l = ligacaoAberta && ligacoesDoFluxo().find((i) => i.de === ligacaoAberta.de && i.para === ligacaoAberta.para);
  alvo.hidden = !l;
  if (!l) {
    ligacaoAberta = null;
    return;
  }
  const g = geometria(l.de, l.para);
  const de = esc(nomeDaAcao(l.de));
  const para = esc(nomeDaAcao(l.para));
  const primeira = seguintesDe(l.de)[0] === l.para;
  const dados = `data-de="${esc(l.de)}" data-para="${esc(l.para)}"`;
  const avanca = g.tx - g.sx > 40;
  alvo.style.left = `${avanca ? g.tx - 40 : g.sx - 140}px`;
  alvo.style.top = `${avanca ? Math.max(g.sy, g.ty) + 14 : g.fundo + 32}px`;
  trocar(alvo, `
    <div class="ligacao-topo"><strong>${de} e ${para}</strong><button type="button" class="so-icone" data-acao="fechar-ligacao" aria-label="Fechar">${icone("fechar", 16)}</button></div>
    <label class="check"><input type="checkbox" data-ligacao="sugere" data-foco="ligacao-sugere" ${dados} ${l.sugere ? "checked" : ""}>Sugerir ${para} quando ${de} terminar</label>
    <label class="check"><input type="checkbox" data-ligacao="exige" data-foco="ligacao-exige" ${dados} ${l.exige ? "checked" : ""}>Exigir ${de} antes de ${para}</label>
    <div class="botoes">
      ${l.sugere && !primeira ? `<button type="button" data-acao="priorizar-ligacao" ${dados}>Sugerir primeiro</button>` : ""}
      <button type="button" data-acao="remover-ligacao" ${dados}>Remover ligação</button>
    </div>`);
}

function aplicarVista() {
  $("#mapa-mundo").style.transform = `translate(${vista.x}px, ${vista.y}px) scale(${vista.z})`;
  $("#mapa-ligacao").style.transform = `scale(${1 / vista.z})`;
  $("#mapa-zoom").textContent = `${Math.round(vista.z * 100)}%`;
}

function posicionarNos() {
  for (const no of $$("[data-no]")) {
    const p = posicoes[no.dataset.no];
    no.style.left = `${p.x}px`;
    no.style.top = `${p.y}px`;
  }
}

function posicoesAutomaticas() {
  const nomes = estado.fluxo.fases.map((f) => f.nome);
  return posicionar(nomes, [...ligacoesDoFluxo(), ...chamadasDoFluxo()], { largura: LARGURA, altura: alturaDoNo, vaoX: VAO_X, vaoY: VAO_Y, colunas: Math.max(3, Math.floor(($("#mapa").clientWidth / ZOOM.inicial - 24) / (LARGURA + VAO_X))) });
}

function limites() {
  const nomes = estado.fluxo.fases.map((f) => f.nome);
  const xs = nomes.map((n) => posicoes[n].x);
  const ys = nomes.map((n) => posicoes[n].y);
  return { x: Math.min(...xs), y: Math.min(...ys), direita: Math.max(...xs) + LARGURA, baixo: Math.max(...nomes.map((n) => posicoes[n].y + alturaDoNo(n))) };
}

export function enquadrar(minimo = ZOOM.minimo) {
  const area = $("#mapa");
  const l = limites();
  const z = Math.max(Math.min((area.clientWidth - 48) / (l.direita - l.x), (area.clientHeight - 96) / (l.baixo - l.y), 1), minimo);
  vista = { z, x: 24 - l.x * z, y: 24 - l.y * z };
  aplicarVista();
}

export function organizar() {
  const anteriores = posicoes;
  posicoes = posicoesAutomaticas();
  gravarPosicoes();
  posicionarNos();
  desenharFios();
  desenharLigacao();
  enquadrar(ZOOM.inicial);
  return () => {
    posicoes = anteriores;
    gravarPosicoes();
    desenharMapa();
  };
}

export function mudarZoom(fator, cx, cy) {
  const area = $("#mapa");
  const px = cx ?? area.clientWidth / 2;
  const py = cy ?? area.clientHeight / 2;
  const z = Math.max(Math.min(vista.z * fator, ZOOM.maximo), ZOOM.minimo);
  vista = { z, x: px - ((px - vista.x) * z) / vista.z, y: py - ((py - vista.y) * z) / vista.z };
  aplicarVista();
}

export function mostrarNo(nome) {
  const area = $("#mapa");
  const p = posicoes[nome];
  if (!area || !p || !matchMedia(TELA_LARGA).matches) return;
  const direita = vista.x + (p.x + LARGURA) * vista.z;
  const limite = area.clientWidth - ESPACO_DO_DETALHE;
  if (direita <= limite) return;
  vista = { ...vista, x: vista.x - (direita - limite) };
  aplicarVista();
}

export function abrirLigacao(de, para) {
  ligacaoAberta = de ? { de, para } : null;
  desenharFios();
  desenharLigacao();
  if (ligacaoAberta) trazerParaVista($("#mapa-ligacao"));
}

function trazerParaVista(elemento) {
  const area = $("#mapa").getBoundingClientRect();
  const caixa = elemento.getBoundingClientRect();
  const sobra = {
    x: Math.max(0, caixa.right - area.right + 12) || Math.min(0, caixa.left - area.left - 12),
    y: Math.max(0, caixa.bottom - area.bottom + 64) || Math.min(0, caixa.top - area.top - 12),
  };
  if (!sobra.x && !sobra.y) return;
  vista = { ...vista, x: vista.x - sobra.x, y: vista.y - sobra.y };
  aplicarVista();
}

const ESTRUTURA = `
  <div class="mapa" id="mapa">
    <div id="mapa-mundo">
      <svg id="mapa-fios" width="1" height="1" overflow="visible"></svg>
      <svg width="1" height="1" overflow="visible" class="fio sugere" aria-hidden="true"><path class="fio-traco" id="fio-solto"/></svg>
      <div id="mapa-nos"></div>
      <div id="mapa-ligacao" role="dialog" aria-label="Ligação entre ações" hidden></div>
    </div>
    <div class="mapa-legenda" aria-hidden="true">
      <span><svg width="26" height="8" class="fio exige"><path class="fio-traco" d="M0 4H26"/></svg>exige antes</span>
      <span><svg width="26" height="8" class="fio sugere"><path class="fio-traco" d="M0 4H26"/></svg>sugere depois</span>
      <span><svg width="26" height="8" class="fio chama"><path class="fio-traco" d="M0 4H26"/></svg>roda dentro</span>
    </div>
    <div class="mapa-zoom">
      <button type="button" class="so-icone" data-acao="mapa-zoom" data-fator="0.8" aria-label="Afastar" title="Afastar">${icone("menos", 16)}</button>
      <span id="mapa-zoom">100%</span>
      <button type="button" class="so-icone" data-acao="mapa-zoom" data-fator="1.25" aria-label="Aproximar" title="Aproximar">${icone("somar", 16)}</button>
      <button type="button" class="so-icone" data-acao="mapa-enquadrar" aria-label="Mostrar tudo" title="Mostrar tudo">${icone("enquadrar", 16)}</button>
    </div>
  </div>`;

export function montarMapa(alvo, acoes) {
  opcoes = acoes;
  alvo.innerHTML = ESTRUTURA;
  const mapa = $("#mapa");
  mapa.addEventListener("pointerdown", aoPressionar);
  mapa.addEventListener("pointermove", aoMover);
  mapa.addEventListener("pointerup", aoSoltar);
  mapa.addEventListener("pointercancel", aoCancelar);
  mapa.addEventListener("wheel", aoRolar, { passive: false });
  mapa.addEventListener("keydown", aoTeclar);
  mapa.addEventListener("focusin", aoFocar);
  mapa.addEventListener("scroll", () => mapa.scrollTo(0, 0));
  mapa.addEventListener("click", engolirClique, true);
}

export function desenharMapa() {
  if (gesto) return;
  const novo = projeto !== estado.atual || !$("#mapa-nos").childNodes.length;
  trocar($("#mapa-nos"), estado.fluxo.fases.map(htmlNo).join(""));
  if (novo) {
    projeto = estado.atual;
    ligacaoAberta = null;
    posicoes = lerPosicoes();
  }
  if (estado.fluxo.fases.some((f) => !posicoes[f.nome])) posicoes = { ...posicoesAutomaticas(), ...posicoes };
  posicionarNos();
  desenharFios();
  desenharLigacao();
  if (novo) enquadrar(ZOOM.inicial);
}

function noMundo(evento) {
  const r = $("#mapa").getBoundingClientRect();
  return { x: (evento.clientX - r.left - vista.x) / vista.z, y: (evento.clientY - r.top - vista.y) / vista.z };
}

let moveu = false;

function aoPressionar(evento) {
  if (evento.button !== 0 || gesto) return;
  moveu = false;
  const alvo = evento.target;
  if (alvo.closest("#mapa-ligacao, .mapa-zoom, select, .no-remover, .no-somar, .fio-alvo")) return;
  const no = alvo.closest("[data-no]");
  const base = { id: evento.pointerId, x: evento.clientX, y: evento.clientY };
  if (alvo.closest("[data-porta]")) gesto = { ...base, tipo: "ligar", de: no.dataset.no };
  else if (alvo.closest("[data-puxar]")) gesto = { ...base, tipo: "ordenar", linha: alvo.closest(".no-agente") };
  else if (no) gesto = { ...base, tipo: "mover", no, inicio: { ...posicoes[no.dataset.no] } };
  else gesto = { ...base, tipo: "deslocar", inicio: { ...vista } };
}

function aoMover(evento) {
  if (!gesto || evento.pointerId !== gesto.id) return;
  const dx = evento.clientX - gesto.x;
  const dy = evento.clientY - gesto.y;
  if (!moveu) {
    if (Math.hypot(dx, dy) < LIMITE_CLIQUE) return;
    moveu = true;
    $("#mapa").setPointerCapture(gesto.id);
    $("#mapa").dataset.gesto = gesto.tipo;
  }
  GESTOS[gesto.tipo].mover(evento, dx, dy);
}

function encerrarGesto() {
  const encerrado = gesto;
  gesto = null;
  delete $("#mapa").dataset.gesto;
  $("#fio-solto").removeAttribute("d");
  $$(".no.destino").forEach((n) => n.classList.remove("destino"));
  return encerrado;
}

function aoSoltar(evento) {
  if (!gesto || evento.pointerId !== gesto.id) return;
  const encerrado = encerrarGesto();
  if (moveu) GESTOS[encerrado.tipo].soltar?.(encerrado, evento);
  else if (encerrado.tipo === "deslocar") opcoes.limpar();
}

function aoCancelar() {
  if (!gesto) return;
  const encerrado = encerrarGesto();
  if (encerrado.tipo === "mover") posicoes[encerrado.no.dataset.no] = encerrado.inicio;
  if (encerrado.linha) encerrado.linha.style.transform = "";
  desenharMapa();
}

function engolirClique(evento) {
  if (!moveu) return;
  moveu = false;
  evento.stopPropagation();
  evento.preventDefault();
}

const noSobPonteiro = (evento) => document.elementFromPoint(evento.clientX, evento.clientY)?.closest("[data-no]");

function destinoDaLinha(linha, dy) {
  const total = $$(`.no-agente[data-indice="${linha.dataset.indice}"]`, linha.parentElement).length;
  const posicao = Number(linha.dataset.posicao);
  return Math.max(0, Math.min(total - 1, posicao + Math.round(dy / vista.z / LINHA)));
}

const GESTOS = {
  deslocar: {
    mover: (_, dx, dy) => {
      vista = { ...vista, x: gesto.inicio.x + dx, y: gesto.inicio.y + dy };
      aplicarVista();
    },
  },
  mover: {
    mover: (_, dx, dy) => {
      const nome = gesto.no.dataset.no;
      posicoes[nome] = { x: Math.round(gesto.inicio.x + dx / vista.z), y: Math.round(gesto.inicio.y + dy / vista.z) };
      gesto.no.style.left = `${posicoes[nome].x}px`;
      gesto.no.style.top = `${posicoes[nome].y}px`;
      desenharFios();
      desenharLigacao();
    },
    soltar: () => gravarPosicoes(),
  },
  ordenar: {
    mover: (_, dx, dy) => {
      const { linha } = gesto;
      const posicao = Number(linha.dataset.posicao);
      const destino = destinoDaLinha(linha, dy);
      linha.classList.add("puxada");
      linha.style.transform = `translateY(${dy / vista.z}px)`;
      for (const outra of $$(`.no-agente[data-indice="${linha.dataset.indice}"]`, linha.parentElement)) {
        if (outra === linha) continue;
        const i = Number(outra.dataset.posicao);
        const passo = i > posicao && i <= destino ? -LINHA : i < posicao && i >= destino ? LINHA : 0;
        outra.style.transform = passo ? `translateY(${passo}px)` : "";
      }
    },
    soltar: ({ linha, y }, evento) => {
      const destino = destinoDaLinha(linha, evento.clientY - y);
      $$(".no-agente", linha.parentElement).forEach((l) => {
        l.style.transform = "";
        l.classList.remove("puxada");
      });
      if (destino !== Number(linha.dataset.posicao)) opcoes.reordenar(linha.dataset, destino);
    },
  },
  ligar: {
    mover: (evento) => {
      const p = noMundo(evento);
      const o = posicoes[gesto.de];
      $("#fio-solto").setAttribute("d", `M${o.x + LARGURA} ${o.y + TOPO / 2}L${p.x} ${p.y}`);
      const destino = noSobPonteiro(evento);
      $$(".no.destino").forEach((n) => n !== destino && n.classList.remove("destino"));
      if (destino && destino.dataset.no !== gesto.de) destino.classList.add("destino");
    },
    soltar: ({ de }, evento) => {
      const para = noSobPonteiro(evento)?.dataset.no;
      if (para && para !== de) opcoes.ligar(de, para);
    },
  },
};

function aoRolar(evento) {
  if (evento.target.closest("#mapa-ligacao")) return;
  evento.preventDefault();
  const r = $("#mapa").getBoundingClientRect();
  if (evento.ctrlKey || evento.metaKey) return mudarZoom(Math.exp(-evento.deltaY * 0.004), evento.clientX - r.left, evento.clientY - r.top);
  const [dx, dy] = evento.shiftKey ? [evento.deltaY, 0] : [evento.deltaX, evento.deltaY];
  vista = { ...vista, x: vista.x - dx, y: vista.y - dy };
  aplicarVista();
}

function aoFocar(evento) {
  if (gesto || !evento.target.matches(":focus-visible") || evento.target.matches("input, select")) return;
  $("#mapa").scrollTo(0, 0);
  trazerParaVista(evento.target);
}

const SETAS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

function aoTeclar(evento) {
  const alvo = evento.target;
  if (evento.key === "Escape" && ligacaoAberta) {
    evento.stopPropagation();
    return abrirLigacao(null);
  }
  if (alvo.matches(".fio-alvo") && ["Enter", " "].includes(evento.key)) {
    evento.preventDefault();
    abrirLigacao(alvo.dataset.de, alvo.dataset.para);
    return $("#mapa-ligacao input")?.focus();
  }
  const seta = SETAS[evento.key];
  if (!seta) return;
  if (alvo.matches(".no-topo")) {
    evento.preventDefault();
    const nome = alvo.dataset.fase;
    posicoes[nome] = { x: posicoes[nome].x + seta[0] * PASSO_TECLADO, y: posicoes[nome].y + seta[1] * PASSO_TECLADO };
    gravarPosicoes();
    posicionarNos();
    desenharFios();
  } else if (alvo.matches("[data-puxar]") && seta[1]) {
    evento.preventDefault();
    const { dataset } = alvo.closest(".no-agente");
    const destino = Number(dataset.posicao) + seta[1];
    const total = faseDoFluxo(dataset.fase).etapas.find((e) => e.indice === Number(dataset.indice)).executores.length;
    if (destino >= 0 && destino < total) opcoes.reordenar(dataset, destino);
  }
}
