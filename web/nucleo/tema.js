const CHAVE = "orquestra.aparencia";
const PADRAO = "obsidian";
export const TEMAS = [
  { id: "obsidian", nome: "Obsidian Studio", resumo: "Padrão dev, base silenciosa" },
  { id: "grafite", nome: "Grafite", resumo: "Escuro chapado, só o laranja chama" },
  { id: "sistema", nome: "Do sistema", resumo: "Petróleo claro ou escuro" },
  { id: "claro", nome: "Petróleo claro", resumo: "Para ambiente iluminado" },
  { id: "escuro", nome: "Petróleo escuro", resumo: "O escuro original" },
  { id: "mar-a-noite", nome: "Mar à noite", resumo: "Azul profundo com coral" },
  { id: "fosforo", nome: "Fósforo", resumo: "Quase preto, verde e âmbar" },
  { id: "musgo", nome: "Musgo", resumo: "Quente, verde com terracota" },
  { id: "ardosia", nome: "Ardósia", resumo: "Azulado, contraste macio" },
];

function lerTema() {
  try {
    const salvo = localStorage.getItem(CHAVE);
    return TEMAS.some((t) => t.id === salvo) ? salvo : PADRAO;
  } catch {
    return PADRAO;
  }
}

let atual = lerTema();

export const temaAtual = () => atual;
export const nomeDoTema = () => TEMAS.find((t) => t.id === atual).nome.toLowerCase();

export function aplicarTema() {
  document.documentElement.dataset.tema = atual;
}

export function escolherTema(id) {
  atual = id;
  aplicarTema();
  try {
    localStorage.setItem(CHAVE, atual);
  } catch {
    return;
  }
}
