import { api } from "../nucleo/api.js";
import { aviso } from "../nucleo/aviso.js";
import { $, $$, esc, trocar } from "../nucleo/dom.js";
import { estado } from "../nucleo/estado.js";
import { normalizar } from "../nucleo/formato.js";
import { abrirAba, carregarEstado, renderLateral, selecionar } from "../nucleo/navegacao.js";
import { abrirDialogo, rodapeDialogo } from "../componentes/dialogo.js";
import { icone } from "../componentes/icones.js";

const RECEITAS = [
  {
    id: "mvp",
    nome: "Ideia → MVP",
    resumo: "Rápido para tirar ideia do papel com verificação local.",
    nos: [
      { papel: "PLANEJADOR", titulo: "Fechar escopo", modelo: "Claude · Opus" },
      { papel: "BUILDER", titulo: "Gerar fatia", modelo: "Claude · Sonnet" },
      { papel: "QA", titulo: "Rodar testes", modelo: "Script · 0 tok" },
      { papel: "VOCÊ", titulo: "Aprovar entrega", modelo: "Decisão humana" },
    ],
  },
  {
    id: "feature",
    nome: "Feature com Revisão",
    resumo: "Engenharia completa com revisor cruzado e loop de correção.",
    nos: [
      { papel: "EXPLORADOR", titulo: "Mapear código", modelo: "Claude · Haiku" },
      { papel: "PLANEJADOR", titulo: "Plano e critérios", modelo: "Claude · Opus" },
      { papel: "BUILDER", titulo: "Implementar", modelo: "Claude · Sonnet" },
      { papel: "REVISOR", titulo: "Auditar diff", modelo: "Codex · read-only" },
      { papel: "VOCÊ", titulo: "Aprovar PR", modelo: "Decisão humana" },
    ],
  },
  {
    id: "design",
    nome: "Design / Prova Visual",
    resumo: "Regras fixas, prova visual, QA e decisão por escopo.",
    nos: [
      { papel: "REGRAS", titulo: "Conferir fixos", modelo: "Claude · Sonnet" },
      { papel: "PROVA", titulo: "Gerar vista", modelo: "Claude · Sonnet" },
      { papel: "VOCÊ", titulo: "Decidir encaixe", modelo: "Julgamento visual" },
    ],
  },
  {
    id: "livre",
    nome: "Livre",
    resumo: "Começar no mapa em branco.",
    nos: [{ papel: "VOCÊ", titulo: "Definir etapas", modelo: "Manual" }],
  },
];

const PERFIS_PADRAO = [
  { id: "interface", versao: "v1", nome: "Interface / Produto Visual", resumo: "Telas, protótipo visual, acessibilidade e prova de uso.", extensoes: ["Referências visuais", "Protótipo ou Figma", "Acessibilidade WCAG 2.2", "Provas visuais"] },
  { id: "servico", versao: "v1", nome: "Serviço / API", resumo: "Contratos de API, persistência, migrações e testes de integração.", extensoes: ["Contrato de API", "Persistência", "Migrações e rollback", "Testes de integração"] },
  { id: "biblioteca", versao: "v1", nome: "Biblioteca / Pacote", resumo: "Compatibilidade de versão, exemplo executável e distribuição.", extensoes: ["Compatibilidade de versão", "Exemplo executável", "Canal de distribuição"] },
  { id: "pesquisa", versao: "v1", nome: "Pesquisa / Ferramenta Local", resumo: "Hipóteses verificáveis e artefatos locais sem deploy obrigatório.", extensoes: ["Hipóteses verificáveis", "Artefatos reproduzíveis", "Entrega sem deploy obrigatório"] },
];

const LISTAS_FICHA = [
  ["escopo_v1", "Escopo v1 (confirmado)", "Novo requisito confirmado"],
  ["exclusoes", "Exclusões (fora da v1)", "O que fica fora desta versão"],
  ["hipoteses", "Hipóteses / Propostas técnicas", "Suposição técnica a validar"],
  ["pendencias", "Pendências", "Lacuna ou bloqueio aberto"],
];

const ROTULO_DIFF = { igual: "Igual", alterado: "Alterado", adicionado: "Adicionado", removido: "Removido" };
const MODOS_PREP = [["local", "Só local"], ["github", "Criar no GitHub"], ["vincular", "Vincular existente"]];
const BADGE_PREP = { criar: "Criar", criado: "Criado", preservar: "Preservar · colisão", bloqueado: "Bloqueado" };
const ROTULO_AUT = { pendente: "Pendente", concedida: "Autorizada", negada: "Negada" };

let busca = "";

const perfisAtivos = (lista) => (lista?.length ? lista : (estado.perfis?.length ? estado.perfis : PERFIS_PADRAO));

function formatarValorDiff(valor) {
  if (Array.isArray(valor)) return valor.length ? valor.join(" · ") : "—";
  return String(valor || "").trim() || "—";
}

function atualizarRascunhoLocal(salvo) {
  estado.rascunhos = (estado.rascunhos || []).map((x) => (x.id === salvo.id ? salvo : x));
  if (!estado.rascunhos.some((x) => x.id === salvo.id)) estado.rascunhos = [salvo, ...estado.rascunhos];
}

export function htmlProjetos(projetos, rascunhos, termo = "") {
  const q = normalizar(termo.trim());
  const listaProj = (projetos || []).filter((p) => !q || normalizar(`${p.nome} ${p.repositorio || ""} ${p.caminho || ""}`).includes(q));
  const listaRasc = (rascunhos || []).filter((r) => !q || normalizar(`${r.nome} ${r.descricao || ""}`).includes(q));

  const cartoesRasc = listaRasc.map((r) => {
    const perfil = perfisAtivos().find((p) => p.id === (r.perfil?.id || "interface")) || PERFIS_PADRAO[0];
    const abertas = r.lacunas?.total_abertas;
    return `
      <button class="proj-card" data-acao="abrir-rascunho" data-id="${esc(r.id)}">
        <div class="proj-info">
          <div class="proj-linha-topo">
            <span class="ponto-status"></span>
            <strong>${esc(r.nome)}</strong>
            <span class="selo">Rascunho sem pasta</span>
            <span class="chip-modelo">${esc(perfil.nome.split(" / ")[0])} ${esc(r.perfil?.versao || "v1")}</span>
            ${r.revisao_aprovada ? `<span class="contador-criterios feito">R${esc(r.revisao_aprovada)} · Congelada</span>` : ""}
          </div>
          <p class="dica">${esc(r.descricao || r.ficha?.objetivo || "Rascunho local pronto para planejar.")}</p>
        </div>
        <div class="proj-lado">
          <span class="selo">${esc((RECEITAS.find((x) => x.id === r.receita) || RECEITAS[0]).nome)}</span>
          ${abertas != null ? `<span class="dica">${abertas ? `${abertas} lacuna(s)` : "Entrevista completa"}</span>` : ""}
        </div>
      </button>`;
  }).join("");

  const cartoesProj = listaProj.map((p) => {
    const ativo = p.id === estado.atual;
    return `
      <button class="proj-card ${ativo ? "ativo" : ""}" data-acao="abrir-projeto-lista" data-id="${esc(p.id)}">
        <div class="proj-info">
          <div class="proj-linha-topo">
            <span class="ponto-status ${ativo ? "ativo" : ""}"></span>
            <strong>${esc(p.nome)}</strong>
            ${p.repositorio ? `<span class="selo">${esc(p.repositorio)}</span>` : `<span class="selo">Local</span>`}
          </div>
          <p class="dica"><code>${esc(p.caminho)}</code></p>
        </div>
        <span class="selo">${ativo ? "Aberto" : "Abrir"}</span>
      </button>`;
  }).join("");

  if (!cartoesRasc && !cartoesProj) {
    return `<div class="vazio">Nenhum projeto ou rascunho encontrado.<br><button data-acao="novo-rascunho">+ Nova ideia</button></div>`;
  }
  return `<div class="portfolio-lista">${cartoesRasc}${cartoesProj}</div>`;
}

