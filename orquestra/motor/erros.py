class Parada(Exception):
    def __init__(self, mensagem="", categoria=None):
        super().__init__(mensagem)
        self.categoria = categoria


class Cancelada(Parada):
    pass


class SemCota(Exception):
    pass
