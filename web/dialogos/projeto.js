import { api } from "../nucleo/api.js";
import { aviso, tentar } from "../nucleo/aviso.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado, projetoAtual } from "../nucleo/estado.js";
import { carregarEstado, selecionar } from "../nucleo/navegacao.js";
import { abrirDialogo, fecharDialogo, rodapeDialogo } from "../componentes/dialogo.js";
import { icone } from "../componentes/icones.js";

const PROJETO_NOVO = { nome: "", caminho: "", repositorio: "", projeto_github: null, rotas: "", links: [], ferramentas: [], notas: "" };
const chaveDeUrl = (url) => url.trim().replace(/\/$/, "").toLowerCase();

function linhaLink(link = { rotulo: "", url: "" }, automatico = false) {
  const marca = automatico ? ` data-auto="1"` : "";
  return `<div class="par"><input name="rotulo" aria-label="Rótulo do link" placeholder="Rótulo (ex.: Figma)" value="${esc(link.rotulo)}"${marca}><input name="url" aria-label="Endereço do link" placeholder="https://…" value="${esc(link.url)}"${marca}><button type="button" class="so-icone" aria-label="Remover link" data-acao="remover-linha">${icone("fechar", 16)}</button></div>`;
}

function aplicarLinks(form, links, substituirAutomaticos) {
  const caixa = $("#links", form);
  for (const linha of $$(".par", caixa)) {
    const campos = $$("input", linha);
    const vazia = campos.every((c) => !c.value.trim());
    const automatica = campos.every((c) => c.dataset.auto);
    if (vazia || (substituirAutomaticos && automatica)) linha.remove();
  }
  const existentes = new Set($$("[name=url]", caixa).map((c) => chaveDeUrl(c.value)));
  let novos = 0;
  for (const link of links) {
    const chave = chaveDeUrl(link.url);
    if (existentes.has(chave)) continue;
    existentes.add(chave);
    caixa.insertAdjacentHTML("beforeend", linhaLink(link, true));
    novos += 1;
  }
  if (!$(".par", caixa)) caixa.insertAdjacentHTML("beforeend", linhaLink());
  return novos;
}

function juntarFerramentas(form, ferramentas) {
  const campo = form.elements.ferramentas;
  const atuais = campo.value.split(",").map((f) => f.trim()).filter(Boolean);
  const juntas = [...atuais, ...ferramentas.filter((f) => !atuais.some((a) => a.toLowerCase() === f.toLowerCase()))];
  campo.value = juntas.join(", ");
}

function preencherDetectado(form, campo, valor) {
  const elemento = form.elements[campo];
  if (!valor || (elemento.value && !elemento.dataset.auto)) return;
  elemento.value = valor;
  elemento.dataset.auto = "1";
}

function trocarPasta(form) {
  delete form.dataset.deteccao;
  for (const linha of $$(".par", form)) {
    const campos = $$("input", linha);
    if (campos.some((c) => !c.dataset.auto)) campos.forEach((c) => delete c.dataset.auto);
  }
  for (const campo of $$("[data-auto]", form)) {
    campo.value = "";
    delete campo.dataset.auto;
  }
  const preenchida = Boolean(form.elements.caminho.value.trim());
  $("#campos-projeto", form).disabled = !preenchida;
  $("#salvar-projeto", form).disabled = !preenchida;
  $("#estado-deteccao", form).textContent = preenchida ? "Use Detectar ou preencha os campos manualmente." : "Informe a pasta do projeto.";
}

function liberarCampos(form) {
  $("#campos-projeto", form).disabled = false;
  $("#salvar-projeto", form).disabled = false;
}

