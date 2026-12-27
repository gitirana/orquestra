import { api } from "../nucleo/api.js";
import { $, $$, esc } from "../nucleo/dom.js";
import { estado, modeloDeRevisao } from "../nucleo/estado.js";
import { numero, plural } from "../nucleo/formato.js";
import { abrirExecucao } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";

export function aproveitaveis(anterior, alvo, modelo) {
  if (!anterior?.auditoria || ["rodando", "na fila"].includes(anterior.status)) return [];
  if (anterior.agente !== "claude:" + modelo || ["sha", "base", "repositorio", "numero", "assinatura"].some((k) => anterior.alvo[k] !== alvo[k])) return [];
  return Object.entries(anterior.auditoria.resultados).filter(([, r]) => ["aprovada", "corrigir"].includes(r.decisao)).map(([i]) => Number(i));
}

function tituloParte(texto, indice) {
  const arquivos = [...texto.matchAll(/^diff --git (.+)$/gm)].map((m) => m[1].split("/").pop());
  const nome = arquivos[0] || "Diff";
  return `Parte ${indice} · ${nome}${arquivos.length > 1 ? " e mais " + (arquivos.length - 1) : ""}`;
}

export function htmlPrevia({ alvo, partes }, anterior) {
  const linhas = partes.map((texto, i) => `<label class="check"><input type="checkbox" name="parte" value="${i + 1}"><span>${esc(tituloParte(texto, i + 1))}</span></label>`);
  return `<h3>Revisão supervisionada · PR #${alvo.numero}</h3>
    <p>${esc(alvo.repositorio)} · <code>${esc(alvo.sha.slice(0, 10))}</code> · ${plural(alvo.arquivos, "arquivo", "arquivos")}</p>
    <p>O Claude Code recebe o diff selecionado, uma parte por chamada. A revisão não altera arquivos nem publica no GitHub.</p>
    <label>Revisor<select name="modelo"><option value="sonnet">Sonnet</option><option value="haiku">Haiku</option></select></label>
    ${anterior?.status === "sem confirmação" ? '<label class="check"><input type="checkbox" name="parada" required>Confirmei que a execução anterior parou, inclusive em outros painéis.</label>' : ""}
    <label class="check" hidden id="retomar"><input type="checkbox" name="retomar" checked><span></span></label>
    <div class="botoes"><strong>Partes do diff</strong><button type="button" class="mini" id="todas">Selecionar todas</button></div>
    <div class="partes-diff">${linhas.join("")}</div>
    <p class="dica" id="estimativa" aria-live="polite"></p>
    <details><summary>Conferir o que será enviado</summary><pre class="previa"></pre></details>
    <p class="perigo" role="alert" hidden></p>
    ${rodapeDialogo("Iniciar revisão")}`;
}

function selecionadas(form) {
  return $$("input[name=parte]:checked:not(:disabled)", form).map((campo) => Number(campo.value));
}

function configurar(form, plano, anterior) {
  const campos = $$("input[name=parte]", form);
  const retomar = $("#retomar", form);
  const todas = $("#todas", form);
  const atualizar = () => {
    const partes = selecionadas(form);
    const textos = partes.map((i) => plano.partes[i - 1]);
    const tokens = Math.ceil(textos.reduce((n, t) => n + t.length, 0) / 4);
    $("#estimativa", form).textContent = partes.length ? `${plural(partes.length, "chamada", "chamadas")} · cerca de ${numero(tokens)} tokens de entrada` : "Escolha uma ou mais partes.";
    $(".previa", form).textContent = textos.join("\n\n");
    todas.textContent = campos.every((c) => c.disabled || c.checked) ? "Limpar seleção" : "Selecionar todas";
    const completa = campos.every((c) => c.disabled);
    if (completa) $("#estimativa", form).textContent = "Todas as partes estão salvas. A versão será conferida no GitHub sem chamar o modelo.";
    todas.hidden = completa;
    $(".primario", form).disabled = !completa && !partes.length;
  };
  const reiniciar = () => {
    const feitas = aproveitaveis(anterior, plano.alvo, form.elements.modelo.value);
    retomar.hidden = !feitas.length || (feitas.length === campos.length && anterior.status !== "sem confirmação");
    $("span", retomar).textContent = `Aproveitar ${plural(feitas.length, "parte já revisada", "partes já revisadas")} desta versão`;
    for (const campo of campos) {
      campo.disabled = !retomar.hidden && form.elements.retomar.checked && feitas.includes(Number(campo.value));
      campo.checked = false;
    }
    const primeira = campos.find((c) => !c.disabled);
    if (primeira) primeira.checked = true;
    atualizar();
  };
  todas.onclick = () => {
    const marcar = campos.some((c) => !c.disabled && !c.checked);
    for (const campo of campos) campo.checked = marcar && !campo.disabled;
    atualizar();
  };
  form.elements.modelo.value = anterior?.agente === "claude:haiku" ? "haiku" : anterior ? "sonnet" : modeloDeRevisao(estado.atual);
  form.onchange = (evento) => ["parte", "parada"].includes(evento.target.name) ? atualizar() : reiniciar();
  reiniciar();
}

