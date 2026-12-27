# Briefing de design: Orquestra

Versão 3 · 22/12/2026 · telas, mapa do fluxo e temas aprovados pelo autor

## O app
- Tarefa principal: ver o que espera uma decisão e resolver, sabendo o que cada agente está fazendo.
- Para quem: pessoas que desenvolvem com vários agentes de IA no mesmo projeto.
- Onde e como é usado: navegador no computador, aberto ao lado do terminal durante o dia. No celular, só consulta e decisões rápidas.

## Tom
- Três palavras: preciso, calmo, vivo.
- Não pode parecer: painel de monitoramento, tabela de logs, terminal.

## Visual
- Tema padrão: Grafite, escuro. A galeria oferece também Petróleo (claro, escuro ou conforme o sistema), Mar à noite, Fósforo, Musgo e Ardósia.
- Tema novo define as mesmas variáveis, com uma cor quente para "espera você" bem distante da cor das execuções, e contraste mínimo de 4,5 para 1 nos textos.
- Fonte e pesos: Manrope 800, 700, 600 e 400, servida pelo app. Monoespaçada só para código, caminhos e registro.
- Cantos: 8 a 10 px. Nada em pílula.
- Superfícies: três níveis de tom, sem contorno. Sombra só no que flutua.
- Densidade: média. Texto de 14 px, controles de 36 px no computador e 44 px no celular.
- Tokens: `web/estilo.css`.

## Assinatura
- A pauta: uma linha por agente no tempo, com cada execução em um bloco e a passagem de vez quando a cota acaba.
- O símbolo do app é uma pauta reduzida, com uma nota em laranja.
- O mapa do fluxo: cada ação é um card, com os agentes em linhas e as ligações entre ações, como um esquema de banco de dados.

## Regras deste projeto
- A cor quente do tema (laranja no Grafite) significa "espera você": bloco na pauta, situação na lista e o botão que resolve. Na divisão de uso, os tons dela identificam o Claude.
- Agentes aparecem pelo nome do modelo ou da ferramenta (Opus, Codex), nunca pelo identificador do executor, exceto na edição do fluxo.
- Situação sempre com ícone e texto.
- Lista no meio e detalhe à direita em Agora, Issues e Pull requests. O Fluxo abre no mapa e tem a lista como segunda visão; no celular, abre na lista.
- Tudo que se faz arrastando no mapa também se faz por botão, diálogo ou teclado. Abaixo de 1100 px, o detalhe abre por cima.
- Número só com frase que explica. Tabela apenas como detalhamento.

## Em aberto
- Pauta em dias com mais de 40 execuções.
- Janela de tempo escolhida pela pessoa. Hoje são até 8 horas, ajustadas ao que rodou.

## Histórico
- v1 22/12/2026: criado.
- v2 22/12/2026: mapa do fluxo e galeria de temas.
- v3 22/12/2026: Grafite vira o tema padrão.
