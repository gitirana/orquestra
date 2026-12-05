LIMITE_LEITURA = 200_000


def ler(arquivo):
    try:
        if arquivo.is_file() and arquivo.stat().st_size <= LIMITE_LEITURA:
            return arquivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return ""
