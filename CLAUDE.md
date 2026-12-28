# CLAUDE.md

Orquestra: painel local que gerencia projetos e orquestra agentes de IA (Claude Code, Codex, Antigravity). Autor: Tauã Gitirana.

## Regras

- Responda sempre em português do Brasil.
- Não escreva comentários no código.
- Python 3.10+ só com a biblioteca padrão (`orquestra/`, `app.py`); front em JS puro (`web/`), sem build. Não adicione dependências.
- Verificação: `python -m unittest discover tests` (pelo subagente `verificador`). Não há lint, format nem build.
- Commit e PR só quando o autor pedir. Mensagens em inglês, no imperativo, numa linha só, com os trailers que a sessão indicar.
- Antes de qualquer ação irreversível ou fora do repositório, pergunte.
- Antes de mexer num assunto, leia `.claude/gotchas/<assunto>.md` se existir. Correções do autor viram regra pela skill `aprender`.
- `.ai/` guarda saídas e logs locais e fica fora do git.

## Delegação

O Opus é o agente principal e decide sozinho, a cada pedido, se delega. As delegações externas passam pelo motor único `orquestra/motor/`, chamado pelo atalho `scripts/ia/fluxo.py` (ver a skill `delegar`).

| Tipo de pedido | Executor (em ordem) | Como |
| --- | --- | --- |
| Decisão, arquitetura, bug difícil, código que exige julgamento, pedido ambíguo | Opus (não delega) | |
| Localizar código ("onde está", "quem usa") | subagente `explorador` | Agent |
| Rodar teste | subagente `verificador` | Agent |
| Texto: commit, PR, changelog, README, notas | `redator` (Antigravity fora do fluxo por enquanto) | `fluxo.py commit`, `pr <base>`, `texto "<pedido>"` |
| Revisão do diff antes de mostrar ao autor | Codex só leitura → Sonnet só leitura | `fluxo.py revisar` |
| Ajuste pequeno e totalmente especificado (renomear, texto, aviso) | Codex → Sonnet | `fluxo.py pequena "<descrição>"` |

- Delegue só quando a tarefa couber numa instrução fechada, com critério de pronto verificável. Na dúvida, faça você.
- O autor força a escolha com "delega isso" ou "faz você". "Usa o <executor>" vira `--executor <nome>`.
- Todo resultado delegado é conferido por você (`git diff` e `verificador`) antes de chegar ao autor.
- Diga em uma linha a quem delegou e por quê, junto do resultado.
- O fallback só acontece por falta de cota; qualquer outro erro para a cadeia. O Opus nunca entra como reserva automática.
