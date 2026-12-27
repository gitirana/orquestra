# Revisão supervisionada

As regras visuais estão em [DESIGN.md](../DESIGN.md).

## Operação

A seção **Agora** reúne as 100 execuções mais recentes do projeto. No topo, cada agente tem uma linha no tempo. Um quadrado vazado marca quem estava sem cota, e o tracejado leva a quem assumiu. Laranja sempre significa que a execução espera você.

A fila tem três grupos: **Esperando você**, **Em curso** e **Histórico**. Uma falha sai de **Esperando você** quando a mesma ação roda de novo para a mesma issue, ou quando você usa **Deixar para lá**. Ela continua no histórico com o resultado original. **Deixar para lá** fica guardado só no navegador.

Se a revisão pedir correção, o detalhe oferece a ação `corrigir` do fluxo. Depois da correção, oferece revisar de novo. Nada é liberado sem uma nova revisão.

Busque por título, agente, ação, ID, motivo ou número da issue, como `#96`. A busca ignora acentos e maiúsculas. Trocar de projeto limpa a busca e a seleção.

## Após uma interrupção

O painel grava um resumo em `estado.sqlite3` na pasta de dados do Orquestra antes de iniciar o trabalho. O resumo inclui projeto, título, alvo, horário e executor inicial. Não contém o prompt nem o log completo. A conclusão é gravada em `execucoes.jsonl` antes da remoção da entrada temporária. Se ambos existirem, a conclusão encontrada no histórico prevalece.

**Sem confirmação** indica uma entrada sem conclusão conhecida e sem processo acompanhado por esta instância. Outro painel pode estar acompanhando o trabalho. Confira o terminal, a branch e o diff antes de repetir qualquer ação. O painel não reinicia o processo. O registro pendente permanece no banco se a execução nunca terminar. O histórico carregado considera até 2.000 linhas. A execução direta pela CLI permanece fora desse controle.

## Revisão de pull requests

1. Cadastre a pasta e o repositório no formato dono/repo. Use o gh autenticado com acesso de leitura e o Claude Code autenticado com suporte a `--tools`, `--strict-mcp-config` e `--no-session-persistence`.
2. Abra **Pull requests**, escolha o PR e clique em **Revisão supervisionada**. A prévia consulta o GitHub sem iniciar o modelo. Confira o SHA, o texto completo e a estimativa de tokens. Comece por uma parte ou selecione todas.
3. Clique em **Iniciar revisão** para enviar ao provedor apenas as partes selecionadas. Uma chamada por parte, em sequência, usando Sonnet ou Haiku em um diretório temporário. A revisão usa o contrato `revisao.v1`, sem ferramentas internas de edição, checkout, publicação ou fallback automático. A estimativa considera quatro caracteres por token e exclui a resposta e as instruções internas da CLI.
4. Em **Agora**, consulte os achados e a cobertura. Se faltar alguma parte, use **Conferir e retomar**. O painel reaproveita resultados válidos da execução escolhida apenas com o mesmo projeto, repositório, PR, base, SHA, modelo e conteúdo dos prompts. Desmarque a opção de reaproveitamento para recomeçar.
5. Confira os checks e peça revisão independente antes de decidir sobre a entrega. A revisão supervisionada não executa testes, não publica aprovação no GitHub e não libera merge. O menu **Outras tarefas** mantém as delegações antigas, que podem editar e publicar. Leia o prompt antes de confirmar.

A comparação usa os dois commits do GitHub e confere quantidades de arquivos e linhas. Diffs acima de 1 MB, binários, incompletos ou inválidos exigem intervenção. Partes de até 40.000 bytes de diff preservam arquivos inteiros quando possível. Arquivos maiores são divididos por linha. Cada parte é analisada isoladamente, por isso dependências entre partes podem passar despercebidas.

O painel confere os commits antes de cada chamada e no fim. Mudanças interrompem a execução. Respostas inválidas e bloqueios interrompem os próximos envios. Achados de partes anteriores permanecem no resultado. Uma revisão parcial nunca aprova o conjunto. Cada resposta concluída atualiza o diário SQLite.

