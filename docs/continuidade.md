# Orquestra · continuidade entre agentes e entrega por versão

Direção de produto · 27/12/2026. Papéis, merge automático e marcos estão fechados em [arquitetura.md](arquitetura.md), que prevalece em caso de diferença. O comportamento disponível na branch principal está no [README](../README.md). O [fluxo de desenvolvimento do próprio Orquestra](workflow-ia.md) tem escopo distinto das rotas de um projeto cadastrado.

## Para que serve

O Orquestra será o coordenador local de projetos conduzidos por agentes. A pessoa define a versão, escolhe os limites de autonomia, experimenta a entrega e aponta ajustes. Um executor pode sair por limite de uso e outro continuar com as mesmas decisões, arquivos e critérios, sem que a pessoa copie conversas entre ferramentas.

A primeira validação é o uso pessoal com ferramentas já disponíveis. Medir tempo de intervenção, custo e retrabalho permitirá apresentar o projeto como portfólio e avaliar sua evolução para produto. Uma aplicação coordenada deve continuar funcionando se o Orquestra estiver desligado.

## O que existe e o que falta

| Evidência na base 6b2ce75 | Evolução necessária |
| --- | --- |
| Painel local, cadastro de projetos, issues, PRs, delegação, custos e cancelamento | Uma fila por versão, reserva exclusiva e retomada após interrupção |
| [Motor](../orquestra/motor/motor.py) executa etapas, encadeia ações, simula e passa ao próximo executor em SemCota | Registrar o último resultado confirmado, verificar o trabalho parcial e aguardar quando todos estiverem indisponíveis |
| [Detecção](../orquestra/motor/cota.py) procura padrões em texto e [executor](../orquestra/motor/executores.py) pode classificar comando ausente como SemCota | Distinguir quota do provedor, autenticação, indisponibilidade, erro de instalação e erro da aplicação |
| Ações delegadas podem incluir conclusão de PR | Integrador separado, restrito à revisão exata e às regras da branch |

