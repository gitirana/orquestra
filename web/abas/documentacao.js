import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, projetoAtual } from "../nucleo/estado.js";
import { normalizar } from "../nucleo/formato.js";
import { carregarAba } from "../nucleo/navegacao.js";
import { linkExterno } from "../componentes/links.js";
import { htmlMarkdown } from "../componentes/markdown.js";

const DOCUMENTACAO_VAZIA = { grupos: [] };
const documentacaoAtual = () => estado.documentacao || DOCUMENTACAO_VAZIA;

function abrirArquivo(id, caminho) {
  return api(`/api/projetos/${id}/documentacao/arquivo?caminho=${encodeURIComponent(caminho)}`).then((d) => (estado.documentoAberto = d));
}

async function carregar(id, forcar) {
  estado.documentacao = await api(`/api/projetos/${id}/documentacao`);
  const primeiro = estado.documentacao.grupos[0]?.arquivos[0];
  const aberto = estado.documentoAberto?.caminho;
  const existe = estado.documentacao.grupos.some((g) => g.arquivos.some((a) => a.caminho === aberto));
  if (!existe) estado.documentoAberto = primeiro ? await abrirArquivo(id, primeiro.caminho) : null;
  else if (forcar) await abrirArquivo(id, aberto);
}

function arvore() {
  const termos = normalizar(estado.buscaDocumentacao).split(/\s+/).filter(Boolean);
  const aberto = estado.documentoAberto?.caminho;
  const html = documentacaoAtual().grupos
    .map((grupo) => {
      const arquivos = grupo.arquivos.filter((a) => termos.every((t) => normalizar(`${a.titulo} ${a.caminho}`).includes(t)));
      if (!arquivos.length) return "";
      return `<div class="doc-grupo">${esc(grupo.nome)} <span class="contador">${arquivos.length}</span></div>${arquivos
        .map((a) => `<button class="doc-item ${a.caminho === aberto ? "ativo" : ""}" data-acao="abrir-documento" data-caminho="${esc(a.caminho)}" title="${esc(a.caminho)}">${esc(a.titulo)}</button>`)
        .join("")}`;
    })
    .join("");
  return html || `<div class="dica">Nenhum documento encontrado</div>`;
}

function leitor() {
  const documento = estado.documentoAberto;
  if (!documento) return `<div class="vazio">Nenhum documento .md em specs/, docs/ ou na raiz do repositório</div>`;
  const repositorio = projetoAtual()?.repositorio;
  const github = repositorio ? linkExterno(`https://github.com/${repositorio}/blob/HEAD/${documento.caminho}`, "Abrir no GitHub") : "";
  return `
    <div class="doc-topo"><span>${esc(documento.caminho)}</span><span>${github} <button class="mini" data-acao="reler-documentacao">↻ Reler</button></span></div>
    <div class="markdown">${htmlMarkdown(documento.texto) || `<p class="dica">Documento vazio ou grande demais para exibir</p>`}</div>`;
}

function renderDocumentacao() {
  $("#conteudo").innerHTML = `
    <div class="doc">
      <div class="doc-arvore">
        <input type="search" data-filtro-documentacao placeholder="Buscar na documentação…" value="${esc(estado.buscaDocumentacao)}">
        <div id="arvore-doc">${arvore()}</div>
      </div>
      <div class="doc-leitor" id="leitor-doc">${leitor()}</div>
    </div>`;
}

export function aoFiltrarDocumentacao(evento) {
  const campo = evento.target.closest("[data-filtro-documentacao]");
  if (!campo) return;
  estado.buscaDocumentacao = campo.value;
  $("#arvore-doc").innerHTML = arvore();
}

export const ABA_DOCUMENTACAO = { id: "documentacao", rotulo: "Documentação", carregar, render: renderDocumentacao };

export const ACOES_DOCUMENTACAO = {
  "abrir-documento": async (d) => {
    await abrirArquivo(estado.atual, d.caminho);
    renderDocumentacao();
  },
  "reler-documentacao": () => carregarAba(true),
};
