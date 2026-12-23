const TRACOS = {
  agora: `<path d="M3 6h7M14 6h7M3 12h3M10 12h11M3 18h10M17 18h4"/>`,
  issues: `<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>`,
  prs: `<circle cx="6" cy="5" r="2.5"/><circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="M6 7.5v9M18 16.5V9a4 4 0 0 0-4-4h-3M13.5 2.5 11 5l2.5 2.5"/>`,
  lista: `<path d="M9 6h12M9 12h12M9 18h12M4 6h.01M4 12h.01M4 18h.01"/>`,
  menos: `<path d="M5 12h14"/>`,
  enquadrar: `<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>`,
  fluxo: `<rect x="3" y="4" width="7" height="6" rx="1.5"/><rect x="14" y="14" width="7" height="6" rx="1.5"/><path d="M10 7h4a3.5 3.5 0 0 1 3.5 3.5V14"/>`,
  cerebro: `<path d="M6 3h12v18l-6-4-6 4z"/>`,
  documentacao: `<path d="M6 3h8l5 5v13H6zM14 3v5h5M9.5 13h6M9.5 17h6"/>`,
  uso: `<path d="M5 20v-7M12 20V4M19 20v-11"/>`,
  agentes: `<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>`,
  geral: `<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>`,
  tema: `<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"/>`,
  mais: `<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3"/>`,
  somar: `<path d="M12 5v14M5 12h14"/>`,
  atualizar: `<path d="M20 11a8 8 0 0 0-14.3-4L3 10M3 4v6h6M4 13a8 8 0 0 0 14.3 4L21 14M21 20v-6h-6"/>`,
  externo: `<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>`,
  busca: `<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>`,
  filtro: `<path d="M4 6h16M7 12h10M10 18h4"/>`,
  abrir: `<path d="m7 10 5 5 5-5"/>`,
  subir: `<path d="M12 19V5M6 11l6-6 6 6"/>`,
  fechar: `<path d="m6 6 12 12M18 6 6 18"/>`,
  pasta: `<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>`,
  espera: `<path d="M12 3 21 12 12 21 3 12z"/><path d="M12 8.5v4M12 15.5h.01"/>`,
  duvida: `<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 16.5h.01"/>`,
  curso: `<path d="M12 3a9 9 0 1 1-9 9"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/>`,
  feito: `<circle cx="12" cy="12" r="9"/><path d="m8 12.3 2.8 2.7L16 9.5"/>`,
  parado: `<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>`,
};

export function icone(nome, tamanho = 18) {
  return `<svg class="icone" width="${tamanho}" height="${tamanho}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${TRACOS[nome] || ""}</svg>`;
}