Em caso de queda do painel, abra a última revisão em **Agora**, escolha **Conferir e retomar** e confirme que o processo anterior parou em todos os painéis. Essa verificação é manual. O Orquestra recupera do diário as partes aprovadas ou com achados. Se todas já estiverem salvas, confere a versão no GitHub e consolida o resultado sem chamar o modelo. O registro original permanece disponível. Uma correção ou revisão posterior impede reutilizar a execução antiga. Nada reinicia automaticamente.

## Correção isolada por achado

1. Em **Agora**, abra uma revisão de PR que pede correção. Em um achado, clique em **Preparar correção**. O clone cadastrado precisa conter os commits do PR e da base com histórico suficiente para encontrar o ancestral comum. O painel não busca commits automaticamente.
2. Confira o arquivo e o trecho de até 40 linhas antes e depois da linha indicada. **Autorizar correção** envia o trecho e o problema ao Sonnet. O painel confere os commits novamente e só aceita uma substituição literal única que inclua a linha apontada. O arquivo deve ser regular, fazer parte do diff, ter até 500 KB e conter texto UTF-8.
3. O Orquestra cria uma worktree Git em HEAD destacado no commit do PR. A pasta fica em `worktrees/<id>-<tentativa>` dentro da pasta de dados. Cada tentativa parte do commit original. Correções separadas não são acumuladas.
4. O registro mostra o caminho, o diff e o resultado de `git diff --check`. Arquivos Python e JSON passam também por validação de sintaxe. O estado **Conferir correção** mantém a decisão com você. A suíte e a revisão independente dependem das opções autorizadas. O commit, o push e o merge continuam manuais.
5. Confira alterações com `git -C "<pasta isolada>" diff`. Preserve as mudanças que quiser aproveitar antes de remover uma pasta. Quando ela estiver limpa, execute `git worktree remove "<pasta isolada>"` no clone cadastrado. Arquivar um aviso não remove arquivos. Em caso de interrupção, confira a pasta antes de repetir.

Uma worktree separa a área de trabalho, mas compartilha o repositório Git. Use clones confiáveis. A proposta do modelo passa pelo mesmo executor sem ferramentas da revisão e o painel aplica a substituição localmente. Nenhum comando sugerido pelo modelo é executado.

## Testes e revisão independente

Em **Preparar correção**, selecione a validação antes de autorizar o Sonnet. Por padrão, somente a conferência do diff e a verificação de sintaxe disponível são executadas. O servidor aceita apenas os perfis indicados abaixo, sem comandos livres.

| Perfil | Comandos em sequência | Pré-requisitos |
| --- | --- | --- |
| Python | `python -m unittest discover tests` | Projetos com testes em `tests` no ambiente Python do painel |
| Buffd unitário | `flutter pub get` na raiz e `dart test --concurrency=1 test/unit` em `packages/buffd_server` | SDKs Flutter e Dart do projeto |
| Buffd servidor | `flutter pub get` na raiz e `dart test --concurrency=1` em `packages/buffd_server` | Além dos SDKs, banco de teste isolado e configuração Serverpod |

Os perfis do Buffd aparecem para `gitirana/buffd`. Um valor aleatório de `SERVERPOD_PASSWORD_emailSecretHashPepper` vale apenas durante os subprocessos de teste daquela tentativa. O painel não sobe PostgreSQL nem fornece credenciais de banco. A suíte do servidor não cobre o app Flutter, os testes visuais ou o restante do CI.

**Execute testes somente de PRs confiáveis.** O código testado roda com as permissões locais da sua conta e pode acessar recursos da máquina. A worktree não é um ambiente de segurança. Cada comando de teste e cada revisão do Codex tem limite de dez minutos. O registro guarda os últimos 12.000 bytes de saída por comando de teste. Confira a saída antes de compartilhar.

