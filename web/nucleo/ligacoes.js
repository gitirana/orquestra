import { estado, faseDoFluxo } from "./estado.js";

const SEGUINTE_PADRAO = { tarefa: ["entregar", "pr"] };

export function seguintesDe(acao) {
  const fase = faseDoFluxo(acao);
  if (!fase) return [];
  if (fase.seguinte) return fase.seguinte.filter(faseDoFluxo);
  return (SEGUINTE_PADRAO[acao] || []).filter(faseDoFluxo).slice(0, 1);
}

export function ligacoesDoFluxo() {
  const ligacoes = new Map();
  const marcar = (de, para, dados) => {
    const chave = `${de}>${para}`;
    ligacoes.set(chave, { de, para, sugere: false, exige: false, ...ligacoes.get(chave), ...dados });
  };
  for (const fase of estado.fluxo.fases) {
    fase.depende.filter(faseDoFluxo).forEach((anterior) => marcar(anterior, fase.nome, { exige: true }));
    seguintesDe(fase.nome).forEach((proxima) => marcar(fase.nome, proxima, { sugere: true }));
  }
  return [...ligacoes.values()];
}

export function chamadasDoFluxo() {
  return estado.fluxo.fases.flatMap((fase) => fase.encadeia.map((para, linha) => ({ de: fase.nome, para, linha })).filter((c) => faseDoFluxo(c.para)));
}

export function posicionar(nomes, ligacoes, tamanho) {
  const vizinhos = new Map(nomes.map((nome) => [nome, []]));
  const saidas = new Map(nomes.map((nome) => [nome, []]));
  for (const { de, para } of ligacoes) {
    saidas.get(de).push(para);
    vizinhos.get(de).push(para);
    vizinhos.get(para).push(de);
  }
  const coluna = new Map(nomes.map((nome) => [nome, 0]));
  const concluidos = [];
  const estados = new Map();
  const retornos = new Set();
  const visitar = (nome) => {
    estados.set(nome, "aberto");
    for (const proximo of saidas.get(nome)) {
      if (estados.get(proximo) === "aberto") retornos.add(`${nome}>${proximo}`);
      else if (!estados.has(proximo)) visitar(proximo);
    }
    estados.set(nome, "fechado");
    concluidos.unshift(nome);
  };
  nomes.forEach((nome) => estados.has(nome) || visitar(nome));
  for (const nome of concluidos) {
    for (const proximo of saidas.get(nome)) {
      if (!retornos.has(`${nome}>${proximo}`)) coluna.set(proximo, Math.max(coluna.get(proximo), coluna.get(nome) + 1));
    }
  }

  const posicoes = {};
  const vistos = new Set();
  const { largura, altura, vaoX, vaoY, colunas: visiveis = 4 } = tamanho;
  const prateleira = { y: 0, coluna: 0, altura: 0 };
  let colunas = visiveis;
  const soltos = nomes.filter((nome) => !vizinhos.get(nome).length);
  for (const inicio of nomes) {
    if (vistos.has(inicio) || soltos.includes(inicio)) continue;
    const grupo = [];
    const fila = [inicio];
    vistos.add(inicio);
    while (fila.length) {
      const atual = fila.shift();
      grupo.push(atual);
      vizinhos.get(atual).filter((v) => !vistos.has(v)).forEach((v) => {
        vistos.add(v);
        fila.push(v);
      });
    }
    const tamanhoDoGrupo = Math.max(...grupo.map((nome) => coluna.get(nome))) + 1;
    if (prateleira.coluna && prateleira.coluna + tamanhoDoGrupo > visiveis) Object.assign(prateleira, { y: prateleira.y + prateleira.altura + vaoY, coluna: 0, altura: 0 });
    const topos = [];
    for (const nome of nomes.filter((n) => grupo.includes(n))) {
      const c = coluna.get(nome);
      posicoes[nome] = { x: (prateleira.coluna + c) * (largura + vaoX), y: prateleira.y + (topos[c] || 0) };
      topos[c] = (topos[c] || 0) + altura(nome) + vaoY;
    }
    prateleira.altura = Math.max(prateleira.altura, ...topos.filter(Boolean));
    prateleira.coluna += tamanhoDoGrupo;
    colunas = Math.max(colunas, prateleira.coluna);
  }
  const topos = Array(colunas).fill(prateleira.altura ? prateleira.y + prateleira.altura + vaoY : 0);
  for (const nome of soltos) {
    const c = topos.indexOf(Math.min(...topos));
    posicoes[nome] = { x: c * (largura + vaoX), y: topos[c] };
    topos[c] += altura(nome) + vaoY;
  }
  return posicoes;
}