function htmlPreviaFluxo(rascunho, receita) {
  const resp = rascunho.respostas || {};
  const nos = [...receita.nos];
  if (resp.revisao === "Sim, revisão cruzada" && !nos.some((n) => n.papel === "REVISOR")) {
    nos.splice(nos.length - 1, 0, { papel: "REVISOR", titulo: "Auditar diff", modelo: "Codex · read-only" });
  }
  return `
    <div class="trilha-agora" role="list" aria-label="Prévia viva do fluxo">
      ${nos.map((n, i) => `${i ? `<span class="trilha-seta" aria-hidden="true">→</span>` : ""}<div class="trilha-no" role="listitem">
        <span class="trilha-no-topo"><span class="trilha-ponto" aria-hidden="true"></span><code>${esc(n.papel)}</code></span>
        <strong>${esc(n.titulo)}</strong>
        <span class="trilha-chips"><span class="chip-modelo">${esc(n.modelo)}</span></span>
      </div>`).join("")}
    </div>`;
}

function htmlAbaEntrevista(rascunho, receita, perfis) {
  const lacunas = rascunho.lacunas || { rodada: [], total_abertas: 0, respondidas: 0, total: 0 };
  const pct = lacunas.total ? Math.round((lacunas.respondidas / lacunas.total) * 100) : 0;
  const perfilAtual = rascunho.perfil?.id || "interface";
  const perguntasHtml = lacunas.rodada?.length
    ? lacunas.rodada.map((p) => `
        <div class="lacuna-item">
          <div class="lacuna-topo">
            <strong>${esc(p.titulo)}</strong>
            <span class="dica">${p.destino === "ficha" ? "Ficha" : "Fluxo"}</span>
          </div>
          ${p.opcoes?.length ? `<div class="botoes">${p.opcoes.map((v) => `<button type="button" class="mini ${p.valor === v ? "selecionado" : ""}" data-acao="responder-lacuna" data-id="${esc(rascunho.id)}" data-destino="${esc(p.destino)}" data-chave="${esc(p.chave)}" data-valor="${esc(v)}">${esc(v)}</button>`).join("")}</div>` : ""}
          <div class="lacuna-campo">
            <input type="text" data-lacuna-input="${esc(p.chave)}" placeholder="Ou escreva sua resposta..." value="${esc(p.valor || "")}">
            <button type="button" class="mini" data-acao="salvar-lacuna" data-id="${esc(rascunho.id)}" data-destino="${esc(p.destino)}" data-chave="${esc(p.chave)}">Salvar</button>
          </div>
        </div>`).join("")
    : `<div class="vazio">Todas as lacunas iniciais foram respondidas. Você já pode revisar o escopo ou propor uma revisão.</div>`;

  return `
    <div class="duas-colunas">
      <section class="entrevista-card">
        <div class="secao-topo">
          <div class="secao-titulo-grupo">
            <h3>Entrevista por lacunas</h3>
            <span class="contador-criterios">${lacunas.respondidas}/${lacunas.total} respondidas</span>
          </div>
          <div class="progresso-trilho" aria-hidden="true"><div class="progresso-preenchido" style="width:${pct}%"></div></div>
        </div>
        <p class="dica">Até 3 perguntas abertas por rodada. Suas respostas anteriores nunca são sobrescritas.</p>
        <div class="lacunas-lista">${perguntasHtml}</div>
        <details class="detalhe-tecnico">
          <summary>Notas privadas (ficam só locais · nunca exportadas)</summary>
          <div class="campo" style="margin-top:8px">
            <textarea id="notas-privadas-plano" rows="3" placeholder="Rascunho pessoal, lembretes de orçamento ou restrições internas...">${esc(rascunho.notas_privadas || "")}</textarea>
            <div class="botoes"><button type="button" class="mini" data-acao="salvar-notas-privadas" data-id="${esc(rascunho.id)}">Salvar notas privadas</button></div>
          </div>
        </details>
      </section>
      <section class="entrevista-card">
        <h3>Prévia do fluxo (${esc(receita.nome)})</h3>
        ${htmlPreviaFluxo(rascunho, receita)}
        <h3>Perfil versionado</h3>
        <div class="perfis-grade">
          ${perfis.map((p) => `
            <button type="button" class="perfil-card ${p.id === perfilAtual ? "ativo" : ""}" data-acao="trocar-perfil-plano" data-id="${esc(rascunho.id)}" data-perfil="${esc(p.id)}">
              <div class="secao-topo"><strong>${esc(p.nome)}</strong><span class="chip-modelo">${esc(p.versao)}</span></div>
              <p class="dica">${esc(p.resumo)}</p>
              <div class="regras-chips">${(p.extensoes || []).slice(0, 3).map((e) => `<span class="chip-regra">${esc(e)}</span>`).join("")}</div>
            </button>`).join("")}
        </div>
      </section>
    </div>`;
}

function htmlAbaFicha(rascunho) {
  const f = rascunho.ficha || {};
  return `
    <div class="duas-colunas">
      <section class="entrevista-card" id="ficha-campos">
        <div class="secao-topo">
          <h3>Ficha do plano</h3>
          <button type="button" class="primario mini" data-acao="salvar-ficha" data-id="${esc(rascunho.id)}">Salvar ficha</button>
        </div>
        <label>Objetivo<textarea name="objetivo" rows="2">${esc(f.objetivo || "")}</textarea></label>
        <label>Público<input name="publico" value="${esc(f.publico || "")}"></label>
        <label>Problema<textarea name="problema" rows="2">${esc(f.problema || "")}</textarea></label>
        <label>Evidência de sucesso<input name="evidencia_sucesso" value="${esc(f.evidencia_sucesso || "")}"></label>
        <label>Restrições<input name="restricoes" value="${esc(f.restricoes || "")}"></label>
      </section>
      <section class="ficha-listas">
        ${LISTAS_FICHA.map(([chave, titulo, placeholder]) => {
          const itens = f[chave] || [];
          return `
            <div class="ficha-bloco">
              <div class="secao-topo"><strong>${esc(titulo)}</strong><span class="contador-criterios">${itens.length}</span></div>
              <ul class="lista-itens-plano">
                ${itens.map((item, idx) => `<li><span>${esc(item)}</span><button type="button" class="chip-remover" data-acao="remover-item-ficha" data-id="${esc(rascunho.id)}" data-campo="${chave}" data-indice="${idx}" aria-label="Remover item">×</button></li>`).join("") || `<li class="dica">Nenhum item ainda.</li>`}
              </ul>
              <div class="agente-adicionar">
                <input type="text" data-novo-item-ficha="${chave}" placeholder="${esc(placeholder)}">
                <button type="button" class="mini" data-acao="adicionar-item-ficha" data-id="${esc(rascunho.id)}" data-campo="${chave}">Adicionar</button>
              </div>
            </div>`;
        }).join("")}
      </section>
    </div>`;
}