- **Revisão independente** exige Codex CLI autenticado. Depois do sucesso dos testes, o painel envia ao Codex o problema original e o diff local de até 40.000 bytes. A CLI roda em pasta temporária com `--sandbox read-only`. O painel valida a última resposta pelo contrato de revisão. A decisão é sobre a correção local, nunca sobre o PR inteiro.
- **Segunda tentativa** autoriza no máximo duas propostas ao todo. Uma falha de teste reconhecida ou um pedido de correção pelo Codex pode iniciar nova tentativa a partir do mesmo commit em outra pasta. O Sonnet recebe a proposta anterior e o motivo, sem a saída bruta dos testes. Falta de configuração identificada, suíte vazia, mudança do PR ou do diff rastreado, cancelamento, revisão bloqueada ou resposta inválida interrompem o ciclo.
- **Evidências** ficam em Agora. Cada tentativa registra duração, pasta, identificação do diff, testes, resultado, checks consultados no GitHub e parecer quando disponível. O custo é o informado pelo Claude, em dólares. Tokens do Codex aparecem quando a CLI fornece o evento de uso. Uma autorização humana inicia o ciclo. O resultado permanece para decisão humana inclusive quando aprovado.

## Memória e testes

O painel admite uma revisão supervisionada ou correção por vez por instância. As partes são processadas em sequência. As demais delegações e terminais continuam independentes. O histórico guarda em memória as posições das últimas 2.000 linhas, lê os registros individualmente e seleciona os 100 mais recentes para o painel.

Execute em sequência os comandos abaixo na raiz do Orquestra.

```bash
python -m unittest discover tests
node --max-old-space-size=64 tests/central.mjs
```

Quando o sistema impede a criação de sockets, os testes HTTP usam o manipulador real com requisições em memória. Nesse caso somente o teste de disputa de porta é ignorado.

## Piloto local

O piloto usa Python 3.10+, Git e Claude Code autenticado. A configuração normal do projeto permanece intacta. Use uma cópia Git do Orquestra com HEAD e uma alteração rastreada conhecida, sem segredos. O diff será enviado ao provedor ao executar a auditoria real. Arquivos novos sem rastreamento ficam fora da análise.

1. Execute `python -m unittest discover tests`. Para o teste de interface use `node tests/central.mjs` com Node 22.23 ou superior.
2. Confira a configuração com `python -m orquestra.motor auditar --rotas docs/auditoria.json --simular`. A simulação monta o contexto local sem chamar o modelo.
3. Para usar a interface, execute `python app.py` e informe `docs/auditoria.json` como caminho de rotas do projeto de teste. Em Fluxo, selecione Auditar diff. A CLI equivalente é `python -m orquestra.motor auditar --rotas docs/auditoria.json`. Apenas as execuções iniciadas pelo painel aparecem em Agora.
4. Confira a resposta em `.ai/revisao/auditoria.json` e o histórico em `.ai/logs/fluxo.jsonl`. Mantenha os dois locais. Evite auditorias simultâneas na mesma pasta. O arquivo de saída contém a última resposta.
5. Verifique os achados antes de corrigir e repita a auditoria. Não há merge automático.

## Contrato revisao.v1

Cada etapa de IA pode declarar `"contrato": "revisao.v1"`. O status técnico da tentativa indica se o processo terminou. A decisão determina se o motor continua. A revisão não substitui testes ou autorização de publicação.

```json
{"versao":"1","decisao":"corrigir","motivo":"Configuração incompleta","achados":[{"arquivo":"ci.yml","linha":12,"problema":"Falta a configuração do ambiente de teste."}]}
```

| Decisão | Condição | Efeito |
| --- | --- | --- |
| aprovada | Nenhum achado | Prossegue |
| corrigir | Um ou mais achados | Interrompe |
| bloqueada | Revisor declara impedimento | Interrompe |
| invalida | Motor rejeita a resposta | Interrompe |

