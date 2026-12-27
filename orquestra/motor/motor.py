import time

from . import executores
from .cota import CATEGORIA_COTA
from . import prompt as prompts
from .console import Console
from .erros import Cancelada, Parada, SemCota
from .prompt import formatar
from .registro import registrar
from .revisao import RevisaoPendente, avaliar

CONFIRMAR = "confirmar"
OK = "ok"
PULADO = "pulado"
FALHOU = "falhou"


class Motor:
    def __init__(self, projeto, console=None, simular=False, executor=None, confirmar_tudo=False):
        self.projeto = projeto
        self.console = console or Console()
        self.simular = simular
        self.executor = executor
        self.confirmar_tudo = confirmar_tudo

    def escrever(self, texto):
        self.console.escrever(texto)

    def _checar_cancelamento(self):
        if self.console.cancelada:
            raise Cancelada("Execução cancelada")

    def rodar(self, nome, argumentos=(), visitados=frozenset()):
        acao = self.projeto.acoes.get(nome)
        if not acao:
            raise Parada(f"Ação desconhecida: {nome}. Veja a lista com 'rotas'.")
        if nome in visitados:
            raise Parada(f"A ação {nome} encadeia a si mesma")
        valores = self._valores(nome, acao, list(argumentos))
        if "encadeia" in acao:
            for passo, *parametros in acao["encadeia"]:
                if passo == CONFIRMAR:
                    self._confirmar(formatar(parametros[0], valores))
                else:
                    self.rodar(passo, [formatar(p, valores) for p in parametros], visitados | {nome})
            return
        for etapa in acao.get("etapas", []):
            self._checar_cancelamento()
            self._etapa(nome, etapa, valores)

    def _valores(self, nome, acao, argumentos):
        esperados = acao.get("argumentos", [])
        if len(argumentos) < len(esperados):
            raise Parada(f"uso: {nome} " + " ".join(f"<{a}>" for a in esperados))
        valores = dict(zip(esperados, argumentos))
        if len(argumentos) > len(esperados) and esperados:
            valores[esperados[-1]] = " ".join(argumentos[len(esperados) - 1:])
        preparar = self.projeto.gancho("preparar")
        return (preparar(valores, self.projeto.raiz) or valores) if preparar else valores

    def _etapa(self, nome, etapa, valores):
        tipo = etapa["tipo"]
        if tipo == "ia":
            self._etapa_ia(nome, etapa, valores)
        elif tipo == "script":
            self._etapa_script(nome, etapa, valores)
        elif tipo == "gate":
            self._etapa_gate(etapa, valores)
        elif tipo == CONFIRMAR:
            self._confirmar(formatar(etapa["texto"], valores))
        elif tipo == "manual":
            self.escrever(f"\n✋ {formatar(etapa['texto'], valores)}")
        else:
            raise Parada(f"Tipo de etapa desconhecido: {tipo}")

    def _cadeia(self, etapa):
        nomes = [self.executor] if self.executor else etapa["executores"]
        desconhecidos = [n for n in nomes if n not in self.projeto.executores]
        if desconhecidos:
            raise Parada(f"Executor desconhecido: {', '.join(desconhecidos)}. "
                         f"Opções: {', '.join(self.projeto.executores)}")
        return nomes

    def _etapa_ia(self, nome, etapa, valores):
        contrato = etapa.get("contrato")
        if "contrato" in etapa and contrato != "revisao.v1":
            raise Parada("Contrato desconhecido")
        cadeia = self._cadeia(etapa)
        texto = prompts.montar(etapa["prompt"], valores, self.projeto.raiz)
        complemento = "" if etapa.get("saida") else self.console.complemento()
        if complemento:
            texto = f"{texto}\n\n{complemento}"
        saida = formatar(etapa["saida"], valores) if etapa.get("saida") else None
        if self.simular:
            self.escrever(f"\n▶ {nome}: {' → '.join(cadeia)}")
            for executor in cadeia:
                self.escrever(executores.descrever(executor, self.projeto.executores[executor], texto))
            return
        for executor in cadeia:
            self._checar_cancelamento()
            inicio = time.time()
            self.escrever(f"\n▶ {nome}: {executor}")
            self.console.comecar(executor)
            try:
                resultado = executores.rodar(executor, self.projeto.executores[executor], texto, self.projeto.raiz,
                                             self.console)
            except SemCota as motivo:
                self.escrever(f"\n⚠ {motivo}. Passando para o próximo executor.")
                self._tentativa(nome, executor, PULADO, categoria=CATEGORIA_COTA, motivo=str(motivo))
                continue
            except Cancelada:
                raise
            except Parada as motivo:
                self._tentativa(nome, executor, FALHOU, categoria=motivo.categoria, motivo=str(motivo),
                                segundos=round(time.time() - inicio))
                raise
            detalhes = {"segundos": round(time.time() - inicio)}
            if contrato:
                revisao = avaliar(resultado)
                detalhes["revisao"] = revisao
                self.escrever(f"Revisão {revisao['decisao']}: {revisao['motivo']}")
                for item in revisao["achados"]:
                    self.escrever(f"{item['arquivo']}:{item['linha']} — {item['problema']}")
            self._checar_cancelamento()
            self._gravar_saida(saida, resultado or "")
            self._tentativa(nome, executor, OK, **detalhes)
            if contrato and revisao["decisao"] != "aprovada":
                raise RevisaoPendente("Fluxo interrompido para análise da revisão.")
            return
        raise Parada("Nenhum executor disponível para esta etapa. Faça no Opus.")

    def _tentativa(self, acao, executor, status, **detalhes):
        registrar(self.projeto, {"acao": acao, "executor": executor, "status": status, **detalhes})
        self.console.tentativa(executor, status, **detalhes)

    def _gravar_saida(self, saida, texto):
        if not saida:
            return
        destino = self.projeto.raiz / saida
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        self.escrever(f"\n→ {saida}")

    def _etapa_script(self, nome, etapa, valores):
        comando = [formatar(p, valores) for p in etapa["comando"]]
        self.escrever(f"\n▶ {nome}: {' '.join(comando)}")
        if self.simular:
            return
        inicio = time.time()
        processo = executores.abrir(comando, self.projeto.raiz, com_entrada=False)
        codigo = executores.acompanhar(processo, self.console, lambda linha: self.escrever(linha.rstrip("\n")))
        if self.console.cancelada:
            raise Cancelada("Execução cancelada")
        registrar(self.projeto, {"acao": nome, "executor": "script", "status": OK if codigo == 0 else FALHOU,
                                 "segundos": round(time.time() - inicio)})
        if codigo != 0:
            raise Parada("O script falhou; veja a saída acima.")

    def _etapa_gate(self, etapa, valores):
        verificacao = self.projeto.gancho(etapa["verifica"])
        if verificacao is None:
            raise Parada(f"Verificação '{etapa['verifica']}' não existe no ganchos.py do projeto")
        if self.simular:
            self.escrever(f"\n⛨ {etapa['verifica']}")
            return
        if not verificacao(valores, self.projeto.raiz):
            raise Parada("⛔ " + formatar(etapa["texto"], valores))

    def _confirmar(self, texto):
        if self.simular:
            self.escrever(f"\n? {texto}")
        elif not self.confirmar_tudo and not self.console.confirmar(texto):
            raise Parada("Parado a pedido do autor.")
