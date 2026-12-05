from .. import github
from .roteador import projeto_ou_404


def registrar(roteador):
    @roteador.rota("GET", r"/api/projetos/(\w+)/github")
    def painel(requisicao, identificador):
        return github.painel(projeto_ou_404(identificador), forcar=requisicao.parametro("forcar") == "1")
