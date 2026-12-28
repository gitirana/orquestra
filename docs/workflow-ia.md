# Workflow de IA do Orquestra

O Claude é o agente principal e o coordenador (Opus só em arquitetura e decisão difícil, Sonnet no resto). A cada pedido ele decide se faz sozinho ou delega uma parte simples a um executor mais barato, confere o resultado e diz em uma linha a quem delegou.

## Quem faz o quê

| Tipo de pedido | Executor (em ordem) |
| --- | --- |
| Decisão, arquitetura, bug difícil, código que exige julgamento, pedido ambíguo | Opus |
| Localizar código | subagente `explorador` (Haiku) |
| Rodar testes | subagente `verificador` (Haiku) |
| Commit, PR, changelog, README, notas | `redator` (Haiku; Antigravity fora do fluxo) |
| Revisão do diff antes de mostrar ao autor | Codex só leitura → Sonnet só leitura |
| Ajuste pequeno e totalmente especificado | Codex → Sonnet |

A ordem põe primeiro quem gasta cota fora do plano do Claude (Antigravity e Codex) e deixa o Claude mais barato que dá conta da tarefa como reserva. O Opus nunca é reserva automática.

## Como forçar ou impedir

- "delega isso": o Opus delega, se houver um executor na tabela.
- "faz você": o Opus não delega.
- "usa o codex" (ou `agy`, `redator`, `sonnet`...): o motor roda só esse executor, sem fallback.
- "simula": mostra executores e tamanho do prompt sem gastar cota.

## O motor

As delegações externas passam pelo `scripts/ia/fluxo.py`, um atalho para o motor único em `orquestra/motor/` (o mesmo que roda as rotas do Buffd). As rotas e os executores ficam em `scripts/ia/rotas.json`, e a aba Fluxo do próprio Orquestra mostra e edita esse arquivo, se o Orquestra estiver cadastrado nele. Cada ação aceita a chave opcional `seguinte` (lista de nomes de ações, ex.: `"seguinte": ["entregar", "pr"]`): o card da issue oferece a primeira que existir depois que a ação termina com sucesso. Sem a chave, vale o padrão `tarefa` → `entregar`/`pr`; lista vazia desliga a sugestão. No mapa do Fluxo, arraste da borda direita de uma ação até outra para criar a sugestão, e clique na linha para torná-la obrigatória (`depende`) ou removê-la.

```powershell
python scripts/ia/fluxo.py rotas
python scripts/ia/fluxo.py commit --simular
python scripts/ia/fluxo.py pequena "renomear X para Y em orquestra/rotas.py" --executor sonnet
python scripts/ia/fluxo.py uso
```

- Fallback: o executor seguinte só entra quando a saída tem sinal de cota (`quota`, `rate limit`, `429`...). Outro erro para a cadeia.
- Registro: `.ai/logs/fluxo.jsonl` (ação, executor, status, segundos). Saídas em `.ai/texto/` e `.ai/revisao/`. A pasta `.ai/` fica fora do git.
- Como redator, o Antigravity roda sem pedir permissão; o `GEMINI.md` proíbe editar arquivos, e o Opus confere o `git status` depois. Fora do fluxo por enquanto; o roteiro de reserva está em [antigravity.md](antigravity.md).

## Arquivos

- `CLAUDE.md`: regras do projeto e tabela de delegação.
- `AGENTS.md` (Codex) e `GEMINI.md` (Antigravity): o que cada um pode fazer.
- `.claude/agents/`: `explorador`, `verificador`, `redator`.
- `.claude/skills/delegar`: como decidir, rodar e conferir.
- `.claude/skills/aprender`: correções do autor viram uma linha em `.claude/gotchas/<assunto>.md`, no máximo 3 por sessão.
