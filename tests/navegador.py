import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def chamar(caminho, dados=None):
    corpo = json.dumps(dados).encode() if dados is not None else None
    pedido = Request("http://127.0.0.1:9515" + caminho, corpo, {"Content-Type": "application/json"})
    with urlopen(pedido, timeout=20) as resposta:
        return json.load(resposta)["value"]


def aguardar(consulta, etapa):
    for _ in range(80):
        try:
            if consulta():
                return
        except URLError:
            pass
        time.sleep(0.15)
    raise RuntimeError(etapa)


def testar(sessao, pasta):
    def executar(script, *args):
        return chamar(sessao + "/execute/sync", {"script": script, "args": args})

    def clicar(seletor):
        aguardar(lambda: executar("return !!document.querySelector(arguments[0])", seletor), seletor)
        executar("document.querySelector(arguments[0]).click()", seletor)

    def preencher(seletor, valor):
        executar("const el=document.querySelector(arguments[0]); el.value=arguments[1];"
                 "el.dispatchEvent(new Event('input', {bubbles:true}))", seletor, valor)

    def captura(nome):
        Path(nome + ".png").write_bytes(base64.b64decode(chamar(sessao + "/screenshot")))

    chamar(sessao + "/url", {"url": "http://127.0.0.1:8765/"})
    clicar('#principal [data-acao="novo-projeto"]')
    preencher('[name="caminho"]', pasta)
    preencher('[name="nome"]', "Projeto piloto")
    clicar("#salvar-projeto")
    aguardar(lambda: executar("return document.body.innerText.includes('Projeto local cadastrado')"), "Cadastro")
    captura("inicio")
    clicar('#conteudo [data-aba="uso"]')
    aguardar(lambda: executar("return !!document.querySelector('#orcamento')"), "Uso")
    preencher('#orcamento input', "3")
    clicar("#orcamento button")
    aguardar(lambda: executar("return document.body.innerText.includes('3 chamadas disponíveis')"), "Salvar limite")
    chamar(sessao + "/refresh", {})
    clicar('#conteudo [data-aba="uso"]')
    aguardar(lambda: executar("return document.querySelector('#orcamento input')?.value === '3'"), "Persistência")
    captura("uso")
    chamar(sessao + "/goog/cdp/execute", {"cmd": "Emulation.setDeviceMetricsOverride",
                                            "params": {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True}})
    aguardar(lambda: executar("return innerWidth <= 410"), "Largura móvel")
    captura("movel")
    if executar("return document.documentElement.scrollWidth > innerWidth"):
        raise RuntimeError("Rolagem horizontal no celular")


def principal():
    with tempfile.TemporaryDirectory() as pasta:
        ambiente = dict(os.environ, ORQUESTRA_DADOS=pasta)
        servidor = subprocess.Popen([sys.executable, "app.py", "--sem-navegador"], env=ambiente)
        try:
            with subprocess.Popen(["chromedriver", "--port=9515"]) as driver:
                try:
                    aguardar(lambda: chamar("/status")["ready"], "ChromeDriver")
                    opcoes = {"goog:chromeOptions": {"args": ["--headless=new", "--window-size=1366,900"]}}
                    dados = chamar("/session", {"capabilities": {"alwaysMatch": opcoes}})
                    sessao = "/session/" + dados["sessionId"]
                    try:
                        testar(sessao, pasta)
                    finally:
                        urlopen(Request("http://127.0.0.1:9515" + sessao, method="DELETE"), timeout=10).close()
                finally:
                    driver.terminate()
        finally:
            servidor.terminate()
            servidor.wait(timeout=10)


if __name__ == "__main__":
    principal()
