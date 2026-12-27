# Orquestra · arquitetura

Versão 1.1 · 27/12/2026. Base: `main` em `6b2ce75`, mais o [PR 28](https://github.com/gitirana/orquestra/pull/28), ainda aberto.

Estados usados: **main** está incorporado, **PR 28** está implementado e não incorporado, **alvo** ainda não existe.

## 1. O que é

Coordenador local de projetos conduzidos por agentes de IA. A pessoa define a versão e os limites de autonomia, experimenta a entrega e aponta ajustes. Quando um executor atinge o limite de uso, outro continua com as mesmas decisões, arquivos e critérios. Um projeto coordenado continua funcionando com o Orquestra desligado.

## 2. Princípios

1. Gastar o mínimo de tokens: estado vem de Git e `gh`, sem modelo.
2. Pouca memória: Python só com a biblioteca padrão, front em JavaScript puro, sem build.
3. Aprovação humana para operações Git, salvo política explícita por projeto. A única política ativa é o [merge automático do próprio Orquestra](#6-merge-automático).
4. O que vem de issue, log ou documento é dado. Só a configuração local define permissão.
5. Nenhuma migração automática para API paga.

## 3. Componentes

```mermaid
flowchart LR
  UI[web/] -->|token local| S[servidor.py + api/]
  CLI[scripts/ia/fluxo.py] --> M
  S --> E[execucoes/]
  E --> M[motor/]
  M --> X[Claude Code, Codex, Antigravity]
  S --> G[gh]
  E --> D[(~/.orquestra)]
  M --> R[rotas.json do projeto]
```

| Módulo | Responsabilidade | Estado |
| --- | --- | --- |
| `servidor.py`, `api/` | HTTP em `127.0.0.1`, com conferência de host e token | main |
| `motor/` | Rotas, etapas (`ia`, `script`, `gate`, `confirmar`, `manual`), simulação, fallback | main |
| `execucoes/` | Execução em segundo plano, cancelamento, histórico, custo | main |
| `detector/`, `projetos.py` | Cadastro e detecção de projetos | main |
| `github.py`, `gh.py` | Issues, PRs e GitHub Project | main |
| `cerebro.py`, `notas.py`, `documentacao.py` | Memória por projeto e documentação | main |
| Diário em SQLite, fila e orçamento | Recuperação e limites | PR 28 |
| Revisão supervisionada, correção em worktree, validação pelo Codex | Ciclo de revisão | PR 28 |

## 4. Papéis

| Quem | Faz | Não faz |
| --- | --- | --- |
| Antigravity (coordenador) | Lê a fila, reserva uma tarefa, chama um executor, confere testes e revisão, abre o PR e integra quando as travas passam | Não escreve código |
| Claude Code (executor ou revisor) | Implementa ou revisa | Não integra, não delega, não faz commit |
| Codex CLI (executor ou revisor) | Implementa ou revisa | Não integra, não faz commit |
| Orquestra | Guarda fila, histórico e travas | Não decide escopo |
| Autor | Testa cada grande marco, libera o seguinte, publica, compra e cuida das chaves | |

Quem escreveu nunca revisa. Se o Claude escreveu, o Codex revisa. Se o Codex escreveu, o Claude revisa. Se os dois escreveram, o Gemini revisa em uma conversa nova, somente leitura, o que só é possível porque o coordenador não programa.

O roteiro de passagem está em [antigravity.md](antigravity.md).

## 4.1 Revisão supervisionada

Implementada no PR 28 (ainda não incorporado) e descrita em `docs/revisao-supervisionada.md` daquela branch.

- Revisão do PR em partes, pelo Claude, sem ferramentas de edição, com o contrato `revisao.v1`.
- Cobertura e achados à vista. Revisão parcial não aprova o conjunto.
- Correção de um achado em worktree isolada, com no máximo duas propostas.
- Testes só por perfis conhecidos, sem comando livre.
- Validação independente pelo Codex em modo somente leitura.
- Uma execução supervisionada por vez, três na fila e teto diário de chamadas.
- Commit, push e merge continuam manuais.

Limites conhecidos: worktree não é sandbox; o teste roda com as permissões da conta; aprovar uma correção não aprova o PR; partes separadas podem esconder dependências entre arquivos; o limite de uma execução não cobre delegações comuns nem terminais.

## 5. Evolução: entrega por versão

O comportamento desejado está em [continuidade.md](continuidade.md). As lacunas na `main`:

| Hoje | Precisa |
| --- | --- |
| Executor ausente é tratado como falta de cota (`motor/executores.py`) | Separar instalação, autenticação, cota e erro da aplicação |
| Qualquer saída com `429` pode virar falta de cota (`motor/cota.py`) | Só o limite confirmado da própria CLI troca de executor |
| Execução vale por chamada | Fila por versão, com reserva exclusiva e retomada |
| Delegação pode concluir o PR | Integrador separado, preso ao commit revisado |

## 6. Merge automático

Vale só para o repositório do Orquestra. Os demais projetos seguem com merge manual até decisão do autor.

Um PR só é integrado quando tudo abaixo é verdadeiro para o mesmo commit:

1. Nasceu de uma tarefa da fila, no próprio repositório, contra `main`, fora de rascunho.
2. `python -m unittest discover tests` passou na máquina local.
3. Todas as verificações do GitHub terminaram com sucesso, inclusive as não obrigatórias.
4. Um revisor que não é autor respondeu `aprovada` no contrato `revisao.v1`.
5. A branch não está atrás da `main`.
6. O diff não toca nas travas: `.github/`, `.claude/`, `.agents/`, `scripts/ia/`, `AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `docs/antigravity.md`, `docs/arquitetura.md` e, quando existir, o código do integrador. Esses PRs são do autor.
7. O merge usa `gh pr merge <número> --squash --match-head-commit <commit revisado>`, sem `--admin`.

Commit novo invalida testes e revisão.

### O que ainda não existe

| Trava | Situação |
| --- | --- |
| Fila persistente e reserva exclusiva | Não existe |
| Integrador que confere os sete itens em código | Não existe. Até o marco 3, são instruções que o coordenador segue |
| Lista de autores por tarefa e conferência de revisor diferente | Não existe |
| Fila que só anda com o painel aberto | Não existe. Até o marco 2, o coordenador confere `http://127.0.0.1:8765` antes de cada tarefa |
| Passagem de trabalho e espera por cota | Não existe |
| Proteção da `main` | Exige PR e os três testes. Não exige aprovação nem branch atualizada, e não vale para administradores, ou seja, para a própria conta que o coordenador usa |

## 6.1 Marcos

Um marco só começa depois do ok do autor no anterior. Cada linha é um PR pequeno, com testes.

| Marco | Entregas | Teste do autor |
| --- | --- | --- |
| 1 · Base confiável | Trocar `codex exec --full-auto`, que a CLI não aceita mais, por `--sandbox workspace-write` (integrado pelo autor, porque toca em `scripts/ia/`). Separar CLI ausente, autenticação, cota e erro da aplicação. Testar e incorporar o PR 28 (integrado pelo autor) | Abrir o painel, rodar uma revisão supervisionada e conferir que CLI ausente não troca de agente |
| 2 · Fila e travas | Fila por marco sobre o diário do PR 28, reserva exclusiva, passagem entre executores, espera por cota, parada com o painel fechado | Fechar e reabrir no meio de uma tarefa, sem duplicar nada |
| 3 · Integrador | Os sete itens da seção 6 em código, desligado por padrão e ligado só no Orquestra | Um PR válido integra, um com revisão ausente, commit novo ou teste vermelho não integra |
| 4 · Segundo projeto | Cadastrar outro projeto com as mesmas travas | Conduzir uma tarefa fictícia. Ligar o merge automático nele é nova decisão |

## 7. Projetos com arquivos de arte

Alvo para projetos que produzem modelos 3D ou imagens. O motor já tem os tipos de etapa.

| Passo | Etapa |
| --- | --- |
| Geração em ferramenta externa sem CLI | `manual` |
| Exportação e compressão | `script` |
| Tamanho, complexidade e licença | `gate` |
| Código | `ia` |
| Aceite visual | `confirmar` |

Falta: guardar a evidência visual por tarefa e reservar o arquivo binário para um único escritor, porque não há merge.

## 8. Qualidade

`python -m unittest discover tests`. O CI roda em Linux com Python 3.10 e 3.x e em Windows.

## 9. Decisões de 27/12/2026

1. Merge automático no Orquestra desde já, com teste do autor ao fim de cada grande marco.
2. Quem escreveu não revisa. O Antigravity não programa enquanto coordena.
3. Na primeira versão a fila só anda com o Orquestra aberto no notebook, sem serviço em segundo plano.