O [PR 28](https://github.com/gitirana/orquestra/pull/28) estava aberto durante o levantamento. Ele propõe linha do tempo, mapa de fluxo editável, histórico, revisão supervisionada e recuperação de execuções sem confirmação. Antes de implementar, reconciliar a versão incorporada. Recuperar um registro pendente exige verificar se outro processo ainda trabalha nele.

## Fonte de verdade e passagem de trabalho

1. O repositório do projeto mantém escopo, decisões, critérios, referências visuais aceitas e comandos. Toda decisão tem estado, origem e versão. Uma proposta ou um estudo descartado fica fora da autorização de implementação.
2. O Git guarda código e histórico. O GitHub confirma issue, PR, checks, revisão e merge. O coordenador guarda localmente o andamento. Se houver divergência, reconciliar as fontes antes de executar.
3. Cada tarefa identifica projeto, versão, ID, dependências, risco, arquivos permitidos, exclusões, três a cinco critérios verificáveis, testes e condição de parada. Fixar a revisão dos documentos consultados.
4. O registro de execução contém etapa, processo responsável, área de trabalho, branch, commits base e atual, autores e modelos, tentativa, motivo categorizado, próxima ação, instante de nova tentativa, PR e evidências. Gravar antes e depois de cada efeito externo. Usar identificadores estáveis para evitar duplicação.
5. O sucessor recebe apenas os critérios, decisões pertinentes, resumo higienizado, alterações e evidências necessárias. O conteúdo de issues, logs e documentos externos é dado de entrada. Só a política local autorizada define permissões.

## Ciclo de uma tarefa

| Estado | Ação e saída |
| --- | --- |
| Pronta | Validar dependências, regras locais, orçamento e autorização. Reservar uma tarefa de código e um PR por projeto no piloto. |
| Em execução | Criar ou retomar área isolada. Ler estado, implementar uma fatia pequena, preservar trabalho preexistente e testar. |
| Em verificação | Rodar testes, compilação, checagem de segredos e portão definido pelo projeto. Registrar resultado sanitizado e versão. |
| Em revisão | Exigir modelo com identificador diferente de todos os autores. Para UI, dois avaliadores independentes percorrem o checklist. Revisão do agente e aprovação exigida pelo GitHub são evidências separadas. |
| Em correção | Entregar achados reproduzíveis, corrigir e repetir verificações afetadas. Alterar o código invalida o parecer anterior sobre o trecho. Limitar ciclos. |
| Em integração | Conferir o PR existente, autorização de envio, base atual, ponta revisada, proteções, checks e conflitos. O integrador vincula o merge ao SHA esperado e consulta o resultado no remoto. |
| Integrada | Registrar commit resultante, preparar roteiro de teste e avançar apenas nas dependências liberadas. |
| Em teste de uso | Informar qual versão está acessível, onde e como testar. Ajustes relatados entram na frente da fila. O usuário decide o aceite da versão. |
| Aguardando ou bloqueada | Registrar motivo, responsável, nova tentativa ou decisão necessária. Pausa e cancelamento preservam o trabalho parcial. |

## Roteamento econômico e falhas

- Preferir scripts locais para tarefas determinísticas. Para implementação, a cadeia pode começar por Claude Code ou Codex CLI conforme configuração e disponibilidade. Preservar o executor atual quando apto. O último consumo medido não informa, sozinho, a cota disponível.
- Limite confirmado da CLI permite alternar entre as assinaturas autorizadas. Confirmar que o processo anterior encerrou, inspecionar alterações rastreadas, arquivos novos, índice e PR antes de continuar. Registrar todos os autores, inclusive quem iniciou trabalho parcial.
- Se ambas as cotas acabarem, persistir a espera até a janela informada ou aplicar intervalo crescente com teto e limite de tentativas. Respeitar pausa, cancelamento e orçamento. A retomada depende do Orquestra aberto, sem serviço em segundo plano na primeira versão. Nenhuma migração automática para API paga.
- Um 429 do sistema testado, falha de build, credencial vencida ou binário ausente exige diagnóstico próprio. Se não houver revisor elegível, aguardar. A indisponibilidade de um revisor não libera a integração.
- Ao reiniciar, validar a reserva e o processo, comparar o diretório e consultar o GitHub. Em caso de timeout após criar um PR ou pedir merge, buscar o efeito já ocorrido antes de repetir. Autoria incerta ou árvore divergente exige intervenção.

## Limites e interface

Oferecer simulação, execução supervisionada e integração automática configurável por projeto. A autorização para editar, enviar uma branch, abrir PR, integrar e publicar em produção deve ser explícita para cada escopo. Bloquear alterações nas próprias travas, segredos, permissões, migrações reais e operações destrutivas fora da política. Manter as credenciais do integrador fora do executor.

Mostrar projeto, versão, dono da tarefa, fase, última evidência, motivo da espera e próxima ação. Na linha do tempo, relacionar a tentativa que esgotou a cota ao sucessor. Permitir inspecionar diff, pausar, cancelar, retomar e abrir o PR. Notificar sobre decisão necessária, bloqueio relevante ou versão pronta. Separar integrado, disponível para teste e aceito.

Guardar apenas campos autorizados. Filtrar antes de persistir ou enviar. Excluir prompts completos, saídas brutas, credenciais, conteúdo privado e dados de usuários. Relatórios públicos usam projetos e dados fictícios.

## Piloto e critérios de liberação

Em repositório descartável, usar uma tarefa fictícia de ajuste de navegação. O primeiro agente cria um arquivo e esgota a cota. O segundo identifica o arquivo, conclui a tarefa e pede revisão independente. Um terceiro modelo deve estar disponível se ambos forem autores. Verificar que o histórico preserva as duas contribuições.

| Ensaio | Resultado esperado |
| --- | --- |
| Dois coordenadores ou reinício durante edição | Um escritor e mudanças locais preservadas |
| CLI ausente, 429 da aplicação, teste falhando | Diagnóstico correto, sem troca por cota |
| Duas cotas indisponíveis | Espera persistida, sem repetição contínua ou cobrança extra |
| Timeout após PR ou merge | Consulta remota, um único PR e um único merge |
| Revisão ausente, commit novo, base divergente ou proteção insuficiente | Integração bloqueada até nova evidência válida |
| Dados fictícios marcados como privados | Nenhum conteúdo sensível em logs, prompts enviados ou relatórios |
| Caminho completo autorizado | Um merge confirmado, resumo verificável e nenhuma publicação implícita |

Comparar revisão direta e coordenada em tarefas equivalentes. Medir minutos de intervenção, tentativas, custo por tarefa aceita, tempo em espera, regressões e duplicações. Registrar resultados reais antes de ampliar a autonomia. Este documento descreve o alvo e os ensaios previstos.
