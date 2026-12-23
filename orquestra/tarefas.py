TAREFAS = {
    "pr-revisar": {
        "rotulo": "Revisar PR",
        "alvo": "pr",
        "modo": "leitura",
        "prompt": "Revise o PR #{numero} ({titulo}). Use `gh pr diff {numero}` e leia só os arquivos alterados. "
                  "Siga as regras do repositório (CLAUDE.md, AGENTS.md ou CONTRIBUTING.md, o que existir). "
                  "Responda com no máximo 10 problemas reais no formato `arquivo:linha — problema — correção`, "
                  "ou `Sem apontamentos`. Não edite arquivos.",
    },
    "pr-corrigir": {
        "rotulo": "Corrigir apontamentos",
        "alvo": "pr",
        "modo": "edicao",
        "prompt": "Corrija o PR #{numero} ({titulo}). Rode `gh pr checkout {numero}`, `gh pr checks {numero}` e "
                  "`gh pr view {numero} --comments`. Corrija só o que os checks e os comentários apontam, sem "
                  "refatorar além disso. Rode a verificação do projeto, faça commit seguindo a convenção do "
                  "repositório e `git push`. Termine com no máximo 5 linhas: o que mudou e o que ficou pendente.",
    },
    "pr-concluir": {
        "rotulo": "Concluir e fazer merge",
        "alvo": "pr",
        "modo": "edicao",
        "prompt": "Confira o PR #{numero} em {repositorio} com gh pr view {numero} --repo {repositorio} "
                  "--json headRefOid,baseRefOid,reviewDecision,mergeStateStatus,isDraft. "
                  "Pare se o head não for {sha}, a base não for {base}, faltar APPROVED ou CLEAN, for rascunho "
                  "ou gh pr checks {numero} --repo {repositorio} não confirmar sucesso. "
                  "Somente se tudo estiver confirmado, execute gh pr merge {numero} --repo {repositorio} "
                  "--squash --match-head-commit {sha}. Não use --admin nem --auto. Resuma o resultado.",
    },
    "issue-analisar": {
        "rotulo": "Analisar issue",
        "alvo": "issue",
        "modo": "leitura",
        "prompt": "Leia a issue #{numero} com `gh issue view {numero}` e localize no código onde ela será "
                  "resolvida, sem ler arquivos inteiros. Responda em até 8 linhas: arquivos envolvidos, abordagem "
                  "e riscos. Não edite arquivos.",
    },
    "issue-implementar": {
        "rotulo": "Implementar issue",
        "alvo": "issue",
        "modo": "edicao",
        "prompt": "Implemente a issue #{numero} ({titulo}). Leia só `gh issue view {numero}` e os arquivos que vai "
                  "editar. Crie uma branch a partir da main, escreva testes antes da implementação quando houver "
                  "lógica, rode a verificação do projeto e faça commits seguindo a convenção do repositório. Não "
                  "abra PR. Termine com no máximo 5 linhas e o comando para abrir o PR.",
    },
    "livre": {
        "rotulo": "Prompt livre",
        "alvo": "qualquer",
        "modo": "edicao",
        "prompt": "",
    },
}


def montar_prompt(nome, alvo, extra):
    tarefa = TAREFAS.get(nome)
    if not tarefa:
        raise ValueError("Tarefa desconhecida")
    texto = tarefa["prompt"]
    for chave in ("numero", "titulo", "url", "sha", "base", "repositorio"):
        texto = texto.replace("{" + chave + "}", str((alvo or {}).get(chave, "")))
    extra = (extra or "").strip()
    texto = "\n\n".join(p for p in (texto, extra) if p)
    if not texto:
        raise ValueError("Escreva o prompt")
    return texto, tarefa["modo"]
