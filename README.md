# orquestra

Em **Pull requests**, escolha **Revisão supervisionada** para conferir o diff e selecionar as partes que serão enviadas ao Claude Code. Em **Agora**, acompanhe achados, cobertura e versão. Use **Preparar correção** para conferir e autorizar uma alteração em uma worktree separada. Opcionalmente, rode os testes, peça revisão independente ao Codex e autorize uma segunda tentativa. O painel não publica a correção. Consulte o [guia de revisão supervisionada](docs/revisao-supervisionada.md).

Painel local para gerenciar projetos e orquestrar os agentes de IA de cada fase do workflow (Claude Code, Antigravity CLI, Codex CLI), com foco em gastar o mínimo de tokens.

- **Projetos:** pasta local, repositório, GitHub Project, links (Figma, deploy, docs...) e ferramentas usadas.
- **Agora:** uma linha do tempo por agente, com cada execução e as passagens de vez quando a cota acaba. Embaixo, o que espera você, o que está em curso e o histórico. O detalhe traz os achados da revisão, a ação que resolve, o registro ao vivo e os tokens.
- **Issues e Pull requests:** seções separadas. Issues agrupadas pela próxima ação, com filtros, bloqueio e o caminho de cada uma no fluxo; PRs com checks, revisão, status no GitHub Project e quem revisa.
- **Ações por item:** abrir no GitHub e resolver você mesmo, ou delegar a um agente escolhendo agente, modelo e fallback (revisar, corrigir apontamentos, concluir e fazer merge, analisar ou implementar issue, prompt livre). O prompt e o tamanho estimado em tokens aparecem antes do envio.
- **Fluxo:** mapa das ações do `rotas.json` do projeto (o mesmo do `.\ia`), em cards que você move e liga entre si. Deixa trocar, reordenar, adicionar e remover os executores de cada etapa. Também roda as ações: as não interativas em segundo plano, com log ao vivo; as interativas ou com confirmação, numa janela de terminal.
- **Uso:** quanto cada agente assumiu, tokens e custo do Claude Code (via `stream-json`), pulos por cota e o resumo do `.ai/logs/fluxo.jsonl`.

## Requisitos

- Python 3.10 ou mais novo (só biblioteca padrão, sem `pip install`).
- `gh` autenticado (`gh auth status`); para o GitHub Project, o escopo `project` (`gh auth refresh -s project`).
- As CLIs que você for usar: `claude`, `codex`, `agy`.

## Como rodar

```powershell
.\iniciar.cmd
```

ou `python app.py` (opções: `--porta 8765`, `--sem-navegador`). O app abre em `http://127.0.0.1:8765/` e só aceita conexões locais.

Os dados do app (projetos, agentes, histórico e logs das execuções) ficam em `%USERPROFILE%\.orquestra` (ou na pasta da variável `ORQUESTRA_DADOS`). Nada é gravado nos projetos, exceto quando você edita as rotas na aba Fluxo ou copia um workflow para um projeto novo.

## Primeira revisão

1. Em **Cadastrar projeto**, escolha uma pasta existente. Use **Detectar** ou informe o nome manualmente. O GitHub é opcional para o fluxo local. Para revisar um PR, informe `dono/projeto` ou a URL HTTPS ou SSH do repositório.
2. Em **Uso**, verifique o ambiente e escolha o limite diário de chamadas. O padrão é sem limite. Zero pausa novas chamadas supervisionadas.
3. Em **Agora**, escolha um PR ou abra a aba **Pull requests**. Confira o diff e selecione as partes antes de iniciar a revisão. Se a consulta falhar, confira o acesso em **Uso** e tente novamente.
4. Acompanhe a execução em **Agora**. Consulte o [guia de revisão supervisionada](docs/revisao-supervisionada.md) para retomar uma revisão ou validar uma correção isolada.

## Economia de tokens

