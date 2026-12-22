import assert from "node:assert/strict";
import { ABA_CENTRAL, ACOES_CENTRAL, buscarNaFila } from "../web/abas/central.js";
import { estado } from "../web/nucleo/estado.js";

const alvo = {querySelectorAll: () => [], contains: () => false};
globalThis.document = {querySelector: () => alvo};
estado.atual = "a";
ABA_CENTRAL.render();
assert.match(alvo.innerHTML, /primeira tarefa/);
estado.execucoes = Array.from({length:35}, (_,i) => ({
  id:String(i), titulo:"<nome>", projeto:"a", inicio:i, status:i ? "ok" : "pendente",
  tentativas:i ? [] : [{revisao:{decisao:"corrigir",motivo:"<erro>",achados:[]}}]
}));
estado.execucoes.push({projeto:"b",titulo:"outro",status:"erro"});
ABA_CENTRAL.render();
const total = () => alvo.innerHTML.match(/<article/g)?.length || 0;
assert.equal(total(),30);
ACOES_CENTRAL["mais-central"]();
assert.equal(total(),35);
ACOES_CENTRAL["filtrar-central"]({chave:"atencao"});
assert.equal(total(),1);
assert.match(alvo.innerHTML,/&lt;erro&gt;/);
assert.match(alvo.innerHTML,/Corrigir/);
assert.doesNotMatch(alvo.innerHTML,/<nome>|outro/);
ACOES_CENTRAL["limpar-central"]();
assert.match(alvo.innerHTML,/Corrigir/);
estado.execucoes.push({id:"79", inicio:22, titulo:"Autenticação", projeto:"a", agente:"Claude", status:"sem confirmação", alvo:{numero:96}});
for (const value of ["autenticacao", "claude", "#96"]) {
  buscarNaFila({target:{id:"busca-fila", value}});
  assert.equal(total(),1);
  assert.match(alvo.innerHTML,/Sem confirmação/);
}
