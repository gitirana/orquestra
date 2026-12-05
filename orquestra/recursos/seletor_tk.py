import sys
import tkinter
from tkinter import filedialog

TITULO = "Escolha a pasta do projeto"


def escolher(inicial):
    raiz = tkinter.Tk()
    raiz.attributes("-alpha", 0.0)
    raiz.attributes("-topmost", True)
    raiz.geometry("1x1+200+200")
    raiz.lift()
    raiz.focus_force()
    raiz.update()
    escolhida = filedialog.askdirectory(parent=raiz, initialdir=inicial or None, mustexist=True, title=TITULO)
    raiz.destroy()
    return escolhida or ""


if __name__ == "__main__":
    print(escolher(sys.argv[1] if len(sys.argv) > 1 else ""), end="")
