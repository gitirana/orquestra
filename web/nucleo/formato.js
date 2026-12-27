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
  if (total < 60) return `${total} s`;
  if (total < 3600) return `${Math.floor(total / 60)} min${total % 60 ? ` ${total % 60} s` : ""}`;
  return `${Math.floor(total / 3600)} h ${Math.floor((total % 3600) / 60)} min`;
}

export function hora(segundos) {
  return new Date(segundos * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

export function quando(segundos) {
  const data = new Date(segundos * 1000);
  if (data.toDateString() === new Date().toDateString()) return `hoje às ${hora(segundos)}`;
  return `${data.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} às ${hora(segundos)}`;
}

const POR_EXTENSO = ["Nenhuma", "Uma", "Duas", "Três", "Quatro", "Cinco", "Seis", "Sete", "Oito", "Nove"];
export const quantidade = (valor) => POR_EXTENSO[valor] || String(valor);
export const plural = (valor, um, varios) => `${valor} ${valor === 1 ? um : varios}`;
