from .. import documentacao
from .roteador import projeto_ou_404


def registrar(roteador):
    @roteador.rota("GET", r"/api/projetos/(\w+)/documentacao")
    def listar(requisicao, identificador):
        return documentacao.listar(projeto_ou_404(identificador))

    @roteador.rota("GET", r"/api/projetos/(\w+)/documentacao/arquivo")
    def abrir(requisicao, identificador):
        return documentacao.abrir(projeto_ou_404(identificador), requisicao.parametro("caminho"))
