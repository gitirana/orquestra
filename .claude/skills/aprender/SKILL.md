---
name: aprender
description: Transforma correções do autor em regra para as próximas sessões, gravando uma linha no gotchas.md do assunto. Use quando o autor corrigir algo que você fez, disser "anota isso", "aprende isso" ou "não repita", ou ao fim de uma rodada de correções.
argument-hint: [assunto]
---

# Aprender

Assunto sugerido: $ARGUMENTS

## 1. Juntar

- Correções e preferências que o autor deu nesta conversa.
- Falhas do `verificador` que exigiram mais de uma tentativa.
- Apontamentos procedentes de `.ai/revisao/revisao.md`, se existir.

## 2. Escolher o destino

| Lição | Destino |
| --- | --- |
| Armadilha de uma área do código | `.claude/gotchas/<assunto>.md` (ex.: `servidor`, `detector`, `github`, `execucoes`, `web`, `testes`) |
| Armadilha de uma skill | `gotchas.md` da pasta da skill |
| Regra que vale para todo o projeto | não edite o `CLAUDE.md`: proponha a linha ao autor na resposta |
| Detalhe que só vale para esta tarefa | nada |

## 3. Escrever

- Formato: `- <o que fazer ou evitar e por quê, em uma frase> (<origem: data e pedido ou PR>)`.
- No máximo 3 linhas novas por sessão. Antes, procure com Grep se a lição já existe; se uma linha ficou errada ou obsoleta, substitua ou apague.
- Arquivo com mais de 40 linhas: junte as parecidas antes de acrescentar.
- Arquivo novo começa com `# Armadilhas: <assunto>`.
- Não faça commit: as linhas entram no próximo commit que o autor pedir.

Responda em até 3 linhas: o que foi registrado e onde, ou "Nada a registrar".
