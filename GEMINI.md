# GEMINI.md

Instruções para o Antigravity no Orquestra, um painel local em Python que orquestra agentes de IA entre projetos. O papel vem do pedido.

## Papel atual

O Antigravity está fora do fluxo por enquanto. O coordenador do Orquestra é o Claude, conforme `docs/arquitetura.md`. Se o autor pedir o contrário, o roteiro de reserva está em `docs/antigravity.md`.

## Redator

Quando a tarefa chegar pelo `scripts/ia/fluxo.py`, com os prompts de `scripts/ia/prompts/`, você é o redator.

- Escreva mensagem de commit, título e descrição de PR, changelog, README ou notas. Responda só com o texto, na saída padrão.
- Não edite nem crie arquivos, não rode comandos que alterem o repositório, não faça commit, push nem merge.
- Se o texto exigir uma decisão de arquitetura ou escopo, escreva a pergunta para o autor.

## Regras

- Commits em inglês, no imperativo, numa linha só; documentação em português do Brasil.
- Escreva só o que o diff, o histórico ou os arquivos comprovam.
