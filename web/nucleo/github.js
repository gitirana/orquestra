import { api } from "./api.js";
import { estado } from "./estado.js";

export const GITHUB_VAZIO = { prs: [], issues: [], erros: [] };

export function carregarGithub(id, forcar) {
  if (estado.consultaGithub && !forcar) return estado.consultaGithub;
  if (estado.github && !forcar) return null;
  const pedido = api(`/api/projetos/${id}/github${forcar ? "?forcar=1" : ""}`)
    .catch(() => ({ ...GITHUB_VAZIO, erros: ["Não foi possível consultar o GitHub."] }))
    .then((dados) => {
      if (id !== estado.atual || estado.consultaGithub !== pedido) return;
      estado.github = dados;
      estado.consultaGithub = null;
    });
  estado.consultaGithub = pedido;
  return pedido;
}

export function abaGithubAberta() {
  return estado.aba === "issues" || estado.aba === "prs";
}