export async function abrirAuditoria(dados, botao) {
  const projeto = estado.atual;
  const caminho = `/api/projetos/${projeto}/prs/${dados.numero}/auditoria`;
  const ultima = estado.execucoes.find((e) => (e.auditoria || e.correcao) && e.projeto === projeto && e.alvo.numero === Number(dados.numero));
  const anterior = ultima?.auditoria && ultima.id === dados.id ? ultima : null;
  botao.disabled = true;
  const texto = botao.textContent;
  botao.textContent = "Conferindo diff…";
  try {
    const plano = await api(caminho);
    if (estado.atual !== projeto || !botao.isConnected || $("#dialogo").open) return;
    const { repositorio, sha, base, assinatura } = plano.alvo;
    abrirDialogo(htmlPrevia(plano, anterior), async (form) => {
      const origem = !$("#retomar", form).hidden && form.elements.retomar.checked ? anterior.id : null;
      const corpo = { repositorio, sha, base, assinatura, origem, confirmou_parada: form.elements.parada?.checked, modelo: form.elements.modelo.value, partes: selecionadas(form) };
      try {
        const item = await api(caminho, { metodo: "POST", corpo });
        return () => estado.atual === projeto && abrirExecucao(item.id);
      } catch (erro) {
        const alerta = $("[role=alert]", form);
        alerta.textContent = erro.message;
        alerta.hidden = false;
        return false;
      }
    }, (form) => configurar(form, plano, anterior));
  } finally {
    botao.disabled = false;
    botao.textContent = texto;
  }
}

const PERFIS = {
  python: "Python · python -m unittest discover tests",
  "buffd-unitarios": "Buffd · flutter pub get e dart test --concurrency=1 test/unit",
  "buffd-servidor": "Buffd · flutter pub get e dart test --concurrency=1 (requer banco de teste)",
};

export function htmlValidacao(perfis) {
  const opcoes = perfis.map((p) => `<option value="${esc(p)}">${esc(PERFIS[p])}</option>`);
  return `<label>Validação na pasta isolada<select name="perfil">
    <option value="">Somente diff e sintaxe disponível</option>${opcoes.join("")}
    </select></label>
    <div hidden id="validar-correcao">
      <p class="dica">Os testes executam código do PR com suas permissões locais. Use apenas projetos confiáveis e bancos de teste.</p>
      <label class="check"><input name="revisar" type="checkbox">Enviar o diff e o achado ao Codex após os testes passarem</label>
      <label class="check"><input name="repetir" type="checkbox">Autorizar uma segunda tentativa se os testes falharem ou o Codex pedir ajustes</label>
      <p class="dica" id="limite-chamadas" aria-live="polite"></p>
    </div>`;
}

function configurarValidacao(form) {
  const { perfil, revisar, repetir } = form.elements;
  form.onchange = () => {
    $("#validar-correcao", form).hidden = !perfil.value;
    if (!perfil.value) revisar.checked = repetir.checked = false;
    const limite = (repetir.checked ? 2 : 1) * (revisar.checked ? 2 : 1);
    $("#limite-chamadas", form).textContent = `Até ${plural(limite, "chamada", "chamadas")} de IA, em sequência. A nova tentativa inclui a proposta anterior e o motivo da recusa, sem o log dos testes.`;
  };
  form.onchange();
}

export async function abrirCorrecao(dados, botao) {
  const projeto = estado.atual;
  const caminho = `/api/projetos/${projeto}/revisoes/${dados.id}/achados/${dados.indice}/correcao`;
  botao.disabled = true;
  try {
    const { alvo, achado, prompt, assinatura, perfis } = await api(caminho);
    if (estado.atual !== projeto || !botao.isConnected || $("#dialogo").open) return;
    abrirDialogo(`<h3>Correção isolada · PR #${alvo.numero}</h3>
      <p><code>${esc(achado.arquivo)}:${achado.linha}</code> · ${esc(alvo.sha.slice(0, 10))}</p>
      <p>${esc(achado.problema)}</p>
      <p>O Sonnet recebe o trecho abaixo e propõe uma substituição. O Orquestra aplica a mudança em uma nova pasta Git e verifica o diff. Nenhum commit ou push será feito.</p>
      <p class="dica">Primeira proposta · cerca de ${numero(Math.ceil(prompt.length / 4))} tokens de entrada</p>
      <pre class="previa">${esc(prompt)}</pre>
      ${htmlValidacao(perfis)}
      <p role="alert" class="perigo" hidden></p>
      ${rodapeDialogo("Autorizar correção")}`, async (form) => {
      try {
        const { perfil, revisar, repetir } = form.elements;
        const corpo = { assinatura, perfil: perfil.value, revisar: revisar.checked, repetir: repetir.checked };
        const item = await api(caminho, { metodo: "POST", corpo });
        return () => estado.atual === projeto && abrirExecucao(item.id);
      } catch (erro) {
        const alerta = $("[role=alert]", form);
        alerta.textContent = erro.message;
        alerta.hidden = false;
        return false;
      }
    }, configurarValidacao);
  } finally {
    botao.disabled = false;
  }
}
