export const normalizar = (texto) => String(texto ?? "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
export const numero = (valor) => Number(valor || 0).toLocaleString("pt-BR");

export function tempoRelativo(segundos) {
  const diferenca = Date.now() / 1000 - segundos;
  if (diferenca < 60) return "agora";
  if (diferenca < 3600) return `há ${Math.floor(diferenca / 60)} min`;
  if (diferenca < 86400) return `há ${Math.floor(diferenca / 3600)} h`;
  return `há ${Math.floor(diferenca / 86400)} d`;
}

export function duracao(inicio, fim) {
  const total = Math.round((fim || Date.now() / 1000) - inicio);
  return total < 60 ? `${total}s` : `${Math.floor(total / 60)}min ${total % 60}s`;
}
