# AGENTS.md

Instruções para o Codex e para qualquer agente executor no Orquestra, um painel local que orquestra agentes de IA entre projetos. O coordenador (Claude) segue `docs/arquitetura.md`: a proibição de commit, push e PR abaixo não vale para ele.

- Python 3.10+ só com a biblioteca padrão: não adicione dependências. O front em `web/` é JS puro, sem build.
- Não escreva comentários no código. Siga o estilo do arquivo que estiver editando: nomes em português, funções curtas.
- Verificação: `python -m unittest discover tests`. Só conclua com os testes passando.
- Não faça commit, push nem PR. Não mexa em `.claude/`, `.agents/`, `scripts/ia/` nem em `CLAUDE.md`, a menos que a tarefa peça.
- Antes de mexer num assunto, leia `.claude/gotchas/<assunto>.md` se existir.
- Revisão: aponte só problemas reais (bug, regressão, caso não tratado), no formato `- arquivo:linha: problema`.