- Status do GitHub vem do `gh`, com cache, sem passar por nenhum modelo.
- Prompts de delegação curtos, com os comandos exatos (`gh pr diff`, `gh pr checks`...) e limite de tamanho na resposta.
- Tarefas de leitura rodam em modo somente leitura e com ferramentas restritas.
- Fallback só quando a cota acaba; erro real para a cadeia. O Opus nunca entra como reserva.
- A aba Uso mostra tokens, cache e custo por agente e modelo para comparar onde vale a pena usar cada um.

## Agentes e modelos

Em "Agentes e modelos" fica o JSON com o comando de cada CLI nos modos edição e leitura, os modelos disponíveis e a cadeia de fallback. `{modelo}` no comando é trocado por `args_modelo` (por exemplo `--model sonnet`) e some quando o modelo é `padrão`. `"prompt": "argumento"` passa o prompt como último argumento do comando, em vez de pelo stdin (é o caso do `agy` 1.5.24, que só lê o prompt do `-p`). Acima de 24 mil caracteres, o prompt vai para um arquivo temporário em `.ai/prompts/` e o agente recebe o pedido de lê-lo, porque o Windows não aceita linhas de comando muito longas. No Windows, quando o executável é um atalho `.cmd` ou `.bat`, o prompt sempre vai pelo arquivo, porque o `cmd.exe` cortaria quebras de linha e interpretaria `& | < > ^ %` e aspas. Nas rotas do motor, o equivalente é `"stdin": false` no executor. Uma configuração salva com o comando antigo do `agy` é atualizada ao abrir.

Os executores do fluxo de cada projeto ficam na chave `executores` do `rotas.json` dele; um executor novo (por exemplo `opus` não interativo) precisa ser adicionado lá para aparecer na aba Fluxo. Projetos que ainda usam o `fluxo.py` antigo têm os executores lidos do `EXECUTORES` dele.

## Motor de rotas

O pacote `orquestra/motor/` roda as rotas de qualquer projeto, com simulação, fallback por cota e registro em `.ai/logs/fluxo.jsonl` do projeto:

```powershell
python -m orquestra.motor rotas --projeto C:\caminho\do\projeto
python -m orquestra.motor commit --simular --projeto C:\caminho\do\projeto
python -m orquestra.motor migrar --projeto C:\caminho\do\projeto
```

- `migrar` copia o `EXECUTORES` do `fluxo.py` antigo para o `rotas.json`. Depois disso, o `scripts/ia/fluxo.py` do projeto pode virar uma cópia de `orquestra/motor/atalho.py`, que acha o Orquestra (variável `ORQUESTRA`, a própria pasta ou o caminho que o app grava em `~/.orquestra/instalacao.json` ao abrir) e chama o motor.
- A aba Fluxo roda pelo motor, dentro do app, as ações de projetos com `executores` no `rotas.json`: log ao vivo, cancelamento e tentativas na seção Agora. Um executor com `"formato": "claude-stream"` (comando do `claude` com `--output-format stream-json --verbose`) também soma tokens e custo, e a saída gravada é a resposta final. Projetos com o `fluxo.py` antigo continuam rodando o script como antes.
- O que é específico de um projeto fica em `scripts/ia/ganchos.py`, opcional: `preparar(valores, raiz)` ajusta os argumentos antes de cada ação, e cada etapa `gate` chama a função de mesmo nome do seu `verifica`, com `(valores, raiz)`.

## Testes

```powershell
python -m unittest discover tests
```

## Candidata 0.1.0-rc.1

Confira a versão com `python app.py --versao`. O CI executa a jornada de cadastro local e configuração do orçamento em Chrome com dados temporários. As capturas ficam no artefato `telas-piloto` por sete dias. Para repetir em ambiente isolado, use `python tests/navegador.py` com Chrome e ChromeDriver compatíveis no PATH e portas 8765 e 9515 livres.

A validação com agentes externos autenticados e a suíte local do Buffd permanece pendente. Esta candidata não executa merge automático.
