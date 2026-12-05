import base64
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from . import processos

PASTA = Path(os.environ.get("ORQUESTRA_DADOS") or Path.home() / ".orquestra")
_trava = threading.Lock()

FERRAMENTAS_EDICAO = ("Read Edit Write Grep Glob Bash(git *) Bash(gh *) Bash(bash scripts/*) "
                      "Bash(python scripts/*) Bash(npm *) Bash(melos *) Bash(dart *) Bash(flutter *)")
FERRAMENTAS_LEITURA = ("Read Grep Glob Bash(git diff*) Bash(git log*) Bash(git show*) Bash(gh pr view*) "
                       "Bash(gh pr diff*) Bash(gh pr checks*) Bash(gh issue view*)")

AGENTES_PADRAO = {
    "claude": {
        "rotulo": "Claude Code",
        "comando_edicao": ["claude", "-p", "{modelo}", "--output-format", "stream-json", "--verbose",
                           "--permission-mode", "acceptEdits", "--allowedTools", FERRAMENTAS_EDICAO],
        "comando_leitura": ["claude", "-p", "{modelo}", "--output-format", "stream-json", "--verbose",
                            "--allowedTools", FERRAMENTAS_LEITURA],
        "args_modelo": ["--model", "{modelo}"],
        "modelos": ["haiku", "sonnet", "opus"],
        "formato": "claude-stream",
        "fallback": [],
    },
    "codex": {
        "rotulo": "Codex CLI",
        "comando_edicao": ["codex", "exec", "{modelo}", "--full-auto", "-"],
        "comando_leitura": ["codex", "exec", "{modelo}", "--sandbox", "read-only", "-"],
        "args_modelo": ["-m", "{modelo}"],
        "modelos": ["padrão"],
        "formato": "texto",
        "fallback": ["agy", "claude:haiku"],
    },
    "agy": {
        "rotulo": "Antigravity CLI",
        "comando_edicao": ["agy", "-p", "--input-format", "text", "--add-dir", ".",
                           "--dangerously-skip-permissions", "--print-timeout", "20m"],
        "comando_leitura": ["agy", "-p", "--input-format", "text", "--add-dir", ".", "--print-timeout", "20m"],
        "args_modelo": [],
        "modelos": ["padrão"],
        "formato": "texto",
        "fallback": ["claude:haiku"],
    },
}


def ler_json(nome, padrao):
    arquivo = PASTA / nome
    if not arquivo.exists():
        return padrao
    return json.loads(arquivo.read_text(encoding="utf-8"))


def arquivo_do_projeto(pasta, projeto_id):
    if not re.fullmatch(r"\w+", projeto_id or ""):
        raise ValueError("Projeto inválido")
    return f"{pasta}/{projeto_id}.json"


def gravar_json(nome, dados):
    (PASTA / nome).parent.mkdir(parents=True, exist_ok=True)
    temporario = PASTA / f"{nome}.tmp"
    temporario.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporario.replace(PASTA / nome)


def remover_json(nome):
    (PASTA / nome).unlink(missing_ok=True)


def agentes():
    return ler_json("agentes.json", AGENTES_PADRAO)


def salvar_agentes(dados):
    if not isinstance(dados, dict) or not dados:
        raise ValueError("A configuração precisa ser um objeto com pelo menos um agente")
    for nome, agente in dados.items():
        for campo in ("comando_edicao", "comando_leitura", "modelos"):
            if not isinstance(agente.get(campo), list) or not agente[campo]:
                raise ValueError(f"{nome}: '{campo}' precisa ser uma lista não vazia")
    gravar_json("agentes.json", dados)
    return dados


def projetos():
    return ler_json("projetos.json", [])


def projeto(identificador):
    return next((p for p in projetos() if p["id"] == identificador), None)


def _normalizar(dados):
    nome = (dados.get("nome") or "").strip()
    caminho = (dados.get("caminho") or "").strip()
    if not nome or not caminho:
        raise ValueError("Nome e pasta do projeto são obrigatórios")
    github = dados.get("projeto_github") or {}
    numero = str(github.get("numero") or "").strip()
    return {
        "id": dados.get("id") or uuid.uuid4().hex[:8],
        "nome": nome,
        "caminho": caminho,
        "repositorio": (dados.get("repositorio") or "").strip().removeprefix("https://github.com/").strip("/"),
        "projeto_github": {"dono": (github.get("dono") or "").strip(), "numero": numero} if numero else None,
        "rotas": (dados.get("rotas") or "").strip(),
        "links": [{"rotulo": (l.get("rotulo") or l.get("url") or "").strip(), "url": l["url"].strip()}
                  for l in dados.get("links") or [] if (l.get("url") or "").strip()],
        "ferramentas": [f.strip() for f in dados.get("ferramentas") or [] if f.strip()],
        "notas": (dados.get("notas") or "").strip(),
    }


def _mesma_pasta(a, b):
    return os.path.normcase(os.path.abspath(os.path.expanduser(a))).rstrip("\\/") == \
        os.path.normcase(os.path.abspath(os.path.expanduser(b))).rstrip("\\/")


def _conflito(novo, lista):
    for outro in lista:
        if outro["id"] == novo["id"]:
            continue
        if _mesma_pasta(outro["caminho"], novo["caminho"]):
            return f"Essa pasta já está cadastrada no projeto \"{outro['nome']}\""
        if novo["repositorio"] and outro.get("repositorio", "").lower() == novo["repositorio"].lower():
            return f"O repositório {novo['repositorio']} já está cadastrado no projeto \"{outro['nome']}\""
    return None


