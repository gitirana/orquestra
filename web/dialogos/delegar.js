import { revisaoPendente } from "../nucleo/fila.js";
import { api } from "../nucleo/api.js";
import { aviso } from "../nucleo/aviso.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, projetoAtual } from "../nucleo/estado.js";
import { abrirExecucao } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

const CARACTERES_POR_TOKEN = 4;
const CAMPOS_DO_ALVO = ["numero", "titulo", "url", "sha", "base", "repositorio"];
const PADRAO_POR_TIPO = {
  pr: { tarefa: "pr-revisar", agente: "codex" },
  issue: { tarefa: "issue-analisar", agente: "claude" },
};

function itemAlvo(tipo, numeroAlvo) {
  const lista = tipo === "pr" ? estado.github.prs : estado.github.issues;
  return lista.find((i) => i.numero === Number(numeroAlvo));
}

export function htmlDelegar(tipo, item) {
  const liberar = item.checks === "ok" && item.revisao === "APPROVED" && item.integracao === "CLEAN" && !item.rascunho && !revisaoPendente(item);
  const tarefas = Object.entries(estado.tarefas).filter(([id, t]) => (t.alvo === tipo || t.alvo === "qualquer") && (id !== "pr-concluir" || liberar));
  const agentes = Object.entries(estado.agentes);
  return `<h3>Delegar ${tipo === "pr" ? "PR" : "issue"} #${item.numero}</h3>
    <p>${esc(item.titulo)}</p>
    <label>Tarefa<select name="tarefa">${tarefas.map(([id, t]) => `<option value="${id}">${esc(t.rotulo)}${t.modo === "leitura" ? " (somente leitura)" : ""}</option>`).join("")}</select></label>
    <div class="linha"><label>Agente<select name="agente">${agentes.map(([id, a]) => `<option value="${id}">${esc(a.rotulo || id)}</option>`).join("")}</select></label><label>Modelo<select name="modelo"></select></label></div>
    <label class="check"><input type="checkbox" name="fallback" checked> Fallback automático quando acabar a cota <span class="dica" id="cadeia"></span></label>
    <label class="check"><input type="checkbox" name="cerebro"> Incluir o segundo cérebro <span class="dica" id="tamanho-cerebro"></span></label>
    <label class="check"><input type="checkbox" name="resumos"> Incluir resumos de execuções anteriores <span class="dica" id="tamanho-resumos"></span></label>
    <label class="check"><input type="checkbox" name="resumir" checked> Pedir ao agente um resumo estruturado no fim</label>
    <label>Instruções extras (opcional)<textarea name="extra" rows="3" placeholder="Ex.: ignore os avisos de lint em arquivos gerados"></textarea></label>
    <label>Prompt que será enviado <span class="dica" id="tamanho"></span></label>
    <div class="previa" id="previa"></div>
    ${rodapeDialogo("Enviar ao agente")}`;
}

function previaDoPrompt(form, alvo, contextos) {
  let texto = estado.tarefas[form.elements.tarefa.value].prompt;
  for (const chave of CAMPOS_DO_ALVO) texto = texto.split(`{${chave}}`).join(alvo[chave]);
  const { elements: campos } = form;
  return [
    texto,
    campos.extra.value.trim(),
    campos.cerebro.checked ? contextos.cerebro : "",
    campos.resumos.checked ? contextos.resumos : "",
    campos.resumir.checked ? contextos.instrucao : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function carregarContexto(form, origem, alvo, contar, tocados) {
  const rotulo = $(`#tamanho-${origem}`);
  return api(`/api/projetos/${estado.atual}/${origem}/contexto?numero=${alvo.numero}`)
    .then((contexto) => {
      rotulo.textContent = contexto.texto ? `(${contar(contexto.texto)})` : "(vazio)";
      if (!tocados.has(origem)) form.elements[origem].checked = Boolean(contexto.texto);
      return contexto;
    })
    .catch(() => {
      rotulo.textContent = "(indisponível)";
      return { texto: "" };
    });
}

const contarRegistros = (texto) => `${texto.split("\n").filter((l) => l.startsWith("- ")).length} registros`;
const contarResumos = (texto) => `${texto.split("\n").filter((l) => l.includes(" · exec:")).length} resumos`;

function atualizarModelos(form) {
  const agente = estado.agentes[form.elements.agente.value];
  const modeloAtual = form.elements.modelo.value;
  form.elements.modelo.innerHTML = agente.modelos.map((m) => `<option ${m === modeloAtual ? "selected" : ""}>${esc(m)}</option>`).join("");
  const reservas = (agente.fallback || []).filter((r) => !r.endsWith(":opus"));
  $("#cadeia").textContent = reservas.length ? `(depois: ${reservas.join(", ")})` : "(sem reserva configurada)";
}

function escolherPadroes(form, tipo, tarefa) {
  const padrao = PADRAO_POR_TIPO[tipo];
  const escolhida = [tarefa, padrao.tarefa].find((t) => estado.tarefas[t]);
  if (escolhida) form.elements.tarefa.value = escolhida;
  form.elements.agente.value = padrao.agente in estado.agentes ? padrao.agente : Object.keys(estado.agentes)[0];
  atualizarModelos(form);
  if (form.elements.agente.value === "claude") form.elements.modelo.value = "sonnet";
}

function dialogoDelegar(tipo, numeroAlvo, tarefa) {
  const item = itemAlvo(tipo, numeroAlvo);
  const alvo = { tipo, numero: item.numero, titulo: item.titulo, url: item.url, sha: item.sha, base: item.base, repositorio: projetoAtual()?.repositorio };
  const contextos = { cerebro: "", resumos: "", instrucao: "" };
  abrirDialogo(
    htmlDelegar(tipo, item),
    async (form) => {
      const execucao = await api(`/api/projetos/${estado.atual}/delegar`, {
        metodo: "POST",
        corpo: {
          tarefa: form.elements.tarefa.value,
          alvo,
          agente: form.elements.agente.value,
          modelo: form.elements.modelo.value,
          fallback: form.elements.fallback.checked,
          extra: form.elements.extra.value,
          cerebro: form.elements.cerebro.checked,
          resumos: form.elements.resumos.checked,
          resumir: form.elements.resumir.checked,
        },
      });
      aviso(`Enviado para ${execucao.agente}`);
      return () => abrirExecucao(execucao.id);
    },
    (form) => {
      const atualizar = () => {
        atualizarModelos(form);
        const texto = previaDoPrompt(form, alvo, contextos);
        $("#previa").textContent = texto || "(escreva o prompt em Instruções extras)";
        $("#tamanho").textContent = `${texto.length} caracteres ≈ ${Math.ceil(texto.length / CARACTERES_POR_TOKEN)} tokens`;
      };
      const tocados = new Set();
      Promise.all([carregarContexto(form, "cerebro", alvo, contarRegistros, tocados), carregarContexto(form, "resumos", alvo, contarResumos, tocados)]).then(([cerebro, resumos]) => {
        if (!form.isConnected) return;
        Object.assign(contextos, { cerebro: cerebro.texto, resumos: resumos.texto, instrucao: resumos.instrucao || "" });
        atualizar();
      });
      escolherPadroes(form, tipo, tarefa);
      form.addEventListener("change", (evento) => tocados.add(evento.target.name));
      form.addEventListener("input", atualizar);
      atualizar();
    },
  );
}

export const ACOES_DELEGAR = {
  delegar: (d) => dialogoDelegar(d.tipo, d.numero, d.tarefa),
};
