# Orquestra · arquitetura

Versão 1.0 para revisão · 27/12/2026. Base: `main` em `6b2ce75`, mais o [PR 28](https://github.com/gitirana/orquestra/pull/28), ainda aberto.

Estados usados: **main** está incorporado, **PR 28** está implementado e não incorporado, **alvo** ainda não existe.

## 1. O que é

Coordenador local de projetos conduzidos por agentes de IA. A pessoa define a versão e os limites de autonomia, experimenta a entrega e aponta ajustes. Quando um executor atinge o limite de uso, outro continua com as mesmas decisões, arquivos e critérios. Um projeto coordenado continua funcionando com o Orquestra desligado.

## 2. Princípios

1. Gastar o mínimo de tokens: estado vem de Git e `gh`, sem modelo.
2. Pouca memória: Python só com a biblioteca padrão, front em JavaScript puro, sem build.
3. Aprovação humana para operações Git, salvo política explícita por projeto.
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

## 4. Revisão supervisionada

Implementada no PR 28 e descrita em `docs/revisao-supervisionada.md` daquela branch.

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

## 6. Ordem de construção

Cada passo é um PR pequeno, com testes.

| Passo | Entrega | Como conferir |
| --- | --- | --- |
| 0 | Testar o PR 28 com um projeto real e incorporar ou dividir | Revisão supervisionada de ponta a ponta |
| 1 | Classificar falhas de executor | CLI ausente e `429` de teste não trocam de agente |
| 2 | Registro persistente de tarefas por versão, reaproveitando o diário | Reiniciar no meio e não duplicar |
| 3 | Passagem de trabalho entre executores | O segundo agente conclui o arquivo deixado pelo primeiro |
| 4 | Espera quando todas as cotas acabam | Sem repetição contínua |
| 5 | Integrador com política por projeto, desligado por padrão | Um único merge no cenário válido e nenhum nos demais |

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

## 9. Em aberto

1. Quando ligar o merge automático e em que projetos.
2. Quem pode revisar quando os dois executores principais foram autores.
3. Se o coordenador precisa rodar sem o painel aberto.