function htmlProjeto(projeto) {
  const p = projeto || PROJETO_NOVO;
  const github = p.projeto_github || { dono: "", numero: "" };
  const base = !projeto && estado.projetos.length
    ? `<label>Usar como base (copia ferramentas e links fixos do workflow)<select name="base"><option value="">Nenhum</option>${estado.projetos.map((b) => `<option value="${b.id}">${esc(b.nome)}</option>`).join("")}</select></label>`
    : "";
  const remover = projeto ? `<button type="button" class="perigo" data-acao="remover-projeto">Remover do app</button>` : "";
  return `<h3>${projeto ? "Editar projeto" : "Novo projeto"}</h3>
    <div class="campo">
      <span class="rotulo-campo">Pasta local</span>
      <div class="pasta">
        <div class="campo-com-botao">
          <input name="caminho" aria-label="Pasta local" required value="${esc(p.caminho)}" placeholder="Escolha a pasta do projeto" autocomplete="off">
          <button type="button" class="botao-interno" data-acao="escolher-pasta" title="Abrir o explorador de arquivos">${icone("pasta", 16)}<span>Procurar</span></button>
        </div>
        <button type="button" class="destaque" data-acao="detectar">${icone("busca", 16)}<span>Detectar</span></button>
      </div>
      <span class="dica" role="status" id="estado-deteccao">${projeto ? "" : "Escolha a pasta para liberar os outros campos."}</span>
    </div>
    <fieldset id="campos-projeto" ${projeto ? "" : "disabled"}>
      ${base}
      <div class="linha"><label>Nome<input name="nome" required value="${esc(p.nome)}"></label><label>GitHub (opcional)<input name="repositorio" placeholder="dono/projeto ou URL" value="${esc(p.repositorio)}"></label></div>
      <div class="linha-3"><label>GitHub Project: dono<input name="github_dono" value="${esc(github.dono)}"></label><label>GitHub Project: número<input name="github_numero" value="${esc(github.numero)}"></label><label>rotas.json (relativo)<input name="rotas" value="${esc(p.rotas)}" placeholder="scripts/ia/rotas.json"></label></div>
      <span class="rotulo-campo">Links do workflow</span>
      <div id="links">${(p.links.length ? p.links : [undefined]).map((l) => linhaLink(l)).join("")}</div>
      <div><button type="button" class="mini" data-acao="adicionar-linha">Adicionar link</button></div>
      <label>Ferramentas (separadas por vírgula)<input name="ferramentas" value="${esc(p.ferramentas.join(", "))}" placeholder="Claude Code, Antigravity CLI, Codex CLI, Figma, Spec Kit"></label>
      <label>Notas <span class="dica">Use <code>## Título</code> para separar seções. #12, PR #8, exec:id, links e <code>\`caminho/arquivo\`</code> viram referências.</span><textarea name="notas" rows="8">${esc(p.notas)}</textarea></label>
      <div><button type="button" class="mini" data-acao="notas-padrao">Inserir seções padrão</button></div>
    </fieldset>
    ${rodapeDialogo("Salvar", { esquerda: remover, atributos: `id="salvar-projeto" ${projeto ? "" : "disabled"}` })}`;
}

function corpoDoFormulario(form, projeto) {
  const valor = (nome) => form.elements[nome].value;
  return {
    id: projeto?.id,
    nome: valor("nome"),
    caminho: valor("caminho"),
    repositorio: valor("repositorio"),
    rotas: valor("rotas"),
    projeto_github: { dono: valor("github_dono"), numero: valor("github_numero") },
    links: $$(".par", form).map((linha) => ({ rotulo: $("[name=rotulo]", linha).value, url: $("[name=url]", linha).value })),
    ferramentas: valor("ferramentas").split(","),
    notas: valor("notas"),
  };
}

function aoEscolherBase(form, evento) {
  const base = estado.projetos.find((b) => b.id === evento.target.value);
  if (!base) return;
  juntarFerramentas(form, base.ferramentas);
  const repositorio = (base.repositorio || "").toLowerCase();
  const fixos = base.links.filter((l) => !repositorio || !l.url.toLowerCase().includes(repositorio));
  const novos = aplicarLinks(form, fixos, false);
  aviso(`Base ${base.nome}: ${base.ferramentas.length} ferramenta(s) e ${novos} link(s) adicionados`);
}

function dialogoProjeto(projeto) {
  abrirDialogo(
    htmlProjeto(projeto),
    async (form) => {
      const salvo = await api("/api/projetos", { metodo: "POST", corpo: corpoDoFormulario(form, projeto) });
      aviso("Projeto salvo");
      return async () => {
        estado.projetos = (await api("/api/estado")).projetos;
        if (!projeto) estado.aba = "central";
        await selecionar(salvo.id);
      };
    },
    (form) => {
      form.addEventListener("input", (evento) => delete evento.target.dataset.auto);
      form.elements.base?.addEventListener("change", (evento) => aoEscolherBase(form, evento));
      form.elements.caminho.addEventListener("input", () => trocarPasta(form));
      form.elements.caminho.addEventListener("keydown", (evento) => {
        if (evento.key !== "Enter") return;
        evento.preventDefault();
        tentar(detectar)();
      });
    },
  );
}

function resumoDeteccao(dados, novos) {
  const achados = [
    dados.repositorio && `repositório ${dados.repositorio}`,
    dados.rotas && "workflow",
    dados.projeto_github && `GitHub Project #${dados.projeto_github.numero}`,
    dados.ferramentas.length && `${dados.ferramentas.length} ferramenta(s)`,
    novos && `${novos} link(s)`,
    dados.notas && "notas do README",
  ].filter(Boolean);
  const avisoProjetos = !dados.projeto_github && dados.projetos_encontrados > 1 ? ` O repositório tem ${dados.projetos_encontrados} GitHub Projects; informe o número.` : "";
  const texto = achados.length ? `Detectado: ${achados.join(", ")}. Revise e complete os campos.` : "Nada encontrado automaticamente. Preencha os campos à mão.";
  return texto + avisoProjetos;
}