function htmlAbaRevisoes(rascunho, comparacao) {
  const revisoes = rascunho.revisoes || [];
  const diffs = comparacao?.diferencas || [];
  const alteracoes = diffs.filter((d) => d.tipo !== "igual");
  const primeiraAberta = [...revisoes].reverse().find((r) => !r.congelada)?.numero;
  return `
    <div class="duas-colunas">
      <section class="entrevista-card">
        <div class="secao-topo">
          <h3>Revisões do plano</h3>
          <button type="button" class="mini" data-acao="propor-revisao" data-id="${esc(rascunho.id)}">Propor revisão</button>
        </div>
        <p class="dica">Aprovar congela a revisão para comparação. Não libera publicação nem escrita em repositório.</p>
        <div class="revisoes-lista">
          ${revisoes.length ? [...revisoes].reverse().map((r) => `
            <div class="revisao-item ${r.congelada ? "congelada" : ""}">
              <div class="secao-topo">
                <div class="secao-titulo-grupo">
                  <strong>R${esc(r.numero)}</strong>
                  <span class="contador-criterios ${r.congelada ? "feito" : ""}">${r.congelada ? "Aprovada · Congelada" : "Proposta"}</span>
                </div>
                ${r.congelada ? "" : `<button type="button" class="${r.numero === primeiraAberta ? "primario " : ""}mini" data-acao="aprovar-revisao" data-id="${esc(rascunho.id)}" data-numero="${esc(r.numero)}">Aprovar e congelar</button>`}
              </div>
              ${r.nota ? `<p class="dica">${esc(r.nota)}</p>` : ""}
            </div>`).join("") : `<div class="vazio">Nenhuma revisão proposta ainda.<br><button type="button" class="primario" data-acao="aprovar-revisao" data-id="${esc(rascunho.id)}">Criar e congelar R1</button></div>`}
        </div>
      </section>
      <section class="entrevista-card">
        <div class="secao-topo">
          <div class="secao-titulo-grupo">
            <h3>Comparação lado a lado</h3>
            ${comparacao ? `<span class="chip-modelo">${esc(comparacao.de)} → ${esc(comparacao.para)}</span>` : ""}
          </div>
          <button type="button" class="mini" data-acao="atualizar-comparacao" data-id="${esc(rascunho.id)}">Comparar</button>
        </div>
        ${revisoes.length ? `
          <div class="linha">
            <label>De<select id="comp-de">${revisoes.map((r) => `<option value="R${r.numero}" ${comparacao?.de === `R${r.numero}` ? "selected" : ""}>R${r.numero}${r.congelada ? " (congelada)" : ""}</option>`).join("")}</select></label>
            <label>Para<select id="comp-para"><option value="atual" ${!comparacao || comparacao.para === "atual" ? "selected" : ""}>Rascunho atual</option>${revisoes.map((r) => `<option value="R${r.numero}" ${comparacao?.para === `R${r.numero}` ? "selected" : ""}>R${r.numero}</option>`).join("")}</select></label>
          </div>` : ""}
        <div class="diff-tabela">
          ${alteracoes.length ? alteracoes.map((d) => `
            <div class="diff-linha ${esc(d.tipo)}">
              <div class="diff-cab"><strong>${esc(d.rotulo)}</strong><span class="diff-tag ${esc(d.tipo)}">${esc(ROTULO_DIFF[d.tipo] || d.tipo)}</span></div>
              <div class="diff-colunas">
                <div><span class="dica">Antes</span><p>${esc(formatarValorDiff(d.antes))}</p></div>
                <div><span class="dica">Depois</span><p>${esc(formatarValorDiff(d.depois))}</p></div>
              </div>
            </div>`).join("") : `<p class="dica">${comparacao ? "Nenhuma diferença entre as versões selecionadas." : "Clique em Comparar ou proponha uma revisão para ver as diferenças."}</p>`}
        </div>
      </section>
    </div>`;
}

function htmlAbaExportar(rascunho, exportacao) {
  const md = exportacao?.markdown || "Carregando prévia limpa...";
  return `
    <section class="entrevista-card">
      <div class="secao-topo">
        <div>
          <h3>Exportar revisão limpa</h3>
          <p class="dica">Notas privadas, histórico de chat, caminhos pessoais e credenciais ficam sempre de fora.</p>
        </div>
        <div class="botoes">
          <button type="button" data-acao="copiar-exportacao" data-id="${esc(rascunho.id)}">Copiar Markdown</button>
          <button type="button" class="primario" data-acao="baixar-exportacao" data-id="${esc(rascunho.id)}">Baixar JSON</button>
        </div>
      </div>
      <div class="regras-chips">
        ${(exportacao?.excluidos || ["notas_privadas", "historico_chat", "caminhos_locais", "credenciais"]).map((item) => `<span class="chip-regra">Excluído: ${esc(item)}</span>`).join("")}
      </div>
      <pre class="previa" style="max-height:360px">${esc(md)}</pre>
    </section>`;
}

