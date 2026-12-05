from .. import cerebro
from .roteador import projeto_ou_404


def _numero(texto):
    return int(texto) if texto.isdigit() else None


def registrar(roteador):
    @roteador.rota("GET", r"/api/projetos/(\w+)/cerebro")
    def listar(requisicao, identificador):
        return cerebro.listar(projeto_ou_404(identificador))

    @roteador.rota("POST", r"/api/projetos/(\w+)/cerebro")
    def salvar(requisicao, identificador):
        projeto_ou_404(identificador)
        return cerebro.salvar(identificador, requisicao.corpo)

    @roteador.rota("DELETE", r"/api/projetos/(\w+)/cerebro/(\w+)")
    def remover(requisicao, identificador, registro):
        projeto_ou_404(identificador)
        cerebro.remover(identificador, registro)
        return {"ok": True}

    @roteador.rota("GET", r"/api/projetos/(\w+)/cerebro/contexto")
    def contexto(requisicao, identificador):
        projeto_ou_404(identificador)
        return {"texto": cerebro.contexto(identificador, _numero(requisicao.parametro("numero", "")))}
