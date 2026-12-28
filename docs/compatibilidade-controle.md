# Controle local no Fluxo

O piloto reutiliza o contrato de `GET /api/projetos/{id}/fluxo`. A configuração `controle_local: true` habilita a leitura informativa por projeto.

| Comportamento | Implementação |
| --- | --- |
| Ler o registro e validar os campos | `rotas.controle_local` entrega sessão, próxima orientação, padrões e regras. O caminho vem só de `adaptador.controle` (relativo à raiz do projeto); sem ele, o controle fica indisponível. O leitor local limita o tamanho do arquivo e dos campos e bloqueia links que apontam para fora da raiz do projeto. |
| Exibir a sessão e a próxima orientação | O detalhe da etapa em Fluxo usa os campos devolvidos pela API e escapa todo texto exibido. |
| Consultar padrões e regras | A seção recolhível usa `details` e `summary` nativos. |
| Indicar indisponibilidade | Ausência ou registro inválido gera `controle: {}` quando a leitura está habilitada. Sem habilitação, a API omite o campo e o detalhe omite a seção. |
| Preservar os critérios de decisão | O controle é informativo. As autorizações seguem as regras da etapa. |