function htmlAbaOrganizar(rascunho, org, extra = {}) {
  if (!org) {
    return `<section class="entrevista-card"><p class="dica">Carregando organização de marcos e tarefas...</p></section>`;
  }
  const marcos = org.marcos || [];
  const tarefas = org.tarefas || [];
  const val = org.validacao || { valido: true, ciclos: [], ordem_topologica: [], cobertura: [], descobertos: [] };
  const sinc = org.sincronizacao || {};
  const erroCiclo = extra.erroCiclo ?? estado.erroCicloPlano;
  const autorizarSinc = extra.autorizarSinc ?? estado.autorizarSincIssues;
  const resSinc = extra.resultadoSinc ?? estado.resultadoSincPlano;
  const cobLista = val.cobertura || [];
  const cobertos = cobLista.filter((c) => c.status !== "descoberto").length;
  const jaSinc = Object.keys(sinc).length > 0;
  const primarioGerar = !tarefas.length;
  const primarioSinc = Boolean(tarefas.length && !jaSinc);

  const blocosMarcos = marcos.length
    ? marcos.map((m) => {
        const doMarco = tarefas.filter((t) => t.marco_id === m.id);
        return `
          <div class="org-marco">
            <div class="secao-topo">
              <div>
                <strong>${esc(m.id)} · ${esc(m.titulo)}</strong>
                <p class="dica">${esc(m.demonstracao || "")}</p>
              </div>
              <span class="chip-regra">${esc(m.orcamento_chamadas || 2)} chamadas est.</span>
            </div>
            <div class="org-tarefas">
              ${doMarco.map((t) => {
                const regSinc = sinc[t.id];
                return `
                  <div class="org-tarefa">
                    <div class="org-tarefa-topo">
                      <div class="secao-titulo-grupo">
                        <code>${esc(t.id)}</code>
                        <strong>${esc(t.titulo)}</strong>
                        <span class="chip-papel">${esc(t.responsavel || "BUILDER")}</span>
                        ${regSinc ? `<span class="contador-criterios feito">Issue #${esc(regSinc.numero)}</span>` : ""}
                      </div>
                      <div class="org-ordem-btns">
                        <button type="button" class="mini discreto" data-acao="reordenar-tarefa" data-id="${esc(rascunho.id)}" data-tarefa="${esc(t.id)}" data-direcao="subir" aria-label="Subir ${esc(t.id)}">↑</button>
                        <button type="button" class="mini discreto" data-acao="reordenar-tarefa" data-id="${esc(rascunho.id)}" data-tarefa="${esc(t.id)}" data-direcao="descer" aria-label="Descer ${esc(t.id)}">↓</button>
                        <button type="button" class="chip-remover" data-acao="remover-tarefa-org" data-id="${esc(rascunho.id)}" data-tarefa="${esc(t.id)}" aria-label="Remover ${esc(t.id)}">×</button>
                      </div>
                    </div>
                    <div class="regras-chips">
                      ${(t.requisitos || []).map((r) => `<span class="chip-regra">${esc(r)}</span>`).join("")}
                      <span class="chip-modelo">Teste: ${esc(t.teste || "—")}</span>
                    </div>
                    <div class="org-deps">
                      <span class="dica">Depende de:</span>
                      <input type="text" data-dep-tarefa="${esc(t.id)}" value="${esc((t.depende || []).join(", "))}" placeholder="ex: T1, T2" aria-label="Dependências de ${esc(t.id)}">
                      <button type="button" class="mini" data-acao="editar-dep-tarefa" data-id="${esc(rascunho.id)}" data-tarefa="${esc(t.id)}">Aplicar</button>
                    </div>
                  </div>`;
              }).join("") || `<p class="dica">Nenhuma tarefa neste marco.</p>`}
            </div>
          </div>`;
      }).join("")
    : `<div class="vazio">Nenhum marco gerado ainda.<br><button type="button" class="${primarioGerar ? "primario" : ""}" data-acao="gerar-organizacao" data-id="${esc(rascunho.id)}">Gerar marcos e tarefas</button></div>`;

  return `
    ${erroCiclo ? `
      <div class="bloqueio-caixa" role="alert" style="margin-bottom:12px">
        <div><strong>Dependência circular bloqueada</strong><p>${esc(erroCiclo)}</p></div>
        <button type="button" class="mini" data-acao="limpar-erro-ciclo" data-id="${esc(rascunho.id)}">Entendi</button>
      </div>` : ""}
    <div class="duas-colunas">
      <section class="entrevista-card">
        <div class="secao-topo">
          <div class="secao-titulo-grupo">
            <h3>Marcos e tarefas</h3>
            <span class="contador-criterios">${tarefas.length} tarefa(s)</span>
          </div>
          ${tarefas.length ? `<button type="button" class="mini" data-acao="gerar-organizacao" data-id="${esc(rascunho.id)}" data-forcar="1">Regerar do plano</button>` : ""}
        </div>
        ${blocosMarcos}
        ${marcos.length ? `
          <div class="agente-adicionar">
            <input type="text" id="nova-tarefa-titulo" placeholder="Adicionar tarefa avulsa...">
            <button type="button" class="mini" data-acao="adicionar-tarefa-org" data-id="${esc(rascunho.id)}">Adicionar</button>
          </div>` : ""}
      </section>
      <section class="entrevista-card">
        <div class="secao-topo">
          <h3>Cobertura de requisitos v1</h3>
          <span class="contador-criterios ${cobLista.length && cobertos === cobLista.length ? "feito" : ""}">${cobertos}/${cobLista.length} cobertos</span>
        </div>
        <div class="org-cobertura">
          ${cobLista.length ? cobLista.map((c) => `
            <div class="org-req">
              <div class="secao-topo">
                <span>${esc(c.requisito)}</span>
                <span class="prep-badge ${c.status === "coberto" ? "criar" : (c.status === "adiado" ? "preservar" : "bloqueado")}">${c.status === "coberto" ? esc(c.tarefas.join(", ")) : (c.status === "adiado" ? "Adiado" : "Sem cobertura")}</span>
              </div>
              ${c.status === "descoberto" ? `
                <div class="agente-adicionar">
                  <input type="text" data-adiar-req="${esc(c.requisito)}" placeholder="Justificativa para adiar...">
                  <button type="button" class="mini" data-acao="adiar-requisito-org" data-id="${esc(rascunho.id)}" data-req="${esc(c.requisito)}">Adiar</button>
                </div>` : (c.justificativa ? `<p class="dica">Justificativa: ${esc(c.justificativa)}</p>` : "")}
            </div>`).join("") : `<p class="dica">Adicione requisitos em Ficha & Escopo para acompanhar a cobertura.</p>`}
        </div>
        <div class="secao-topo">
          <h3>Simulação do plano</h3>
          <button type="button" class="mini" data-acao="simular-organizacao" data-id="${esc(rascunho.id)}">Simular plano</button>
        </div>
        <div class="regras-chips">
          <span class="chip-regra">0 chamadas de IA</span>
          ${(val.ordem_topologica || []).length ? `<span class="chip-modelo">${esc(val.ordem_topologica.join(" → "))}</span>` : `<span class="dica">Sem ordem calculada</span>`}
        </div>
        <div class="prep-politica">
          <strong>Sincronização opcional de issues</strong>
          <label class="check">
            <input type="checkbox" data-acao="alternar-autorizar-sinc" ${autorizarSinc ? "checked" : ""}>
            <span>Autorizar criação/atualização na fila de issues (sem duplicatas)</span>
          </label>
          <div class="botoes">
            <button type="button" class="${primarioSinc ? "primario " : ""}mini" data-acao="sincronizar-organizacao" data-id="${esc(rascunho.id)}" ${autorizarSinc && val.valido && tarefas.length ? "" : "disabled"}>Sincronizar issues</button>
          </div>
          ${resSinc ? `<p class="dica">Última sincronização: ${resSinc.criadas} criada(s) · ${resSinc.atualizadas} atualizada(s) · ${resSinc.existentes} existente(s) · ${resSinc.duplicatas} duplicata(s).</p>` : ""}
        </div>
      </section>
    </div>`;
}