def salvar_projeto(dados):
    novo = _normalizar(dados)
    with _trava:
        lista = projetos()
        conflito = _conflito(novo, lista)
        if conflito:
            raise ValueError(conflito)
        indice = next((i for i, p in enumerate(lista) if p["id"] == novo["id"]), None)
        if indice is None:
            lista.append(novo)
        else:
            lista[indice] = novo
        gravar_json("projetos.json", lista)
    return novo


def remover_projeto(identificador):
    with _trava:
        gravar_json("projetos.json", [p for p in projetos() if p["id"] != identificador])


SELETOR_TK = """import sys, tkinter
from tkinter import filedialog
raiz = tkinter.Tk()
raiz.attributes('-alpha', 0.0)
raiz.attributes('-topmost', True)
raiz.geometry('1x1+200+200')
raiz.lift()
raiz.focus_force()
raiz.update()
escolhida = filedialog.askdirectory(parent=raiz, initialdir=sys.argv[1] or None, mustexist=True,
                                    title='Escolha a pasta do projeto')
raiz.destroy()
print(escolhida or '', end='')
"""

SELETOR_WINDOWS_CS = r"""
using System;
using System.Runtime.InteropServices;
public static class SeletorDePasta {
    [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
    private class FileOpenDialog {}
    [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFileDialog {
        [PreserveSig] int Show(IntPtr parent);
        void SetFileTypes(uint quantidade, IntPtr tipos);
        void SetFileTypeIndex(uint indice);
        void GetFileTypeIndex(out uint indice);
        void Advise(IntPtr eventos, out uint cookie);
        void Unadvise(uint cookie);
        void SetOptions(uint opcoes);
        void GetOptions(out uint opcoes);
        void SetDefaultFolder(IShellItem item);
        void SetFolder(IShellItem item);
        void GetFolder(out IShellItem item);
        void GetCurrentSelection(out IShellItem item);
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string nome);
        void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string nome);
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string titulo);
        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string rotulo);
        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string rotulo);
        void GetResult(out IShellItem item);
    }
    [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IShellItem {
        void BindToHandler(IntPtr contexto, ref Guid manipulador, ref Guid interfaceId, out IntPtr resultado);
        void GetParent(out IShellItem pai);
        void GetDisplayName(uint tipo, [MarshalAs(UnmanagedType.LPWStr)] out string nome);
    }
    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    private static extern void SHCreateItemFromParsingName(string caminho, IntPtr contexto, ref Guid interfaceId, out IShellItem item);

    public static string Escolher(IntPtr dono, string inicial, string titulo) {
        IFileDialog dialogo = (IFileDialog)new FileOpenDialog();
        dialogo.SetOptions(0x20 | 0x40 | 0x800);
        dialogo.SetTitle(titulo);
        dialogo.SetOkButtonLabel("Selecionar pasta");
        if (!string.IsNullOrEmpty(inicial) && System.IO.Directory.Exists(inicial)) {
            Guid interfaceId = new Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE");
            IShellItem pasta;
            SHCreateItemFromParsingName(inicial, IntPtr.Zero, ref interfaceId, out pasta);
            dialogo.SetFolder(pasta);
        }
        if (dialogo.Show(dono) != 0) return "";
        IShellItem resultado;
        dialogo.GetResult(out resultado);
        string caminho;
        resultado.GetDisplayName(0x80058000, out caminho);
        return caminho;
    }
}
"""

SELETOR_WINDOWS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$dono = New-Object System.Windows.Forms.Form -Property @{
    TopMost = $true; ShowInTaskbar = $false; Opacity = 0; StartPosition = 'CenterScreen'; Width = 1; Height = 1
}
$dono.Show()
$dono.Activate()
try {
    Add-Type -TypeDefinition $env:ORQUESTRA_SELETOR_CS
    $caminho = [SeletorDePasta]::Escolher($dono.Handle, $env:ORQUESTRA_INICIAL, 'Escolha a pasta do projeto')
} catch {
    $dialogo = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialogo.Description = 'Escolha a pasta do projeto'
    $dialogo.SelectedPath = $env:ORQUESTRA_INICIAL
    $caminho = if ($dialogo.ShowDialog($dono) -eq 'OK') { $dialogo.SelectedPath } else { '' }
}
$dono.Close()
[Console]::Out.Write($caminho)
"""


def _comando_seletor(inicial):
    if os.name == "nt" and processos.existe("powershell"):
        codificado = base64.b64encode(SELETOR_WINDOWS.encode("utf-16-le")).decode("ascii")
        ambiente = dict(os.environ, ORQUESTRA_INICIAL=inicial, ORQUESTRA_SELETOR_CS=SELETOR_WINDOWS_CS)
        return ["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-EncodedCommand", codificado], ambiente
    return [sys.executable, "-c", SELETOR_TK, inicial], None


def escolher_pasta(inicial=""):
    if not inicial or not Path(inicial).expanduser().is_dir():
        caminhos = [Path(p["caminho"]) for p in projetos() if Path(p["caminho"]).is_dir()]
        inicial = str(caminhos[-1].parent) if caminhos else str(Path.home())
    comando, ambiente = _comando_seletor(inicial)
    try:
        resultado = subprocess.run(processos.resolver(comando), capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=900, creationflags=processos.SEM_JANELA, env=ambiente)
    except subprocess.TimeoutExpired:
        return {"caminho": ""}
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or "").strip().splitlines()[-1:] or [""]
        raise ValueError(f"Não foi possível abrir o seletor de pastas. {detalhe[0]}".strip())
    escolhida = resultado.stdout.strip()
    return {"caminho": str(Path(escolhida)) if escolhida else ""}