function aplicarDeteccao(form, dados) {
  preencherDetectado(form, "nome", dados.nome);
  preencherDetectado(form, "repositorio", dados.repositorio);
  preencherDetectado(form, "rotas", dados.rotas);
  preencherDetectado(form, "notas", dados.notas);
  if (dados.projeto_github) {
    preencherDetectado(form, "github_dono", dados.projeto_github.dono);
    preencherDetectado(form, "github_numero", dados.projeto_github.numero);
  } else {
    preencherDetectado(form, "github_dono", dados.repositorio ? dados.repositorio.split("/")[0] : "");
  }
  const ferramentas = form.elements.ferramentas;
  if (!ferramentas.value.trim() || ferramentas.dataset.auto) {
    ferramentas.value = "";
    juntarFerramentas(form, dados.ferramentas);
    ferramentas.dataset.auto = "1";
  }
  return aplicarLinks(form, dados.links, true);
}

let sequencia = 0;

async function detectar() {
  const form = $("#formulario");
  const caminho = form.elements.caminho.value.trim();
  const situacao = $("#estado-deteccao", form);
  if (!caminho) throw new Error("Escolha a pasta do projeto primeiro");
  const chave = String(++sequencia);
  form.dataset.deteccao = chave;
  const atual = () => form.isConnected && form.dataset.deteccao === chave && form.elements.caminho.value.trim() === caminho;
  situacao.textContent = "Detectando…";
  let dados;
  try {
    dados = await api(`/api/detectar?caminho=${encodeURIComponent(caminho)}`);
  } catch (erro) {
    if (!atual()) return;
    liberarCampos(form);
    situacao.textContent = erro.message + " Confira a pasta ou preencha os campos manualmente.";
    return;
  }
  if (!atual()) return;
  const novos = aplicarDeteccao(form, dados);
  liberarCampos(form);
  situacao.textContent = resumoDeteccao(dados, novos);
}

async function escolherPasta(botao) {
  const form = $("#formulario");
  const situacao = $("#estado-deteccao", form);
  const inicial = form.elements.caminho.value;
  botao.disabled = true;
  situacao.textContent = "Escolha a pasta na janela do explorador de arquivos…";
  try {
    const { caminho } = await api(`/api/escolher-pasta?inicial=${encodeURIComponent(form.elements.caminho.value)}`);
    if (!form.isConnected || !$("#dialogo").open || form.elements.caminho.value !== inicial) return;
    if (!caminho) {
      situacao.textContent = "Nenhuma pasta selecionada.";
      return;
    }
    if (form.elements.caminho.value !== caminho) {
      form.elements.caminho.value = caminho;
      trocarPasta(form);
    }
    await detectar();
  } catch (erro) {
    situacao.textContent = erro.message;
    throw erro;
  } finally {
    botao.disabled = false;
  }
}

async function removerProjeto() {
  if (!confirm("Remover este projeto do app? Os arquivos da pasta não são tocados.")) return;
  await api(`/api/projetos/${estado.atual}`, { metodo: "DELETE" });
  fecharDialogo();
  estado.atual = null;
  await carregarEstado();
}

function inserirSecoesPadrao(campo) {
  const existentes = new Set(campo.value.split("\n").filter((l) => l.startsWith("## ")).map((l) => l.trim()));
  const faltando = estado.modelo_notas.split("\n").filter((l) => l.startsWith("## ") && !existentes.has(l.trim()));
  if (!faltando.length) return aviso("As seções padrão já estão nas notas");
  campo.value = [campo.value.trimEnd(), ...faltando.map((titulo) => `${titulo}\n`)].filter(Boolean).join("\n\n");
  campo.focus();
}

export const ACOES_PROJETO = {
  "novo-projeto": () => dialogoProjeto(null),
  "editar-projeto": () => dialogoProjeto(projetoAtual()),
  detectar,
  "escolher-pasta": (d, botao) => escolherPasta(botao),
  "notas-padrao": () => inserirSecoesPadrao($("#formulario").elements.notas),
  "adicionar-linha": () => $("#links").insertAdjacentHTML("beforeend", linhaLink()),
  "remover-linha": (d, alvo) => alvo.closest(".par").remove(),
  "remover-projeto": removerProjeto,
};
