# Revisão supervisionada

[Abrir o design no Figma](https://www.figma.com/design/zRCfkLHPUveUha4OBHhtIF/Orquestra?node-id=1-2) · Os registros mostrados nos três quadros são ilustrativos.

## Operação

A Central abre com o projeto selecionado. Ela agrupa execuções em Exigem atenção, Em curso e Encerradas. Abra o motivo para conferir achados ou selecione a linha para consultar o log. A contagem considera execuções recentes, inclusive tentativas antigas. A tela mostra 30 registros por vez. A leitura do histórico mantém apenas as últimas 2.000 linhas na fila de entrada.

## Piloto local

O piloto usa Python 3.10+, Git e Claude Code autenticado. A configuração normal do projeto permanece intacta. Use uma cópia Git do Orquestra com HEAD e uma alteração rastreada conhecida, sem segredos. O diff será enviado ao provedor ao executar a auditoria real. Arquivos novos sem rastreamento ficam fora da análise.

1. Execute `python -m unittest discover tests`. Para o teste de interface use `node tests/central.mjs` com Node 22.23 ou superior.
2. Confira a configuração com `python -m orquestra.motor auditar --rotas docs/auditoria.json --simular`. A simulação monta o contexto local sem chamar o modelo.
3. Para usar a interface, execute `python app.py` e informe `docs/auditoria.json` como caminho de rotas do projeto de teste. Em Fluxo, selecione auditar. A CLI equivalente é `python -m orquestra.motor auditar --rotas docs/auditoria.json`. Apenas as execuções iniciadas pelo painel aparecem na Central.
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

Vincular resultados ao SHA e ao executor, registrar transições em SQLite e isolar alterações por worktree antes de habilitar correção automática. Exigir revisão independente e CI verde. No Buffd, criar uma rota separada para o diff do PR 96. Comparar tempo até a decisão, intervenções e regressões no mesmo commit.