function htmlAbaPreparar(rascunho, prep) {
  if (!prep) {
    return `<section class="entrevista-card"><p class="dica">Carregando prévia de preparação...</p></section>`;
  }
  const aut = prep.autorizacoes || {};
  const remoto = prep.remoto || {};
  const pendenteRec = remoto.status === "pendente_reconciliacao";
  const ops = prep.operacoes || [];
  return `
    <div class="duas-colunas">
      <section class="entrevista-card" id="prep-form">
        <div class="secao-topo">
          <h3>Destino e política</h3>
          <span class="chip-modelo">${esc(prep.resumo?.efeitos_remotos || "Só local")}</span>
        </div>
        <div class="prep-modos">
          ${MODOS_PREP.map(([id, rotulo]) => {
            const desab = id === "github" && !prep.pedir_remoto;
            return `<button type="button" class="opcao prep-modo" data-acao="modo-preparacao" data-id="${esc(rascunho.id)}" data-modo="${id}" aria-pressed="${prep.modo === id}" ${desab ? "disabled" : ""}>${rotulo}</button>`;
          }).join("")}
        </div>
        <div class="linha">
          <label>Pasta local<input name="caminho" value="${esc(prep.caminho || "")}" placeholder="/caminho/do/projeto/${esc(prep.repositorio || "app")}"></label>
          <label>Branch<input name="branch" value="${esc(prep.branch || "main")}"></label>
        </div>
        ${prep.modo !== "local" ? `
          <div class="linha-3">
            <label>Conta / Org<input name="conta" value="${esc(prep.conta || "")}" placeholder="seu-usuario"></label>
            <label>Repositório<input name="repositorio" value="${esc(prep.repositorio || "")}"></label>
            <label>Visibilidade
              <select name="visibilidade">
                <option value="privado" ${prep.visibilidade === "privado" ? "selected" : ""}>Privado (padrão)</option>
                <option value="publico" ${prep.visibilidade === "publico" ? "selected" : ""}>Público</option>
              </select>
            </label>
          </div>` : ""}
        <div class="botoes">
          <button type="button" class="${!pendenteRec && !prep.caminho ? "primario " : ""}mini" data-acao="salvar-preparacao" data-id="${esc(rascunho.id)}">Salvar destino e atualizar prévia</button>
        </div>
        <div class="prep-politica">
          <div class="regras-chips">
            <span class="chip-regra">Leitura / simulação: automática</span>
            <span class="chip-regra">Merge automático: bloqueado</span>
          </div>
          <div class="prep-linha-aut">
            <div><strong>Escrita local</strong><span class="dica"> (${esc(ROTULO_AUT[aut.escrita_local] || "Pendente")})</span></div>
            <div class="botoes">
              <button type="button" class="mini ${aut.escrita_local === "concedida" ? "selecionado" : ""}" data-acao="autorizar-preparacao" data-id="${esc(rascunho.id)}" data-escopo="escrita_local" data-decisao="concedida">Autorizar</button>
              <button type="button" class="discreto mini" data-acao="autorizar-preparacao" data-id="${esc(rascunho.id)}" data-escopo="escrita_local" data-decisao="negada">Negar</button>
            </div>
          </div>
          <div class="prep-linha-aut">
            <div><strong>Criar remoto no GitHub</strong><span class="dica"> (${esc(ROTULO_AUT[aut.criar_remoto] || "Pendente")})</span></div>
            <div class="botoes">
              <button type="button" class="mini ${aut.criar_remoto === "concedida" ? "selecionado" : ""}" data-acao="autorizar-preparacao" data-id="${esc(rascunho.id)}" data-escopo="criar_remoto" data-decisao="concedida">Autorizar remoto</button>
              <button type="button" class="discreto mini" data-acao="autorizar-preparacao" data-id="${esc(rascunho.id)}" data-escopo="criar_remoto" data-decisao="negada">Negar e seguir só local</button>
            </div>
          </div>
          ${!prep.pedir_remoto ? `<p class="dica">Criação remota negada: o plano segue só local sem pedir novamente.</p>` : ""}
        </div>
      </section>
      <section class="entrevista-card">
        <div class="secao-topo">
          <div class="secao-titulo-grupo">
            <h3>Prévia de arquivos</h3>
            <span class="contador-criterios">${prep.resumo?.criar || 0} a criar</span>
            ${prep.resumo?.criados ? `<span class="contador-criterios">${prep.resumo.criados} criado(s)</span>` : ""}
            <span class="contador-criterios">${prep.resumo?.preservar || 0} preservado(s)</span>
          </div>
          <span class="chip-regra">${esc(prep.resumo?.custos || "0 chamadas de IA")}</span>
        </div>
        <ul class="prep-arquivos">
          ${(prep.arquivos || []).map((a) => `
            <li class="prep-arquivo">
              <div><code>${esc(a.caminho)}</code><p class="dica">${esc(a.motivo)}</p></div>
              <span class="prep-badge ${esc(a.acao)}">${esc(BADGE_PREP[a.acao] || a.acao)}</span>
            </li>`).join("")}
        </ul>
        ${pendenteRec ? `
          <div class="bloqueio-caixa" role="status">
            <div><strong>Criação remota pendente de reconciliação</strong><p>Dono esperado: ${esc(remoto.dono)} · repo: ${esc(remoto.repositorio)}</p></div>
            <button type="button" class="primario mini" data-acao="reconciliar-preparacao" data-id="${esc(rascunho.id)}">Reconciliar dono e ID</button>
          </div>` : (remoto.status === "criado" ? `<div class="regras-chips"><span class="contador-criterios feito">Remoto confirmado: ${esc(remoto.dono)}/${esc(remoto.repositorio)} (${esc(remoto.id_remoto)})</span></div>` : "")}
        <div class="decisao-acoes">
          <div class="botoes">
            <button type="button" class="mini" data-acao="executar-preparacao-local" data-id="${esc(rascunho.id)}" data-simular="1">Simular preparação</button>
            <button type="button" class="mini" data-acao="executar-preparacao-local" data-id="${esc(rascunho.id)}" ${aut.escrita_local === "concedida" ? "" : "disabled"}>Gerar arquivos faltantes</button>
            ${prep.modo === "github" && prep.pedir_remoto ? `
              <button type="button" class="mini" data-acao="executar-preparacao-remoto" data-id="${esc(rascunho.id)}" ${aut.criar_remoto === "concedida" && !pendenteRec ? "" : "disabled"}>Preparar remoto</button>
              <button type="button" class="discreto mini" data-acao="executar-preparacao-remoto" data-id="${esc(rascunho.id)}" data-timeout="1" ${aut.criar_remoto === "concedida" && !pendenteRec ? "" : "disabled"}>Simular timeout</button>` : ""}
          </div>
          <button type="button" class="${!pendenteRec && prep.caminho ? "primario " : ""}mini" data-acao="vincular-preparacao" data-id="${esc(rascunho.id)}" ${!prep.caminho || (prep.modo === "github" && pendenteRec) ? "disabled" : ""}>Vincular projeto</button>
        </div>
        <details class="detalhe-tecnico">
          <summary>Registro idempotente de operações (${ops.length})</summary>
          ${ops.length ? `<ul class="lista-itens-plano" style="margin-top:8px">${[...ops].reverse().map((o) => `<li><code>${esc(o.tipo)} · ${esc(o.status)}</code><span class="dica">${esc(o.request_id)}</span></li>`).join("")}</ul>` : `<p class="dica" style="margin-top:8px">Nenhuma operação registrada ainda.</p>`}
        </details>
      </section>
    </div>`;
}

export function htmlPlanejador(rascunho, opcoes = {}) {
  const receita = RECEITAS.find((r) => r.id === rascunho.receita) || RECEITAS[0];
  const perfis = perfisAtivos(opcoes.perfis);
  const aba = opcoes.aba || estado.abaPlanejador || "entrevista";
  const perfilInfo = perfis.find((p) => p.id === (rascunho.perfil?.id || "interface")) || perfis[0];
  const btnAba = (id, rotulo) => `<button type="button" class="opcao" data-acao="aba-planejador" data-aba="${id}" data-id="${esc(rascunho.id)}" aria-pressed="${aba === id}">${rotulo}</button>`;
  let conteudo = "";
  if (aba === "ficha") conteudo = htmlAbaFicha(rascunho);
  else if (aba === "revisoes") conteudo = htmlAbaRevisoes(rascunho, opcoes.comparacao ?? estado.comparacaoPlano);
  else if (aba === "organizar") conteudo = htmlAbaOrganizar(rascunho, opcoes.organizacao ?? estado.organizacaoPlano, opcoes);
  else if (aba === "preparar") conteudo = htmlAbaPreparar(rascunho, opcoes.preparacao ?? estado.preparacaoPlano);
  else if (aba === "exportar") conteudo = htmlAbaExportar(rascunho, opcoes.exportacao ?? estado.exportacaoPlano);
  else conteudo = htmlAbaEntrevista(rascunho, receita, perfis);

  return `
    <div class="planejador-topo">
      <div>
        <button type="button" class="discreto mini" data-acao="voltar-projetos">← Todos os projetos</button>
        <h2>${esc(rascunho.nome)}</h2>
        <div class="detalhe-chips" style="margin-top:6px">
          <span class="chip-papel">${esc(perfilInfo.nome)} ${esc(rascunho.perfil?.versao || "v1")}</span>
          <span class="chip-modelo">${esc(receita.nome)}</span>
          ${rascunho.revisao_aprovada ? `<span class="contador-criterios feito">R${esc(rascunho.revisao_aprovada)} · Congelada (sem publicação)</span>` : `<span class="chip-regra">Rascunho local sem Git</span>`}
        </div>
      </div>
      <div class="botoes">
        <button type="button" data-acao="propor-revisao" data-id="${esc(rascunho.id)}">Propor revisão</button>
        ${aba !== "preparar" ? `<button type="button" data-acao="vincular-rascunho" data-id="${esc(rascunho.id)}">Vincular a uma pasta</button>` : ""}
        <button type="button" class="discreto perigo" data-acao="excluir-rascunho" data-id="${esc(rascunho.id)}">Excluir</button>
      </div>
    </div>
    <div class="planejador-abas">
      ${btnAba("entrevista", "Entrevista")}
      ${btnAba("ficha", "Ficha & Escopo")}
      ${btnAba("revisoes", `Revisões (${(rascunho.revisoes || []).length})`)}
      ${btnAba("organizar", "Organizar")}
      ${btnAba("preparar", "Preparar")}
      ${btnAba("exportar", "Exportar")}
    </div>
    ${conteudo}`;
}

