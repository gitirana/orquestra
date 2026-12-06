class Console:
    def __init__(self):
        self.processo = None
        self.cancelada = False

    def escrever(self, texto):
        print(texto, flush=True)

    def confirmar(self, texto):
        try:
            return input(f"\n? {texto} [s/N] ").strip().lower() == "s"
        except EOFError:
            return False

    def comecar(self, executor):
        pass

    def tentativa(self, executor, status, **detalhes):
        pass

    def uso(self, dados):
        pass

    def complemento(self):
        return ""
