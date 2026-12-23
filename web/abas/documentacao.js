import { api } from "../nucleo/api.js";
import { $, esc } from "../nucleo/dom.js";
import { estado, projetoAtual } from "../nucleo/estado.js";
import { normalizar } from "../nucleo/formato.js";
import { carregarAba } from "../nucleo/navegacao.js";
import { linkExterno } from "../componentes/links.js";
import { htmlNotas } from "../componentes/notas.js";
import { htmlMarkdown } from "../componentes/markdown.js";

const SOBRE = "sobre-o-projeto";
const DOCUMENTACAO_VAZIA = { grupos: [] };
const documentacaoAtual = () => estado.documentacao || DOCUMENTACAO_VAZIA;

function abrirArquivo(id, caminho) {
  return api(`/api/projetos/${id}/documentacao/arquivo?caminho=${encodeURIComponent(caminho)}`).then((d) => (estado.documentoAberto = d));
}

async function carregar(id, forcar) {
  estado.documentacao = await api(`/api/projetos/${id}/documentacao`);
  const aberto = estado.documentoAberto?.caminho;
  const existe = estado.documentacao.grupos.some((g) => g.arquivos.some((a) => a.caminho === aberto));
  if (!existe) estado.documentoAberto = null;
  else if (forcar) await abrirArquivo(id, aberto);
}

function arvore() {
  const termos = normalizar(estado.buscaDocumentacao).split(/\s+/).filter(Boolean);
  const aberto = estado.documentoAberto?.caminho;
  const sobre = termos.length ? "" : `<button class="doc-item ${aberto ? "" : "ativo"}" data-acao="abrir-documento" data-caminho="${SOBRE}">Sobre o projeto</button>`;
  const html = documentacaoAtual().grupos
    .map((grupo) => {
      const arquivos = grupo.arquivos.filter((a) => termos.every((t) => normalizar(`${a.titulo} ${a.caminho}`).includes(t)));
      if (!arquivos.length) return "";
      return `<h2 class="grupo">${esc(grupo.nome)} <span>${arquivos.length}</span></h2>${arquivos
        .map((a) => `<button class="doc-item ${a.caminho === aberto ? "ativo" : ""}" data-acao="abrir-documento" data-caminho="${esc(a.caminho)}" title="${esc(a.caminho)}">${esc(a.titulo)}</button>`)
        .join("")}`;
    })
    .join("");
  return sobre + (html || `<p class="dica">${termos.length ? "Nenhum documento encontrado." : "Nenhum arquivo .md em specs/, docs/ ou na raiz."}</p>`);
}

function sobreOProjeto() {
  const p = projetoAtual();
  const repositorio = p.repositorio ? [{ url: `https://github.com/${p.repositorio}`, rotulo: p.repositorio }] : [];
  const links = [...repositorio, ...p.links];
  return `
    <div class="cartao-topo"><h2>${esc(p.nome)}</h2><button data-acao="editar-projeto">Editar projeto</button></div>
    <p class="meta"><code>${esc(p.caminho)}</code></p>
    ${links.length ? `<h3>Links</h3><div class="links">${links.map((l) => linkExterno(l.url, l.rotulo)).join("")}</div>` : ""}
    ${p.ferramentas.length ? `<h3>Ferramentas</h3><p>${esc(p.ferramentas.join(", "))}</p>` : ""}
    ${htmlNotas(p.secoes) || `<h3>Notas</h3><p class="dica">Sem notas. Use Editar projeto para registrar visão, regras e próximos passos.</p>`}`;
}

function leitor() {
  const documento = estado.documentoAberto;
  if (!documento) return sobreOProjeto();
  const repositorio = projetoAtual()?.repositorio;
  const github = repositorio ? linkExterno(`https://github.com/${repositorio}/blob/HEAD/${documento.caminho}`, "Abrir no GitHub") : "";
  return `
    <div class="doc-topo"><code>${esc(documento.caminho)}</code><span>${github}<button data-acao="reler-documentacao">Reler</button></span></div>
    <div class="markdown">${htmlMarkdown(documento.texto) || `<p class="dica">Documento vazio ou grande demais para exibir</p>`}</div>`;
}

function renderDocumentacao() {
  $("#conteudo").innerHTML = `
    <div class="doc">
      <div class="doc-arvore">
        <input type="search" aria-label="Buscar na documentação" data-filtro-documentacao placeholder="Buscar na documentação" value="${esc(estado.buscaDocumentacao)}">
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

export const ABA_DOCUMENTACAO = { id: "documentacao", rotulo: "Documentação", icone: "documentacao", extra: true, carregar, render: renderDocumentacao };

export const ACOES_DOCUMENTACAO = {
  "abrir-documento": async (d) => {
    if (d.caminho === SOBRE) estado.documentoAberto = null;
    else await abrirArquivo(estado.atual, d.caminho);
    renderDocumentacao();
  },
  "reler-documentacao": () => carregarAba(true),
};