function carregar() {
  return Promise.all([
    api("/api/planos").then((lista) => { estado.rascunhos = lista; }),
    api("/api/planos/perfis").then((lista) => { estado.perfis = lista; }).catch(() => {}),
  ]);
}

export function renderProjetos() {
  const alvo = $("#conteudo");
  if (!alvo) return;
  const aberto = estado.rascunhoAberto && (estado.rascunhos || []).find((r) => r.id === estado.rascunhoAberto);
  if (aberto) {
    trocar(alvo, htmlPlanejador(aberto));
    return;
  }
  trocar(alvo, `
    <div class="central-barra">
      <label class="busca" style="max-width:340px">${icone("busca", 16)}<input type="search" id="busca-projetos" aria-label="Buscar projetos" placeholder="Buscar projeto ou rascunho" value="${esc(busca)}"></label>
      <div class="botoes">
        <button data-acao="importar-plano">Importar plano</button>
        <button data-acao="novo-projeto">Importar pasta</button>
        <button class="primario" data-acao="novo-rascunho">+ Nova ideia</button>
      </div>
    </div>
    <div id="lista-portfolio">${htmlProjetos(estado.projetos, estado.rascunhos, busca)}</div>`);
}

function abrirNovoRascunho() {
  const perfis = perfisAtivos();
  abrirDialogo(`
    <h3>Nova ideia (sem pasta obrigatória)</h3>
    <label>Nome do projeto<input name="nome" required placeholder="Ex.: Monitor de Custos"></label>
    <label>O que você quer construir?<textarea name="descricao" rows="3" placeholder="Objetivo, público e restrições..."></textarea></label>
    <div class="linha">
      <label>Perfil versionado
        <select name="perfil">${perfis.map((p) => `<option value="${p.id}">${esc(p.nome)} (${esc(p.versao)})</option>`).join("")}</select>
      </label>
      <label>Receita inicial
        <select name="receita">${RECEITAS.map((r) => `<option value="${r.id}">${esc(r.nome)}</option>`).join("")}</select>
      </label>
    </div>
    <p class="dica">Salvo localmente sem exigir pasta nem rodar Git.</p>
    ${rodapeDialogo("Criar rascunho")}`,
    async (form) => {
      const salvo = await api("/api/planos", {
        metodo: "POST",
        corpo: { nome: form.elements.nome.value, descricao: form.elements.descricao.value, perfil: form.elements.perfil.value, receita: form.elements.receita.value, destino: "rascunho" },
      });
      atualizarRascunhoLocal(salvo);
      estado.rascunhoAberto = salvo.id;
      estado.abaPlanejador = "entrevista";
      return () => {
        abrirAba("projetos");
        aviso("Rascunho criado sem pasta.");
      };
    },
  );
}

function abrirImportarPlano() {
  abrirDialogo(`
    <h3>Importar plano ou auditar pasta</h3>
    <p class="dica">Importe texto/JSON sem pasta, ou audite uma pasta existente em modo somente leitura sem alterar nenhum arquivo.</p>
    <div class="botoes">
      <button type="button" class="opcao" data-acao="modo-importar" data-modo="texto" aria-pressed="true">Colar texto / JSON</button>
      <button type="button" class="opcao" data-acao="modo-importar" data-modo="pasta" aria-pressed="false">Auditar pasta (somente leitura)</button>
    </div>
    <input type="hidden" name="modo" value="texto">
    <div id="importar-bloco-texto" class="campo">
      <label>Nome (opcional para Markdown/JSON)<input name="nome" placeholder="Ex.: Novo Painel"></label>
      <label>Conteúdo do plano<textarea name="conteudo" rows="7" placeholder="# Meu Projeto&#10;- Requisito 1&#10;- Requisito 2"></textarea></label>
    </div>
    <div id="importar-bloco-pasta" class="campo" hidden>
      <label>Caminho da pasta local<input name="caminho" placeholder="/caminho/do/projeto/..."></label>
      <div class="botoes"><button type="button" data-acao="executar-auditoria-pasta">Auditar sem gravar</button></div>
      <div id="resultado-auditoria-pasta"></div>
    </div>
    ${rodapeDialogo("Importar como rascunho")}`,
    async (form) => {
      const modo = form.elements.modo.value;
      if (modo === "pasta") {
        const res = await api("/api/planos/importar", {
          metodo: "POST",
          corpo: { modo: "pasta", caminho: form.elements.caminho.value, salvar_rascunho: true },
        });
        atualizarRascunhoLocal(res.rascunho);
        estado.rascunhoAberto = res.rascunho.id;
        estado.abaPlanejador = "ficha";
        return () => {
          abrirAba("projetos");
          aviso("Pasta auditada sem modificações e importada como rascunho.");
        };
      }
      const salvo = await api("/api/planos/importar", {
        metodo: "POST",
        corpo: { modo: "texto", nome: form.elements.nome.value, conteudo: form.elements.conteudo.value },
      });
      atualizarRascunhoLocal(salvo);
      estado.rascunhoAberto = salvo.id;
      estado.abaPlanejador = "entrevista";
      return () => {
        abrirAba("projetos");
        aviso("Plano importado como rascunho local.");
      };
    },
  );
}

function abrirVincular(id) {
  const r = (estado.rascunhos || []).find((x) => x.id === id);
  if (!r) return;
  abrirDialogo(`
    <h3>Vincular “${esc(r.nome)}” a uma pasta</h3>
    <label>Pasta local<input name="caminho" required placeholder="/caminho/do/projeto/..."></label>
    <label>Repositório GitHub (opcional)<input name="repositorio" placeholder="dono/repo"></label>
    <p class="dica">O identificador <code>${esc(r.id)}</code> e o histórico do rascunho são preservados.</p>
    ${rodapeDialogo("Vincular")}`,
    async (form) => {
      const projeto = await api(`/api/planos/${id}/vincular`, {
        metodo: "POST",
        corpo: { nome: r.nome, caminho: form.elements.caminho.value, repositorio: form.elements.repositorio.value },
      });
      estado.rascunhoAberto = null;
      await carregarEstado();
      return () => selecionar(projeto.id);
    },
  );
}

