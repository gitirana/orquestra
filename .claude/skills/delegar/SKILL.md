---
name: delegar
description: Delega uma tarefa simples do Orquestra a um executor mais barato (Antigravity, Codex, Haiku, Sonnet) pelo motor único (atalho scripts/ia/fluxo.py), com fallback por cota e registro em .ai/logs/fluxo.jsonl. Use quando o pedido for texto (commit, PR, changelog, notas), revisão do diff, ajuste pequeno e totalmente especificado, ou quando o autor disser "delega isso".
argument-hint: <ação> [argumentos]
allowed-tools: Bash(python scripts/ia/fluxo.py*), Bash(git diff*), Bash(git status*)
---

# Delegar

Pedido: $ARGUMENTS

## 1. Decidir

Delegue só se a tarefa couber numa instrução fechada, com critério de pronto verificável. Na dúvida, ou se o autor disse "faz você", faça você e pare aqui.

| Pedido | Ação do motor | Executores (fallback por cota) |
| --- | --- | --- |
| Mensagem de commit (stage já montado) | `commit` | agy → redator |
| Título e descrição de PR | `pr <base>` | agy → redator |
| Changelog, README, notas | `texto "<pedido>"` | agy → redator |
| Revisão das mudanças não commitadas | `revisar` | codex-leitura → sonnet-leitura |
| Ajuste pequeno e especificado | `pequena "<descrição completa>"` | codex → sonnet |
| Localizar código | subagente `explorador` (não usa o motor) | haiku |
| Rodar testes | subagente `verificador` (não usa o motor) | haiku |

Na descrição da `pequena`, diga arquivos, o que mudar e o critério de pronto. Se você não consegue escrever isso em 3 linhas, não delegue.

## 2. Rodar

```
python scripts/ia/fluxo.py <ação> [argumentos]
```

- `--simular` mostra executores e tamanho do prompt sem gastar cota. Use quando o autor pedir para ver antes.
- `--executor <nome>` força um executor e desliga o fallback (quando o autor disser "usa o codex", por exemplo).
- `python scripts/ia/fluxo.py rotas` lista as ações; `uso` resume o log.
- Saídas: texto em `.ai/texto/`, revisão em `.ai/revisao/revisao.md`.
- Os executores ficam na chave `executores` do `scripts/ia/rotas.json`; o `fluxo.py` só chama o motor em `orquestra/motor/`.
- Rode em segundo plano o que pode passar de 2 minutos (agy, codex).

Para os subagentes, registre ao final: `python scripts/ia/fluxo.py registrar <explorar|verificar> <explorador|verificador> <ok|falhou> [segundos]`.

## 3. Conferir antes de mostrar

- Texto: leia a saída; corte o que não for comprovado pelo diff.
- `pequena`: `git diff`, confira que só mudou o pedido, e chame o `verificador`.
- `revisar`: filtre os apontamentos; corrija você só os procedentes.
- Confira `git status`: o Antigravity roda sem pedir permissão. Desfaça qualquer arquivo que ele tenha mexido.

## 4. Responder

Uma linha com a quem delegou e por quê (e se houve fallback), seguida do resultado já conferido.

Veja `gotchas.md` antes de delegar.
