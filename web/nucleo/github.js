import { api } from "./api.js";
import { estado } from "./estado.js";

export const GITHUB_VAZIO = { prs: [], issues: [], erros: [] };

export function carregarGithub(id, forcar) {
  if (estado.github && !forcar) return null;
  return api(`/api/projetos/${id}/github${forcar ? "?forcar=1" : ""}`).then((g) => { if (id === estado.atual) estado.github = g; });
}

export function abaGithubAberta() {
  return estado.aba === "issues" || estado.aba === "prs";
}