async function salvarParcial(id, corpo) {
  const salvo = await api("/api/planos", { metodo: "POST", corpo: { id, ...corpo } });
  atualizarRascunhoLocal(salvo);
  renderProjetos();
  return salvo;
}

async function carregarDadosAba(id, aba) {
  if (aba === "revisoes") {
    estado.comparacaoPlano = await api(`/api/planos/${id}/comparar?de=ultima_aprovada&para=atual`).catch(() => null);
  } else if (aba === "organizar") {
    estado.organizacaoPlano = await api(`/api/planos/${id}/organizacao`).catch(() => null);
  } else if (aba === "preparar") {
    estado.preparacaoPlano = await api(`/api/planos/${id}/preparacao`).catch(() => null);
  } else if (aba === "exportar") {
    estado.exportacaoPlano = await api(`/api/planos/${id}/exportar`).catch(() => null);
  }
  renderProjetos();
}

function dadosPrepFormulario() {
  const raiz = $("#prep-form");
  if (!raiz) return {};
  const corpo = {};
  for (const campo of ["caminho", "branch", "conta", "repositorio", "visibilidade"]) {
    const el = $(`[name="${campo}"]`, raiz);
    if (el) corpo[campo] = el.value;
  }
  return corpo;
}

export function aoFiltrarProjetos(evento) {
  if (evento.target.id !== "busca-projetos" || evento.isComposing) return;
  busca = evento.target.value;
  const lista = $("#lista-portfolio");
  if (lista) trocar(lista, htmlProjetos(estado.projetos, estado.rascunhos, busca));
}

export const ABA_PROJETOS = { id: "projetos", rotulo: "Projetos", icone: "pasta", carregar, render: renderProjetos };