Limites de 64 mil caracteres na resposta, 500 no motivo e 15 achados. Cada achado exige arquivo e problema com até mil caracteres e linha inteira positiva. Campos extras e duplicados invalidam a resposta. O motor interrompe a auditoria antes de chamar o executor se o Git falhar, o diff estiver vazio ou ultrapassar 40.000 bytes. O conteúdo entra literalmente no prompt, sem expansão de comandos ou arquivos. O contrato valida a estrutura, sem atestar a completude do diff ou a veracidade dos achados.

## Próximas decisões

Validar o fluxo com as CLIs autenticadas e o banco descartável do Buffd. Exigir uma nova revisão e CI verde no commit publicado antes de qualquer entrega. Comparar tempo até a decisão, intervenções e regressões no mesmo commit.

## Delegação do merge

O painel mostra as verificações pendentes ou com falha e os links fornecidos pelo GitHub. Para delegar o merge, o PR precisa estar aberto, fora de rascunho, aprovado e com integração livre (CLEAN). Pelo menos uma verificação deve ter passado, sem falhas ou pendências. Ao delegar, o servidor consulta novamente o GitHub e compara os commits da base e da branch com os exibidos no painel. Se mudaram, atualize o painel e revise a nova versão. A aprovação não dispara merge automático.

Se houver revisão supervisionada ou correção no histórico disponível do PR, a mais recente deve ser uma revisão aprovada para o mesmo repositório, commit e base. Uma correção exige nova revisão. O servidor verifica o histórico mesmo quando a execução saiu das 100 mais recentes do painel. Sem registro local, continuam valendo os requisitos do GitHub.

## Fila e limite diário

Em **Uso**, escolha o teto de chamadas do projeto. O padrão é sem limite. Zero pausa novas chamadas e um campo vazio remove o teto. O saldo é compartilhado pelos painéis que usam o mesmo banco SQLite. Os contadores de Claude e Codex recomeçam à meia-noite do servidor e o teto permanece.

Cada parte enviada ao Claude, cada tentativa de correção e cada revisão independente com Codex reserva uma chamada antes da execução, inclusive se a ferramenta falhar. Testes locais e tarefas em espera não consomem chamadas. O limite cobre apenas a revisão supervisionada e suas correções. Delegações comuns, terminal e fluxos externos ficam fora dessa conta. O custo em dólares continua separado.

Cada instância processa uma revisão ou correção por vez e aceita até três em espera, em ordem de chegada entre projetos. O mesmo PR do projeto não pode entrar duas vezes. Em **Agora**, use **Retirar da fila** para cancelar antes do início. Após uma queda, o painel preserva o resumo e não reinicia a fila.

Ao atingir o limite, a tarefa fica pendente. Para revisões, confira o saldo e retome as partes restantes. Para correções, confira a pasta isolada e as evidências antes de pedir outra tentativa. Aumentar o teto não dispara uma tarefa interrompida.

## Diagnóstico antes de revisar

Na aba **Uso**, selecione **Verificar ambiente**. O painel consulta o acesso ao repositório com gh, as sessões locais de Claude e Codex e a existência de uma árvore de trabalho Git na pasta selecionada. Para o Buffd, também procura Flutter e Dart no PATH. Nenhuma chamada de modelo é feita. A resposta contém orientações fixas sem a saída bruta dos comandos. Repita a verificação após corrigir o ambiente.

O diagnóstico não confirma cotas externas, acesso a um modelo específico, disponibilidade do banco nem a execução das suítes. Na hora de executar, o painel verifica a sessão do Claude antes da primeira parte ou proposta. Se a correção incluir revisão independente, também exige a sessão do Codex antes de gastar com a proposta. Uma tarefa bloqueada nessa etapa não debita o orçamento. A consolidação de partes já salvas dispensa agentes e ainda confere a versão no GitHub.

A preferência por Sonnet ou Haiku fica no navegador por projeto. O padrão é Sonnet. Ao retomar, o painel mantém o modelo da execução anterior para preservar as partes reaproveitáveis. Correções continuam usando Sonnet.
