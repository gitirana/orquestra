const CABECALHO_TOKEN = "X-Orquestra-Token";

export async function api(caminho, opcoes = {}) {
  const resposta = await fetch(caminho, {
    method: opcoes.metodo || "GET",
    headers: { "Content-Type": "application/json", [CABECALHO_TOKEN]: window.TOKEN },
    body: opcoes.corpo === undefined ? undefined : JSON.stringify(opcoes.corpo),
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw Object.assign(new Error(dados.erro || resposta.statusText), { status: resposta.status });
  return dados;
}