export const ACOES_PROJETOS = {
  "novo-rascunho": () => abrirNovoRascunho(),
  "importar-plano": () => abrirImportarPlano(),
  "modo-importar": (d) => {
    const form = $("#formulario");
    if (!form) return;
    form.elements.modo.value = d.modo;
    $$("[data-acao='modo-importar']", form).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.modo === d.modo)));
    $("#importar-bloco-texto", form).hidden = d.modo !== "texto";
    $("#importar-bloco-pasta", form).hidden = d.modo !== "pasta";
  },
  "executar-auditoria-pasta": async () => {
    const form = $("#formulario");
    const caminho = form?.elements?.caminho?.value;
    const alvo = $("#resultado-auditoria-pasta", form);
    if (!alvo) return;
    const { auditoria } = await api("/api/planos/importar", { metodo: "POST", corpo: { modo: "pasta", caminho, salvar_rascunho: false } });
    alvo.innerHTML = `
      <div class="auditoria-pasta">
        <strong>${esc(auditoria.nome_sugerido)}</strong>
        <p class="dica">${auditoria.arquivos_encontrados.length} arquivo(s) lido(s) · ${auditoria.alteracoes_locais.length} alteração(ões) local(is) · somente leitura</p>
        ${auditoria.alteracoes_locais.length ? `<ul class="lista-itens-plano">${auditoria.alteracoes_locais.slice(0, 5).map((l) => `<li><code>${esc(l)}</code></li>`).join("")}</ul>` : ""}
      </div>`;
  },
  "abrir-rascunho": (d) => {
    estado.rascunhoAberto = d.id;
    estado.abaPlanejador = "entrevista";
    estado.comparacaoPlano = null;
    estado.exportacaoPlano = null;
    estado.preparacaoPlano = null;
    estado.organizacaoPlano = null;
    estado.erroCicloPlano = null;
    estado.resultadoSincPlano = null;
    renderProjetos();
  },
  "aba-planejador": (d) => {
    estado.abaPlanejador = d.aba;
    renderProjetos();
    return carregarDadosAba(d.id, d.aba);
  },
  "voltar-projetos": () => { estado.rascunhoAberto = null; renderProjetos(); },
  "abrir-projeto-lista": (d) => { estado.rascunhoAberto = null; estado.aba = "central"; return selecionar(d.id); },
  "vincular-rascunho": (d) => abrirVincular(d.id),
  "excluir-rascunho": async (d) => {
    await api(`/api/planos/${d.id}`, { metodo: "DELETE" });
    estado.rascunhos = (estado.rascunhos || []).filter((r) => r.id !== d.id);
    estado.rascunhoAberto = null;
    renderLateral();
    renderProjetos();
    aviso("Rascunho removido.");
  },
  "responder-plano": (d) => salvarParcial(d.id, { respostas: { [d.chave]: d.valor } }),
  "responder-lacuna": (d) => salvarParcial(d.id, d.destino === "ficha" ? { ficha: { [d.chave]: d.valor } } : { respostas: { [d.chave]: d.valor } }),
  "salvar-lacuna": (d) => {
    const campo = $(`[data-lacuna-input="${CSS.escape(d.chave)}"]`);
    const valor = campo?.value?.trim();
    if (!valor) return;
    return salvarParcial(d.id, d.destino === "ficha" ? { ficha: { [d.chave]: valor } } : { respostas: { [d.chave]: valor } });
  },
  "trocar-perfil-plano": (d) => salvarParcial(d.id, { perfil: d.perfil }),
  "salvar-notas-privadas": async (d) => {
    await salvarParcial(d.id, { notas_privadas: $("#notas-privadas-plano")?.value || "" });
    aviso("Notas privadas salvas localmente.");
  },
  "salvar-ficha": async (d) => {
    const raiz = $("#ficha-campos");
    if (!raiz) return;
    const ficha = {};
    for (const campo of ["objetivo", "publico", "problema", "evidencia_sucesso", "restricoes"]) {
      ficha[campo] = $(`[name="${campo}"]`, raiz)?.value || "";
    }
    await salvarParcial(d.id, { ficha });
    aviso("Ficha salva.");
  },
  "adicionar-item-ficha": (d) => {
    const r = (estado.rascunhos || []).find((x) => x.id === d.id);
    const campo = $(`[data-novo-item-ficha="${CSS.escape(d.campo)}"]`);
    const valor = campo?.value?.trim();
    if (!r || !valor) return;
    const lista = [...(r.ficha?.[d.campo] || []), valor];
    return salvarParcial(d.id, { ficha: { [d.campo]: lista } });
  },
  "remover-item-ficha": (d) => {
    const r = (estado.rascunhos || []).find((x) => x.id === d.id);
    if (!r) return;
    const lista = (r.ficha?.[d.campo] || []).filter((_, i) => i !== Number(d.indice));
    return salvarParcial(d.id, { ficha: { [d.campo]: lista } });
  },
  "propor-revisao": async (d) => {
    const salvo = await api(`/api/planos/${d.id}/revisoes`, { metodo: "POST", corpo: {} });
    atualizarRascunhoLocal(salvo);
    estado.abaPlanejador = "revisoes";
    await carregarDadosAba(d.id, "revisoes");
    aviso("Nova revisão proposta.");
  },
  "aprovar-revisao": async (d) => {
    const corpo = d.numero ? { numero: Number(d.numero) } : {};
    const salvo = await api(`/api/planos/${d.id}/aprovar`, { metodo: "POST", corpo });
    atualizarRascunhoLocal(salvo);
    await carregarDadosAba(d.id, "revisoes");
    aviso("Revisão aprovada e congelada.");
  },
  "atualizar-comparacao": async (d) => {
    const de = $("#comp-de")?.value || "ultima_aprovada";
    const para = $("#comp-para")?.value || "atual";
    estado.comparacaoPlano = await api(`/api/planos/${d.id}/comparar?de=${encodeURIComponent(de)}&para=${encodeURIComponent(para)}`);
    renderProjetos();
  },
  "copiar-exportacao": async (d) => {
    const exp = estado.exportacaoPlano || await api(`/api/planos/${d.id}/exportar`);
    estado.exportacaoPlano = exp;
    await navigator.clipboard?.writeText(exp.markdown);
    aviso("Markdown limpo copiado.");
  },
  "baixar-exportacao": async (d) => {
    const exp = estado.exportacaoPlano || await api(`/api/planos/${d.id}/exportar`);
    estado.exportacaoPlano = exp;
    const blob = new Blob([JSON.stringify(exp.json, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `plano-${d.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  },
  "salvar-preparacao": async (d) => {
    estado.preparacaoPlano = await api(`/api/planos/${d.id}/preparacao`, { metodo: "PUT", corpo: dadosPrepFormulario() });
    renderProjetos();
    aviso("Destino e prévia atualizados.");
  },
  "modo-preparacao": async (d) => {
    estado.preparacaoPlano = await api(`/api/planos/${d.id}/preparacao`, { metodo: "PUT", corpo: { ...dadosPrepFormulario(), modo: d.modo } });
    renderProjetos();
  },
  "autorizar-preparacao": async (d) => {
    await api(`/api/planos/${d.id}/preparacao`, { metodo: "PUT", corpo: dadosPrepFormulario() }).catch(() => {});
    estado.preparacaoPlano = await api(`/api/planos/${d.id}/preparacao/autorizar`, { metodo: "POST", corpo: { escopo: d.escopo, decisao: d.decisao } });
    renderProjetos();
  },
  "executar-preparacao-local": async (d) => {
    const corpo = { ...dadosPrepFormulario(), simular: Boolean(d.simular) };
    const res = await api(`/api/planos/${d.id}/preparacao/local`, { metodo: "POST", corpo });
    estado.preparacaoPlano = res.previa;
    renderProjetos();
    aviso(res.status === "simulada" ? `Simulação: ${res.criados.length} a criar, ${res.preservados.length} preservado(s).` : `Preparação concluída: ${res.criados.length} criado(s), ${res.preservados.length} preservado(s).`);
  },
  "executar-preparacao-remoto": async (d) => {
    await api(`/api/planos/${d.id}/preparacao`, { metodo: "PUT", corpo: dadosPrepFormulario() }).catch(() => {});
    const res = await api(`/api/planos/${d.id}/preparacao/remoto`, { metodo: "POST", corpo: { simular_timeout: Boolean(d.timeout) } });
    estado.preparacaoPlano = res.previa;
    renderProjetos();
    aviso(res.status === "pendente_reconciliacao" ? "Timeout remoto: reconcilie dono e ID antes de continuar." : "Remoto preparado.");
  },
  "reconciliar-preparacao": async (d) => {
    estado.preparacaoPlano = await api(`/api/planos/${d.id}/preparacao/reconciliar`, { metodo: "POST", corpo: {} });
    renderProjetos();
    aviso("Repositório remoto reconciliado sem duplicação.");
  },
  "vincular-preparacao": async (d) => {
    await api(`/api/planos/${d.id}/preparacao`, { metodo: "PUT", corpo: dadosPrepFormulario() }).catch(() => {});
    const projeto = await api(`/api/planos/${d.id}/preparacao/vincular`, { metodo: "POST", corpo: {} });
    estado.rascunhoAberto = null;
    estado.preparacaoPlano = null;
    await carregarEstado();
    return selecionar(projeto.id);
  },
  "gerar-organizacao": async (d) => {
    estado.erroCicloPlano = null;
    estado.organizacaoPlano = await api(`/api/planos/${d.id}/organizacao/gerar`, { metodo: "POST", corpo: { forcar: Boolean(d.forcar) } });
    renderProjetos();
    aviso("Marcos e tarefas gerados.");
  },
  "reordenar-tarefa": async (d) => {
    estado.erroCicloPlano = null;
    estado.organizacaoPlano = await api(`/api/planos/${d.id}/organizacao`, { metodo: "PUT", corpo: { operacao: "reordenar_tarefa", tarefa_id: d.tarefa, direcao: d.direcao } });
    renderProjetos();
  },
  "editar-dep-tarefa": async (d) => {
    const campo = $(`[data-dep-tarefa="${CSS.escape(d.tarefa)}"]`);
    if (!campo) return;
    try {
      estado.erroCicloPlano = null;
      estado.organizacaoPlano = await api(`/api/planos/${d.id}/organizacao`, { metodo: "PUT", corpo: { operacao: "editar_dependencias", tarefa_id: d.tarefa, depende: campo.value } });
      renderProjetos();
      aviso(`Dependências de ${d.tarefa} atualizadas.`);
    } catch (erro) {
      estado.erroCicloPlano = erro.message;
      renderProjetos();
    }
  },
  "limpar-erro-ciclo": () => {
    estado.erroCicloPlano = null;
    renderProjetos();
  },
  "adicionar-tarefa-org": async (d) => {
    const campo = $("#nova-tarefa-titulo");
    const titulo = campo?.value?.trim();
    if (!titulo) return;
    estado.erroCicloPlano = null;
    estado.organizacaoPlano = await api(`/api/planos/${d.id}/organizacao`, { metodo: "PUT", corpo: { operacao: "adicionar_tarefa", tarefa: { titulo } } });
    renderProjetos();
  },
  "remover-tarefa-org": async (d) => {
    estado.erroCicloPlano = null;
    estado.organizacaoPlano = await api(`/api/planos/${d.id}/organizacao`, { metodo: "PUT", corpo: { operacao: "remover_tarefa", tarefa_id: d.tarefa } });
    renderProjetos();
  },
  "adiar-requisito-org": async (d) => {
    const campo = $(`[data-adiar-req="${CSS.escape(d.req)}"]`);
    const justificativa = campo?.value?.trim();
    if (!justificativa) return;
    estado.organizacaoPlano = await api(`/api/planos/${d.id}/organizacao`, { metodo: "PUT", corpo: { operacao: "adiar_requisito", requisito: d.req, justificativa } });
    renderProjetos();
  },
  "simular-organizacao": async (d) => {
    const sim = await api(`/api/planos/${d.id}/organizacao/simular`, { metodo: "POST", corpo: {} });
    aviso(`Simulação (0 IA): ${sim.ordem_topologica.join(" → ") || "sem tarefas"}`);
  },
  "alternar-autorizar-sinc": (_, el) => {
    estado.autorizarSincIssues = Boolean(el?.checked);
    renderProjetos();
  },
  "sincronizar-organizacao": async (d) => {
    const res = await api(`/api/planos/${d.id}/organizacao/sincronizar`, { metodo: "POST", corpo: { autorizado: estado.autorizarSincIssues, destino: "local" } });
    estado.resultadoSincPlano = res;
    estado.organizacaoPlano = res.organizacao;
    renderProjetos();
    aviso(`Issues: ${res.criadas} criada(s), ${res.existentes} existente(s), 0 duplicatas.`);
  },
};
