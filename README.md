# orquestra

[Leia em português](README.pt-BR.md)

A local dashboard to manage projects and orchestrate the AI coding agents behind each phase of a development workflow (Claude Code, Antigravity CLI, Codex CLI), built to spend as few tokens as possible.

- **Projects:** local folder, repository, GitHub Project, links (Figma, deploys, docs...) and the tools each project uses.
- **Issues and pull requests:** separate tabs. Issues have filters, blocking and a next action, plus a main button to start the flow; PRs show checks, reviews, GitHub Project status, workflow phase and who owns it (or which agent is running on that item right now).
- **Per-item actions:** open the item on GitHub and handle it yourself, or delegate it to an agent by picking the agent, model and fallback (review, fix review comments, finish and merge, analyze or implement an issue, free-form prompt). The prompt and its estimated token count are shown before sending.
- **Flow:** reads the project's `rotas.json` and lets you swap, reorder, add and remove the executors of each step. It also runs the actions: non-interactive ones in the background with a live log; interactive ones, or ones that need confirmation, in a terminal window.
- **Runs and usage:** a log of every delegation, cancellation, token count and Claude Code cost (via `stream-json`), quota skips and a summary of `.ai/logs/fluxo.jsonl`.

## Token-saving approach

- GitHub status comes from `gh`, with caching, without going through any model.
- Delegation prompts are short, name the exact commands (`gh pr diff`, `gh pr checks`...) and cap the response size.
- Read-only tasks run in read-only mode with restricted tools.
- Fallback happens only when a quota runs out; a real error stops the chain. Opus is never used as a fallback.
- The Usage tab shows tokens, cache and cost per agent and model, so you can compare where each one is worth using.

## Requirements

- Python 3.10 or newer (standard library only, no `pip install`).
- An authenticated `gh` (`gh auth status`); for GitHub Projects, the `project` scope (`gh auth refresh -s project`).
- The CLIs you plan to use: `claude`, `codex`, `agy`.

## Running

```powershell
.\iniciar.cmd
```

or `python app.py` (options: `--porta 8765`, `--sem-navegador`). The app opens at `http://127.0.0.1:8765/` and only accepts local connections.

App data (projects, agents, history and run logs) lives in `%USERPROFILE%\.orquestra` (or in the folder set by `ORQUESTRA_DADOS`). Nothing is written to your projects, except when you edit routes in the Flow tab or copy a workflow into a new project.

## Agents and models

"Agentes e modelos" holds the JSON with each CLI's command in edit and read-only modes, the available models and the fallback chain. `{modelo}` in the command is replaced by `args_modelo` (for example `--model sonnet`) and dropped when the model is `padrão`. `"prompt": "argumento"` passes the prompt as the command's last argument instead of through stdin (needed for `agy` 1.5.24, which only reads the prompt from `-p`). Above 24,000 characters the prompt goes to a temporary file in `.ai/prompts/` and the agent is asked to read it, because Windows rejects very long command lines. On Windows, when the executable is a `.cmd` or `.bat` shim, the prompt always goes through the file, because `cmd.exe` would cut line breaks and interpret `& | < > ^ %` and quotes. In the engine's routes the equivalent is `"stdin": false` on the executor. A saved configuration with the old `agy` command is upgraded on startup.

Each project's flow executors live under the `executores` key of its `rotas.json`; a new executor (for example a non-interactive `opus`) must be added there to show up in the Flow tab. Projects still on the old `fluxo.py` have their executors read from its `EXECUTORES`.

## Route engine

The `orquestra/motor/` package runs any project's routes, with dry runs, quota fallback and logging to the project's `.ai/logs/fluxo.jsonl`:

```powershell
python -m orquestra.motor rotas --projeto C:\path\to\project
python -m orquestra.motor commit --simular --projeto C:\path\to\project
python -m orquestra.motor migrar --projeto C:\path\to\project
```

- `migrar` copies `EXECUTORES` from the old `fluxo.py` into `rotas.json`. After that, the project's `scripts/ia/fluxo.py` can become a copy of `orquestra/motor/atalho.py`, which finds orquestra (the `ORQUESTRA` variable, its own folder, or the path the app writes to `~/.orquestra/instalacao.json` on startup) and calls the engine.
- The Flow tab runs, through the engine inside the app, the actions of projects that have `executores` in `rotas.json`: live log, cancellation and retries in the Runs tab. An executor with `"formato": "claude-stream"` (a `claude` command with `--output-format stream-json --verbose`) also adds up tokens and cost, and the saved output is the final answer. Projects on the old `fluxo.py` keep running the script as before.
- Project-specific logic goes in an optional `scripts/ia/ganchos.py`: `preparar(valores, raiz)` adjusts arguments before each action, and each `gate` step calls the function named in its `verifica`, with `(valores, raiz)`.

## Tests

```powershell
python -m unittest discover tests
```
