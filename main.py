#!/usr/bin/env python3
"""
main_cli.py — Interface de linha de comando para o sistema de medição de anúncios.

Toda a lógica de negócio é importada diretamente do main.py existente.
Este arquivo apenas remove a camada Tkinter e expõe os mesmos fluxos
via subcomandos argparse, adequados para execução em servidor/SSH/Docker.

Uso:
    python main_cli.py <subcomando> [opções]

Subcomandos:
    buscar      Busca imagem/PDF de anúncio dentro de um PDF principal
    texto       Busca texto livre dentro de um PDF principal
    listar      Lista todos os anúncios identificados em um PDF
    autores     Extrai autores/jornalistas de um PDF
    api         Compara dimensões de PDFs de anúncios contra a API A Tarde
    ocr         Executa OCR em imagem ou em página de PDF e imprime o texto
    medir       Mede dimensões de um PDF de anúncio (colunagem) sem API

Execute  python main_cli.py <subcomando> --help  para ver os parâmetros de cada um.
"""

import sys       # pra poder usar sys.exit() e manipular módulos no sys.modules
import os        # importei por precaução; pode ser que não use diretamente aqui
import json      # converte dicionários Python em JSON (formato de saída do programa)
import argparse  # biblioteca padrão pra criar CLIs com subcomandos e --help automático
import threading # rodo as funções pesadas do main.py em threads pra não travar o terminal
from pathlib import Path  # jeito mais moderno de manipular caminhos de arquivo


# ─────────────────────────────────────────────────────────────────────────────
#  Importação do núcleo de negócio (main.py, sem executar a GUI)
#  Patchamos as dependências Tkinter antes de importar para que o import
#  não falhe em ambientes sem display.
# ─────────────────────────────────────────────────────────────────────────────

# Stub mínimo de tkinter para satisfazer referências de módulo no topo do main.py
# sem inicializar nenhuma janela.
import types as _types

def _make_tk_stub():
    """Cria um módulo stub de tkinter que não faz nada (para importação headless)."""
    # um "stub" é uma casca vazia — cria o módulo na memória sem inicializar janela nenhuma
    # aprendi essa técnica pra mockar dependências que não queremos carregar de verdade
    tk_stub = _types.ModuleType("tkinter")
    # constantes que o tkinter define como strings simples
    # o main.py usa elas (ex: tkinter.END, tkinter.WORD), então preciso definir aqui
    # senão dá AttributeError quando o Python tenta importar o módulo
    tk_stub.END = "end"
    tk_stub.WORD = "word"
    tk_stub.NORMAL = "normal"
    tk_stub.DISABLED = "disabled"
    tk_stub.HORIZONTAL = "horizontal"
    tk_stub.VERTICAL = "vertical"
    tk_stub.BOTH = "both"
    tk_stub.LEFT = "left"
    tk_stub.RIGHT = "right"
    tk_stub.TOP = "top"
    tk_stub.BOTTOM = "bottom"
    tk_stub.X = "x"
    tk_stub.Y = "y"
    tk_stub.N = "n"
    tk_stub.NW = "nw"
    tk_stub.NE = "ne"
    tk_stub.W = "w"
    tk_stub.E = "e"
    tk_stub.S = "s"
    tk_stub.FLAT = "flat"
    tk_stub.RIDGE = "ridge"
    tk_stub.RAISED = "raised"
    tk_stub.SUNKEN = "sunken"
    tk_stub.GROOVE = "groove"
    tk_stub.SOLID = "solid"
    tk_stub.CENTER = "center"
    tk_stub.SINGLE = "single"
    tk_stub.BROWSE = "browse"
    tk_stub.MULTIPLE = "multiple"
    tk_stub.EXTENDED = "extended"

    class _Noop:
        """Widget/objeto genérico que silenciosamente aceita qualquer chamada."""
        # essa classe é tipo uma armadilha: qualquer coisa que chamar nela,
        # ela finge que fez e retorna ela mesma — assim o main.py não quebra
        def __init__(self, *a, **kw): pass          # aceita qualquer parâmetro no construtor
        def __call__(self, *a, **kw): return self   # se chamar como função, retorna self
        def __getattr__(self, name): return self    # qualquer atributo acessado retorna self
        def __setattr__(self, name, value): pass    # ignora silenciosamente qualquer atribuição
        def __iter__(self): return iter([])         # iteração retorna lista vazia
        def __bool__(self): return False            # valor booleano é sempre False

    # Classes base comuns do tkinter
    for _name in [
        "Tk", "Frame", "Label", "Button", "Entry", "Text", "Canvas",
        "Scrollbar", "Scale", "Checkbutton", "Radiobutton", "Listbox",
        "OptionMenu", "LabelFrame", "PanedWindow", "Spinbox", "Menu",
        "Toplevel", "StringVar", "IntVar", "DoubleVar", "BooleanVar",
        "PhotoImage", "BitmapImage",
    ]:
        setattr(tk_stub, _name, _Noop)

    def _filedialog_stub(*a, **kw): return ""
    def _messagebox_stub(*a, **kw): return None

    filedialog_mod = _types.ModuleType("tkinter.filedialog")
    filedialog_mod.askopenfilename  = _filedialog_stub
    filedialog_mod.askopenfilenames = lambda *a, **kw: []
    filedialog_mod.asksaveasfilename = _filedialog_stub
    filedialog_mod.askdirectory = _filedialog_stub

    messagebox_mod = _types.ModuleType("tkinter.messagebox")
    for _fn in ["showinfo", "showwarning", "showerror", "askquestion",
                "askyesno", "askokcancel", "askretrycancel"]:
        setattr(messagebox_mod, _fn, _messagebox_stub)

    ttk_mod = _types.ModuleType("tkinter.ttk")
    for _name in ["Notebook", "Combobox", "Treeview", "Progressbar",
                  "Separator", "Style", "Frame", "Label"]:
        setattr(ttk_mod, _name, _Noop)

    tk_stub.filedialog = filedialog_mod
    tk_stub.messagebox = messagebox_mod
    tk_stub.ttk = ttk_mod

    return tk_stub, filedialog_mod, messagebox_mod, ttk_mod


_tk_stub, _filedialog_stub_mod, _messagebox_stub_mod, _ttk_stub = _make_tk_stub()
# registro os módulos fake no sys.modules ANTES de importar o main.py
# assim quando o main.py fizer "import tkinter", Python vai pegar o stub e não o real
sys.modules["tkinter"]            = _tk_stub
sys.modules["tkinter.filedialog"] = _filedialog_stub_mod
sys.modules["tkinter.messagebox"] = _messagebox_stub_mod
sys.modules["tkinter.ttk"]        = _ttk_stub

# Agora importa o core do main.py sem disparar a GUI
_HERE = Path(__file__).parent
sys.path.insert(0, str(_HERE))

# Suprime a verificação de dependências que usa messagebox
import importlib as _importlib

# agora sim importa o main.py — o tkinter já está substituído pelo stub acima
try:
    import main as _core
except SystemExit:
    # se o main.py chamar sys.exit() por causa de dependência faltando,
    # a gente captura aqui e mostra uma mensagem útil ao invés de só travar
    _faltando = []
    for _mod, _pip in [
        ("fitz", "PyMuPDF"), ("PIL", "Pillow"), ("cv2", "opencv-python-headless"),
        ("imagehash", "imagehash"), ("skimage", "scikit-image"),
        ("numpy", "numpy"), ("pytesseract", "pytesseract"),
    ]:
        try:
            __import__(_mod)
        except ImportError:
            _faltando.append(_pip)
    print("ERRO: Dependências ausentes. Instale com:", file=sys.stderr)
    print(f"  pip install {' '.join(_faltando)}", file=sys.stderr)
    sys.exit(1)

# atalhos — em vez de ficar escrevendo _core.buscar_imagem_no_pdf toda hora,
# crio variáveis locais que apontam pras mesmas funções (sem copiar, só referencia)
buscar_imagem_no_pdf    = _core.buscar_imagem_no_pdf
buscar_texto_no_pdf     = _core.buscar_texto_no_pdf
listar_todos_anuncios   = _core.listar_todos_anuncios
extrair_todos_autores_pdf = _core.extrair_todos_autores_pdf
verificar_pdfs_api      = _core.verificar_pdfs_api
_medir_pdf_dimensoes    = _core._medir_pdf_dimensoes
_consultar_api          = _core._consultar_api
_extrair_id_do_nome     = _core._extrair_id_do_nome
ocr_de_pil              = _core.ocr_de_pil
ocr_da_imagem           = _core.ocr_da_imagem
gerar_pdf_marcado       = _core.gerar_pdf_marcado
JORNAIS_CADASTRADOS     = _core.JORNAIS_CADASTRADOS
METODOS                 = _core.METODOS
scraping_autores_ia     = _core.scraping_autores_ia
extrair_autores_ataarde = _core.extrair_autores_ataarde
_URL_BASE_API_DEFAULT   = _core._URL_BASE_API_DEFAULT

from PIL import Image


# ─────────────────────────────────────────────────────────────────────────────
#  Utilitários de saída
# ─────────────────────────────────────────────────────────────────────────────

def _print_progresso(atual, total, info=""):
    """Barra de progresso inline para terminal."""
    # divide atual por total pra saber o percentual (0.0 a 1.0)
    # o 'if total else 0' evita ZeroDivisionError quando total é 0
    pct = atual / total if total else 0
    largura = 40  # barra com 40 caracteres de largura
    preenchido = int(largura * pct)  # quantos blocos cheios mostrar
    barra = "█" * preenchido + "░" * (largura - preenchido)  # monta a string visual
    sufixo = f"  {str(info)[:40]}" if info else ""  # limita o texto extra a 40 chars
    # o \r faz o cursor voltar pro começo da linha, sobrescrevendo a barra anterior
    print(f"\r[{barra}] {atual}/{total}{sufixo}", end="", flush=True)
    if atual >= total:
        print()  # nova linha ao concluir — sem isso o próximo print fica colado


def _titulo(texto):
    print(f"\n{'─' * 60}")
    print(f"  {texto}")
    print(f"{'─' * 60}")


def _info(chave, valor):
    print(f"  {chave:<22}: {valor}")


def _ok(texto):
    # ✔ = deu certo
    print(f"  ✔  {texto}")


def _erro(texto):
    # erros vão pro stderr — assim dá pra redirecionar separado do stdout no terminal
    print(f"  ✖  {texto}", file=sys.stderr)


def _aviso(texto):
    # aviso = não é erro fatal, mas o usuário precisa saber
    print(f"  ⚠  {texto}")


def _saida_json(dados, arquivo=None):
    # ensure_ascii=False mantém acentos português no JSON (sem virar \u00e9 etc.)
    # indent=2 deixa o JSON indentado e legível por humanos
    texto = json.dumps(dados, ensure_ascii=False, indent=2)
    if arquivo:
        p = Path(arquivo)
        # verifico se o usuário passou uma pasta por engano (acontece muito)
        if p.is_dir():
            _erro(f"'{arquivo}' é uma pasta. Informe o caminho completo do arquivo, ex: {arquivo}\\resultado.json")
            return
        try:
            p.write_text(texto, encoding="utf-8")
            _ok(f"JSON salvo em: {arquivo}")
        except PermissionError:
            # no Windows isso acontece quando o arquivo está aberto em outro programa
            _erro(f"Sem permissão para escrever em: {arquivo}")
        except OSError as e:
            _erro(f"Erro ao salvar JSON: {e}")
    else:
        # se não passou arquivo, imprime o JSON direto no terminal
        print(texto)


# ─────────────────────────────────────────────────────────────────────────────
#  Resolução de jornal
# ─────────────────────────────────────────────────────────────────────────────

def _resolver_jornal(nome_jornal):
    """Retorna o dict do jornal ou encerra com mensagem clara."""
    # .get() retorna None se a chave não existir (mais seguro que [] que dá KeyError)
    jornal = JORNAIS_CADASTRADOS.get(nome_jornal)
    if jornal is None:
        # jornal não encontrado — mostro a lista completa pra ajudar o usuário
        _erro(f"Jornal '{nome_jornal}' não cadastrado.")
        print("  Jornais disponíveis:")
        for k in JORNAIS_CADASTRADOS:
            print(f"    • {k}")
        sys.exit(1)  # código 1 = encerramento por erro
    return jornal


# ─────────────────────────────────────────────────────────────────────────────
#  Carregamento de imagens de busca
# ─────────────────────────────────────────────────────────────────────────────

def _carregar_imagens(caminhos):
    """Carrega lista de imagens PIL a partir de arquivos de imagem ou PDFs."""
    imgs = []  # lista que vai acumulando todas as imagens carregadas
    for caminho in caminhos:
        p = Path(caminho)
        if not p.exists():
            _erro(f"Arquivo não encontrado: {caminho}")
            sys.exit(1)
        if p.suffix.lower() == ".pdf":
            # se for PDF, renderiza cada página como imagem usando PyMuPDF (fitz)
            import fitz
            doc = fitz.open(str(p))
            for idx in range(len(doc)):
                import fitz as _fitz
                # Matrix(2.0, 2.0) dobra a resolução — sem isso a imagem fica pequena/borrada
                mat = _fitz.Matrix(2.0, 2.0)
                pix = doc[idx].get_pixmap(matrix=mat, alpha=False)  # renderiza a página
                # converte o formato do fitz pra PIL Image (que o main.py sabe processar)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                imgs.append(img)
                print(f"    Página {idx + 1} do PDF {p.name} carregada ({img.width}×{img.height}px)")
            doc.close()
        else:
            try:
                # .convert("RGB") normaliza: remove canal alpha e garante formato padrão
                img = Image.open(str(p)).convert("RGB")
                imgs.append(img)
                print(f"    Imagem {p.name} carregada ({img.width}×{img.height}px)")
            except Exception as exc:
                _erro(f"Não foi possível abrir {caminho}: {exc}")
                sys.exit(1)
    if not imgs:
        _erro("Nenhuma imagem de busca carregada.")
        sys.exit(1)
    return imgs


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: buscar
# ─────────────────────────────────────────────────────────────────────────────

def cmd_buscar(args):
    """Busca imagem/PDF de anúncio dentro de um PDF principal."""
    _titulo("BUSCA DE ANÚNCIO POR IMAGEM")

    pdf = args.pdf
    if not Path(pdf).exists():
        _erro(f"PDF não encontrado: {pdf}")
        sys.exit(1)

    metodo = args.metodo
    if metodo not in METODOS:
        _erro(f"Método inválido: {metodo}. Use: {', '.join(METODOS)}")
        sys.exit(1)

    limiar = args.limiar
    _info("PDF principal", pdf)
    _info("Anúncios de busca", ", ".join(args.anuncio))
    _info("Método de comparação", metodo)
    _info("Limiar de score", limiar)

    print("\n  Carregando imagens de busca…")
    imagens = _carregar_imagens(args.anuncio)
    funcao = METODOS[metodo]

    resultado = {}  # dict vazio que será preenchido quando o callback for chamado
    evento = threading.Event()  # "flag" para saber quando o processamento terminou

    def cb_progresso(atual, total, pagina):
        # esse callback é chamado pelo main.py a cada página processada
        _print_progresso(atual, total, f"pág. {pagina}")

    def cb_resultado(**kw):
        # quando terminar, o main.py chama esse callback com os resultados
        resultado.update(kw)
        evento.set()  # "avisa" que terminou — libera o evento.wait() abaixo

    print("\n  Buscando…")
    t = threading.Thread(
        target=buscar_imagem_no_pdf,
        args=(pdf, imagens, funcao, limiar, cb_progresso, cb_resultado),
        daemon=True  # daemon=True: a thread morre junto com o processo principal
    )
    t.start()
    evento.wait()  # bloqueia aqui até cb_resultado chamar evento.set()

    if resultado.get("erro"):
        _erro(resultado["erro"])
        sys.exit(1)

    matches = resultado.get("matches", [])
    melhor  = resultado.get("melhor_score", 0.0)
    total_p = resultado.get("total", 0)

    _titulo(f"RESULTADO — {len(matches)} ocorrência(s) encontrada(s)")
    _info("Melhor score", f"{melhor:.1%}")
    _info("Páginas varridas", total_p)

    saida_matches = []
    for i, m in enumerate(matches, 1):
        print(f"\n  [{i}] Pág. {m['pagina']}  score={m['score']:.1%}  "
              f"fonte={m.get('fonte','?')}")
        _info("    posição", f"x={m['x_cm']:.2f}cm  y={m['y_cm']:.2f}cm")
        _info("    dimensão", f"{m['w_cm']:.2f}cm × {m['h_cm']:.2f}cm")
        saida_matches.append({
            "pagina": m["pagina"],
            "score":  round(m["score"], 4),
            "fonte":  m.get("fonte"),
            "x_cm":   m["x_cm"],
            "y_cm":   m["y_cm"],
            "w_cm":   m["w_cm"],
            "h_cm":   m["h_cm"],
            "pag_w":  m["pag_w"],
            "pag_h":  m["pag_h"],
        })

    if args.json:
        _saida_json({"total_paginas": total_p, "melhor_score": melhor,
                     "ocorrencias": saida_matches}, args.json)

    # Gera PDF marcado se solicitado
    if args.marcar and matches:
        marcacoes = [{"pagina": m["pagina"], "x_cm": m["x_cm"], "y_cm": m["y_cm"],
                      "w_cm": m["w_cm"], "h_cm": m["h_cm"]} for m in matches]
        gerar_pdf_marcado(pdf, marcacoes, args.marcar)
        _ok(f"PDF marcado salvo em: {args.marcar}")

    if not matches:
        _aviso("Nenhuma ocorrência encontrada acima do limiar.")
        if melhor > 0:
            _info("Score máximo encontrado", f"{melhor:.1%} (abaixo do limiar {limiar:.1%})")


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: texto
# ─────────────────────────────────────────────────────────────────────────────

def cmd_texto(args):
    """Busca texto livre dentro de um PDF principal."""
    _titulo("BUSCA POR TEXTO")

    pdf = args.pdf
    if not Path(pdf).exists():
        _erro(f"PDF não encontrado: {pdf}")
        sys.exit(1)

    _info("PDF principal", pdf)
    _info("Texto de busca", args.texto)
    _info("Limiar de score", args.limiar)

    resultado = {}
    evento = threading.Event()

    def cb_progresso(atual, total, pagina):
        _print_progresso(atual, total, f"pág. {pagina}")

    def cb_resultado(**kw):
        resultado.update(kw)
        evento.set()

    print("\n  Buscando…")
    t = threading.Thread(
        target=buscar_texto_no_pdf,
        args=(pdf, args.texto, args.limiar, cb_progresso, cb_resultado),
        daemon=True
    )
    t.start()
    evento.wait()

    if resultado.get("erro"):
        _erro(resultado["erro"])
        sys.exit(1)

    matches  = resultado.get("matches", [])
    melhor   = resultado.get("melhor_score", 0.0)
    total_p  = resultado.get("total", 0)

    _titulo(f"RESULTADO — {len(matches)} ocorrência(s)")
    _info("Melhor score", f"{melhor:.1%}")
    _info("Páginas varridas", total_p)

    saida_matches = []
    for i, m in enumerate(matches, 1):
        print(f"\n  [{i}] Pág. {m['pagina']}  score={m['score']:.1%}")
        _info("    posição", f"x={m['x_cm']:.2f}cm  y={m['y_cm']:.2f}cm")
        _info("    dimensão", f"{m['w_cm']:.2f}cm × {m['h_cm']:.2f}cm")
        print(f"       trecho: {m['trecho'][:120]}")
        saida_matches.append({
            "pagina": m["pagina"],
            "score":  round(m["score"], 4),
            "x_cm":   m["x_cm"],
            "y_cm":   m["y_cm"],
            "w_cm":   m["w_cm"],
            "h_cm":   m["h_cm"],
            "trecho": m["trecho"],
        })

    if args.json:
        _saida_json({"total_paginas": total_p, "melhor_score": melhor,
                     "ocorrencias": saida_matches}, args.json)

    if args.marcar and matches:
        marcacoes = [{"pagina": m["pagina"], "x_cm": m["x_cm"], "y_cm": m["y_cm"],
                      "w_cm": m["w_cm"], "h_cm": m["h_cm"]} for m in matches]
        gerar_pdf_marcado(pdf, marcacoes, args.marcar)
        _ok(f"PDF marcado salvo em: {args.marcar}")

    if not matches:
        _aviso("Nenhuma ocorrência encontrada acima do limiar.")


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: listar
# ─────────────────────────────────────────────────────────────────────────────

def cmd_listar(args):
    """Lista todos os anúncios identificados automaticamente em um PDF."""
    _titulo("LISTAGEM DE ANÚNCIOS")

    pdf = args.pdf
    if not Path(pdf).exists():
        _erro(f"PDF não encontrado: {pdf}")
        sys.exit(1)

    jornal = None
    if args.jornal:
        jornal = _resolver_jornal(args.jornal)

    _info("PDF", pdf)
    if args.jornal:
        _info("Jornal", args.jornal)

    resultado = {}
    evento = threading.Event()

    def cb_progresso(atual, total, pagina):
        _print_progresso(atual, total, f"pág. {pagina}")

    def cb_resultado(**kw):
        resultado.update(kw)
        evento.set()

    print("\n  Identificando anúncios…")
    t = threading.Thread(
        target=listar_todos_anuncios,
        args=(pdf, cb_progresso, cb_resultado),
        daemon=True
    )
    t.start()
    evento.wait()

    if resultado.get("erro"):
        _erro(resultado["erro"])
        sys.exit(1)

    anuncios = resultado.get("imagens", [])
    total    = resultado.get("total", 0)

    _titulo(f"RESULTADO — {total} anúncio(s) identificado(s)")

    saida = []
    for a in anuncios:
        linha = {
            "numero":  a["numero"],
            "pagina":  a["pagina"],
            "fonte":   a.get("fonte"),
            "x_cm":    round(a["x_cm"], 2),
            "y_cm":    round(a["y_cm"], 2),
            "w_cm":    round(a["w_cm"], 2),
            "h_cm":    round(a["h_cm"], 2),
            "pag_w":   round(a["pag_w"], 2),
            "pag_h":   round(a["pag_h"], 2),
        }

        # Colunagem se jornal fornecido
        if jornal:
            from main import calcular_info_colunas
            info_col = calcular_info_colunas(a["w_cm"], a["x_cm"], jornal)
            linha["colunas"]    = info_col["num_col"]
            linha["col_exato"]  = round(info_col["cols_exato"], 3)
            linha["col_ini"]    = info_col["col_ini"]
            linha["col_fim"]    = info_col["col_fim"]
            linha["larg_1col"]  = round(info_col["larg_1col"], 3)

        # Autor
        autor_info = a.get("autor_info") or {}
        if autor_info.get("autor"):
            linha["autor"]     = autor_info["autor"]
            linha["tipo_autor"] = autor_info.get("tipo")
            linha["confianca_autor"] = round(autor_info.get("confianca", 0), 2)

        saida.append(linha)

        col_txt = (f"  {info_col['num_col']}col ({info_col['cols_exato']:.2f}x)"
                   if jornal else "")
        print(f"  [{a['numero']:>3}] pág.{a['pagina']}  "
              f"{a['w_cm']:.1f}×{a['h_cm']:.1f}cm{col_txt}  "
              f"fonte={a.get('fonte','?')[:8]}"
              + (f"  autor={autor_info['autor']}" if autor_info.get("autor") else ""))

    if args.json:
        _saida_json({"total": total, "anuncios": saida}, args.json)

    # CSV
    if args.csv:
        import csv
        campos = ["numero", "pagina", "fonte", "x_cm", "y_cm", "w_cm", "h_cm",
                  "pag_w", "pag_h", "colunas", "col_exato", "col_ini", "col_fim",
                  "larg_1col", "autor", "tipo_autor", "confianca_autor"]
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore", delimiter=";")
            w.writeheader()
            w.writerows(saida)
        _ok(f"CSV salvo em: {args.csv}")

    if args.marcar and anuncios:
        marcacoes = [{"pagina": a["pagina"], "x_cm": a["x_cm"], "y_cm": a["y_cm"],
                      "w_cm": a["w_cm"], "h_cm": a["h_cm"]} for a in anuncios]
        gerar_pdf_marcado(pdf, marcacoes, args.marcar)
        _ok(f"PDF marcado salvo em: {args.marcar}")


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: autores
# ─────────────────────────────────────────────────────────────────────────────

def cmd_autores(args):
    """Extrai autores/jornalistas de um PDF."""
    _titulo("EXTRAÇÃO DE AUTORES")

    pdf = args.pdf
    if not Path(pdf).exists():
        _erro(f"PDF não encontrado: {pdf}")
        sys.exit(1)

    _info("PDF", pdf)
    _info("Modo", args.modo)

    # ── Modo A TARDE (padrão para jornais do grupo) ─────────────────────
    if args.modo == "ataarde":
        import fitz
        doc  = fitz.open(pdf)
        texto_full = ""
        for pg in doc:
            texto_full += pg.get_text("text") + "\n"
        doc.close()
        resultado_at = extrair_autores_ataarde(texto_full)
        _titulo(f"AUTORES ENCONTRADOS — total: {resultado_at['total_autores']}")
        for cat, nomes in resultado_at["por_categoria"].items():
            print(f"\n  [{cat}]")
            for nome in nomes:
                print(f"    • {nome}")
        if args.json:
            _saida_json(resultado_at, args.json)
        return

    # ── Modo heurístico (extrair_todos_autores_pdf) ──────────────────────
    if args.modo == "heuristica":
        resultado = {}
        evento = threading.Event()

        def cb_progresso(atual, total, pagina):
            _print_progresso(atual, total, f"pág. {pagina}")

        def cb_resultado(**kw):
            resultado.update(kw)
            evento.set()

        print("\n  Varrendo PDF…")
        t = threading.Thread(
            target=extrair_todos_autores_pdf,
            args=(pdf, cb_progresso, cb_resultado),
            daemon=True
        )
        t.start()
        evento.wait()

        if resultado.get("erro"):
            _erro(resultado["erro"])
            sys.exit(1)

        materias = resultado.get("materias", [])
        _titulo(f"RESULTADO — {len(materias)} matéria(s) com autor")

        saida = []
        for m in materias:
            a = m.get("autor_info") or {}
            autor = a.get("autor") or "—"
            conf  = a.get("confianca", 0.0)
            tipo  = a.get("tipo", "?")
            print(f"  pág.{m['pagina']}  autor={autor:<30}  tipo={tipo}  "
                  f"conf={conf:.0%}")
            saida.append({
                "pagina":    m["pagina"],
                "autor":     autor,
                "tipo":      tipo,
                "confianca": round(conf, 2),
                "trecho":    m.get("trecho", "")[:200],
                "x_cm":      round(m["x_cm"], 2),
                "y_cm":      round(m["y_cm"], 2),
                "w_cm":      round(m["w_cm"], 2),
                "h_cm":      round(m["h_cm"], 2),
            })

        if args.json:
            _saida_json({"total": len(materias), "materias": saida}, args.json)
        return

    # ── Modo IA (Ollama ou Gemini) ───────────────────────────────────────
    if args.modo == "ia":
        invoker = None
        if args.gemini_key:
            from main import _invocar_gemini
            modelo = args.modelo or "gemini-2.0-flash"
            # lambda aqui é só pra passar a função com os parâmetros já "fixados"
            invoker = lambda p: _invocar_gemini(p, args.gemini_key, modelo)
            _info("Motor IA", f"Gemini ({modelo})")
        elif args.openai_key:
            from main import _invocar_openai
            modelo = args.modelo or "gpt-4o-mini"
            invoker = lambda p: _invocar_openai(p, args.openai_key, modelo)
            _info("Motor IA", f"OpenAI ({modelo})")
        else:
            _info("Motor IA", f"Ollama ({args.modelo or 'llama3.2'})")

        resultado = {}
        evento = threading.Event()

        def cb_progresso(atual, total, pagina):
            _print_progresso(atual, total, f"pág. {pagina}")

        def cb_resultado(**kw):
            resultado.update(kw)
            evento.set()

        print("\n  Processando com IA…")
        t = threading.Thread(
            target=scraping_autores_ia,
            args=(pdf, args.modelo or "llama3.2", cb_progresso, cb_resultado),
            kwargs={"invoker": invoker},
            daemon=True
        )
        t.start()
        evento.wait()

        if resultado.get("erro"):
            _erro(resultado["erro"])
            sys.exit(1)

        materias = resultado.get("materias", [])
        contagem = resultado.get("contagem", {})

        _titulo(f"RESULTADO IA — {len(materias)} matéria(s)")
        for m in materias:
            print(f"  pág.{m['pagina']}  "
                  f"autor={m.get('autor') or '—':<30}  "
                  f"título={str(m.get('titulo') or '—')[:40]}")

        if contagem:
            print("\n  Contagem de autores:")
            for nome, qtd in sorted(contagem.items(), key=lambda x: -x[1]):
                print(f"    {nome:<30}: {qtd}x")

        saida = [
            {"pagina": m["pagina"], "autor": m.get("autor"), "titulo": m.get("titulo"),
             "tipo": m.get("tipo"), "confianca": m.get("confianca"),
             "ocorrencias": m.get("ocorrencias")}
            for m in materias
        ]
        if args.json:
            _saida_json({"total": len(saida), "materias": saida,
                         "contagem_autores": contagem}, args.json)
        return

    _erro(f"Modo desconhecido: {args.modo}. Use: ataarde | heuristica | ia")
    sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: api
# ─────────────────────────────────────────────────────────────────────────────

def cmd_api(args):
    """Compara dimensões de PDFs de anúncios contra a API A Tarde."""
    _titulo("VERIFICAÇÃO API — PDF vs Banco de Dados")

    pdfs = []
    for item in args.pdfs:
        p = Path(item)
        if p.is_dir():
            pdfs.extend(str(f) for f in p.glob("*.pdf"))
        elif p.exists():
            pdfs.append(str(p))
        else:
            _erro(f"Arquivo/pasta não encontrado: {item}")
            sys.exit(1)

    if not pdfs:
        _erro("Nenhum PDF encontrado.")
        sys.exit(1)

    jornal = _resolver_jornal(args.jornal)
    url    = args.url or _URL_BASE_API_DEFAULT
    mod_h  = args.modulo_h

    _info("PDFs", len(pdfs))
    _info("Jornal", args.jornal)
    _info("URL API", url)
    _info("Módulo H (cm)", mod_h)

    resultado = {}
    evento = threading.Event()

    def cb_progresso(atual, total, nome):
        _print_progresso(atual, total, nome)

    def cb_resultado(resultados, erro):
        resultado["lista"] = resultados
        resultado["erro"]  = erro
        evento.set()

    print("\n  Verificando…")
    t = threading.Thread(
        target=verificar_pdfs_api,
        args=(pdfs, jornal, url, cb_progresso, cb_resultado),
        kwargs={"modulo_h": mod_h},
        daemon=True
    )
    t.start()
    evento.wait()

    if resultado.get("erro"):
        _erro(resultado["erro"])
        sys.exit(1)

    lista = resultado.get("lista", [])

    ok_count   = sum(1 for r in lista if r["status"] == "OK")
    div_count  = sum(1 for r in lista if r["status"] == "DIVERGENCIA")
    err_count  = sum(1 for r in lista if r["status"] in ("ERRO_API","ERRO_MED"))
    sem_id     = sum(1 for r in lista if r["status"] == "SEM_ID")

    _titulo(f"RESULTADO  ✔{ok_count} OK  ✕{div_count} divergências  "
            f"⚠{err_count} erros  ?{sem_id} sem ID")

    ICONE = {"OK": "✔", "DIVERGENCIA": "✕", "ERRO_API": "⚠",
             "ERRO_MED": "⚠", "SEM_ID": "?"}

    saida = []
    for r in lista:
        st  = r["status"]
        ico = ICONE.get(st, "?")
        jd  = r.get("json_data") or {}
        med = r.get("medicao") or {}

        col_j = jd.get("coluna", "—")
        alt_j = jd.get("altura", "—")
        col_m = med.get("col_medida", "—")
        alt_m = med.get("alt_modulos", "—")
        w     = med.get("w_cm", "—")
        h     = med.get("h_cm", "—")

        print(f"  {ico} {st:<12}  ID={str(r.get('id') or '—'):<12}  "
              f"banco={col_j}c×{alt_j}a  "
              f"pdf={col_m}c×{alt_m}a  "
              f"{w}×{h}cm  "
              f"{r['pdf']}")

        if r.get("erro_api"):
            print(f"           erro_api: {r['erro_api']}")
        if r.get("erro_med"):
            print(f"           erro_med: {r['erro_med']}")

        saida.append({
            "status":         st,
            "pdf":            r["pdf"],
            "id":             r.get("id"),
            "fonte_id":       r.get("fonte_id"),
            "banco_coluna":   col_j,
            "banco_altura":   alt_j,
            "banco_unidade":  jd.get("unidadeTotal"),
            "pdf_coluna":     col_m,
            "pdf_altura":     alt_m,
            "pdf_w_cm":       w,
            "pdf_h_cm":       h,
            "cols_exato":     med.get("cols_exato"),
            "alt_exato":      med.get("alt_exato"),
            "larg_1col":      med.get("larg_1col"),
            "cliente":        jd.get("nomeCliente"),
            "titulo":         jd.get("titulo"),
            "erro_api":       r.get("erro_api"),
            "erro_med":       r.get("erro_med"),
        })

    if args.json:
        _saida_json({
            "resumo": {"ok": ok_count, "divergencias": div_count,
                       "erros": err_count, "sem_id": sem_id},
            "resultados": saida,
        }, args.json)

    if args.csv:
        import csv
        campos = ["status", "pdf", "id", "fonte_id", "cliente", "titulo",
                  "banco_coluna", "banco_altura", "banco_unidade",
                  "pdf_coluna", "pdf_altura", "pdf_w_cm", "pdf_h_cm",
                  "cols_exato", "alt_exato", "larg_1col",
                  "erro_api", "erro_med"]
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore",
                               delimiter=";")
            w.writeheader()
            w.writerows(saida)
        _ok(f"CSV salvo em: {args.csv}")

    # Código de saída não-zero se houver divergências ou erros
    if div_count > 0 or err_count > 0:
        sys.exit(2)


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: medir
# ─────────────────────────────────────────────────────────────────────────────

def cmd_medir(args):
    """Mede dimensões de um ou mais PDFs de anúncio e calcula colunagem."""
    _titulo("MEDIÇÃO DE DIMENSÕES")

    jornal = _resolver_jornal(args.jornal)

    pdfs = []
    for item in args.pdfs:
        p = Path(item)
        if p.is_dir():
            pdfs.extend(str(f) for f in p.glob("*.pdf"))
        elif p.exists():
            pdfs.append(str(p))
        else:
            _erro(f"Arquivo/pasta não encontrado: {item}")
            sys.exit(1)

    _info("PDFs", len(pdfs))
    _info("Jornal", args.jornal)
    _info("Módulo H (cm)", args.modulo_h)

    jornal_local = dict(jornal)
    jornal_local["modulo_h"] = args.modulo_h

    saida = []
    for pdf_path in pdfs:
        nome = Path(pdf_path).name  # pega só o nome do arquivo, sem o caminho completo
        med, erro = _medir_pdf_dimensoes(pdf_path, jornal_local)
        if erro:
            print(f"  ✖  {nome}  →  {erro}")
            saida.append({"pdf": nome, "erro": erro})
        else:
            print(f"  ✔  {nome}  "
                  f"{med['w_cm']}×{med['h_cm']}cm  "
                  f"{med['col_medida']}col({med['cols_exato']})  "
                  f"{med['alt_modulos']}alt({med['alt_exato']})")
            # **med desempacota o dicionário de medição dentro do novo dict — jeito Pythonônico
            saida.append({"pdf": nome, **med})

    if args.json:
        _saida_json(saida, args.json)

    if args.csv:
        import csv
        campos = ["pdf", "w_cm", "h_cm", "col_medida", "alt_modulos",
                  "cols_exato", "alt_exato", "larg_1col", "mod_h", "fonte_med", "erro"]
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore",
                               delimiter=";")
            w.writeheader()
            w.writerows(saida)
        _ok(f"CSV salvo em: {args.csv}")


# ─────────────────────────────────────────────────────────────────────────────
#  SUBCOMANDO: ocr
# ─────────────────────────────────────────────────────────────────────────────

def cmd_ocr(args):
    """Executa OCR em imagem ou em página de PDF e imprime o texto."""
    _titulo("OCR")

    entrada = args.entrada
    if not Path(entrada).exists():
        _erro(f"Arquivo não encontrado: {entrada}")
        sys.exit(1)

    _info("Entrada", entrada)

    p = Path(entrada)
    if p.suffix.lower() == ".pdf":
        import fitz
        doc = fitz.open(str(p))
        paginas = list(range(len(doc)))
        if args.pagina:
            pg = args.pagina - 1
            if pg < 0 or pg >= len(doc):
                _erro(f"Página {args.pagina} fora do intervalo (1–{len(doc)})")
                sys.exit(1)
            paginas = [pg]

        resultados = {}
        for pg_idx in paginas:
            mat = _core.fitz.Matrix(3.0, 3.0)
            pix = doc[pg_idx].get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            _info(f"Pág. {pg_idx + 1}", f"{pix.width}×{pix.height}px")
            texto = ocr_de_pil(img)
            resultados[pg_idx + 1] = texto
            if not args.json:
                print(f"\n{'─'*40}  PÁGINA {pg_idx + 1}  {'─'*40}")
                print(texto)

        doc.close()
        if args.json:
            _saida_json(resultados, args.json)
    else:
        texto = ocr_da_imagem(str(p))
        if args.json:
            _saida_json({"texto": texto}, args.json)
        else:
            print(texto)

    if args.saida:
        if p.suffix.lower() == ".pdf":
            conteudo = "\n\n".join(
                f"=== PÁGINA {pg} ===\n{t}" for pg, t in resultados.items()
            ) if "resultados" in dir() else ""
        else:
            conteudo = texto
        Path(args.saida).write_text(conteudo, encoding="utf-8")
        _ok(f"Texto salvo em: {args.saida}")


# ─────────────────────────────────────────────────────────────────────────────
#  CONSTRUÇÃO DO PARSER
# ─────────────────────────────────────────────────────────────────────────────

def _build_parser():
    # argparse cuida de parsear sys.argv e gerar --help automaticamente
    parser = argparse.ArgumentParser(
        prog="main_cli",
        description=(
            "Sistema de medição e verificação de anúncios para jornais impressos.\n"
            "Toda a lógica de negócio é preservada do main.py original.\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # ── Opção global: listar jornais ─────────────────────────────────────
    parser.add_argument(
        "--listar-jornais", action="store_true",
        help="Lista todos os jornais cadastrados e sai."
    )

    # add_subparsers cria os subcomandos tipo: git commit, git push, etc.
    sub = parser.add_subparsers(dest="subcomando", metavar="subcomando")
    sub.required = False   # permite --listar-jornais sem subcomando

    # ── buscar ───────────────────────────────────────────────────────────
    p_buscar = sub.add_parser("buscar",
        help="Busca imagem/PDF de anúncio dentro de um PDF principal",
        description="Localiza um anúncio (imagem ou PDF) dentro de um PDF de jornal.")
    p_buscar.add_argument("pdf",
        help="Caminho para o PDF principal (jornal)")
    p_buscar.add_argument("anuncio", nargs="+",
        help="Caminho(s) para arquivo(s) do anúncio (imagem ou PDF)")
    p_buscar.add_argument("-m", "--metodo",
        choices=list(METODOS.keys()), default="all",
        help="Método de comparação visual (padrão: all)")
    p_buscar.add_argument("-l", "--limiar", type=float, default=0.65,
        help="Score mínimo de correspondência 0.0–1.0 (padrão: 0.65)")
    p_buscar.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_buscar.add_argument("--marcar", metavar="ARQUIVO_PDF",
        help="Gera PDF com as ocorrências marcadas")
    p_buscar.set_defaults(func=cmd_buscar)

    # ── texto ────────────────────────────────────────────────────────────
    p_texto = sub.add_parser("texto",
        help="Busca texto livre dentro de um PDF",
        description="Localiza um trecho de texto dentro de um PDF de jornal.")
    p_texto.add_argument("pdf",
        help="Caminho para o PDF principal")
    p_texto.add_argument("texto",
        help="Texto a buscar")
    p_texto.add_argument("-l", "--limiar", type=float, default=0.50,
        help="Score mínimo de correspondência (padrão: 0.50)")
    p_texto.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_texto.add_argument("--marcar", metavar="ARQUIVO_PDF",
        help="Gera PDF com as ocorrências marcadas")
    p_texto.set_defaults(func=cmd_texto)

    # ── listar ───────────────────────────────────────────────────────────
    p_listar = sub.add_parser("listar",
        help="Lista todos os anúncios identificados em um PDF",
        description="Identifica e lista automaticamente todos os anúncios de um PDF.")
    p_listar.add_argument("pdf",
        help="Caminho para o PDF")
    p_listar.add_argument("-j", "--jornal",
        help="Nome do jornal cadastrado (para calcular colunagem)")
    p_listar.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_listar.add_argument("--csv", metavar="ARQUIVO",
        help="Salva resultado em CSV")
    p_listar.add_argument("--marcar", metavar="ARQUIVO_PDF",
        help="Gera PDF com os anúncios marcados")
    p_listar.set_defaults(func=cmd_listar)

    # ── autores ──────────────────────────────────────────────────────────
    p_autores = sub.add_parser("autores",
        help="Extrai autores/jornalistas de um PDF",
        description=(
            "Extrai nomes de autores de um PDF de jornal.\n"
            "Modos:\n"
            "  ataarde    — Padrão A Tarde (regex especializado)\n"
            "  heuristica — Extrator heurístico genérico (regras NLP)\n"
            "  ia         — Usa IA (Ollama local, Gemini ou OpenAI)\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_autores.add_argument("pdf",
        help="Caminho para o PDF")
    p_autores.add_argument("-m", "--modo",
        choices=["ataarde", "heuristica", "ia"], default="ataarde",
        help="Modo de extração (padrão: ataarde)")
    p_autores.add_argument("--modelo",
        help="Modelo IA (padrão: llama3.2 / gemini-2.0-flash / gpt-4o-mini)")
    p_autores.add_argument("--gemini-key", metavar="API_KEY",
        help="Chave da API Google Gemini (modo ia)")
    p_autores.add_argument("--openai-key", metavar="API_KEY",
        help="Chave da API OpenAI (modo ia)")
    p_autores.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_autores.set_defaults(func=cmd_autores)

    # ── api ──────────────────────────────────────────────────────────────
    p_api = sub.add_parser("api",
        help="Compara dimensões de PDFs contra a API A Tarde",
        description=(
            "Para cada PDF: extrai o ID do nome do arquivo, consulta a API\n"
            "e compara coluna/altura medidos com os valores do banco de dados.\n\n"
            "Código de saída:\n"
            "  0 — todos OK\n"
            "  2 — há divergências ou erros\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_api.add_argument("pdfs", nargs="+",
        help="PDF(s) ou pasta(s) com PDFs de anúncios")
    p_api.add_argument("-j", "--jornal", required=True,
        help="Nome do jornal cadastrado")
    p_api.add_argument("-u", "--url", metavar="URL",
        help=f"URL base da API (padrão: {_URL_BASE_API_DEFAULT})")
    p_api.add_argument("--modulo-h", type=float, default=1.1,
        dest="modulo_h",
        help="Altura de 1 módulo em cm (padrão: 1.1)")
    p_api.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_api.add_argument("--csv", metavar="ARQUIVO",
        help="Salva resultado em CSV")
    p_api.set_defaults(func=cmd_api)

    # ── medir ────────────────────────────────────────────────────────────
    p_medir = sub.add_parser("medir",
        help="Mede dimensões de PDFs de anúncio (colunagem) sem API",
        description="Mede o tamanho físico de uma lista de PDFs e calcula sua colunagem.")
    p_medir.add_argument("pdfs", nargs="+",
        help="PDF(s) ou pasta(s) com PDFs de anúncios")
    p_medir.add_argument("-j", "--jornal", required=True,
        help="Nome do jornal cadastrado")
    p_medir.add_argument("--modulo-h", type=float, default=1.1,
        dest="modulo_h",
        help="Altura de 1 módulo em cm (padrão: 1.1)")
    p_medir.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_medir.add_argument("--csv", metavar="ARQUIVO",
        help="Salva resultado em CSV")
    p_medir.set_defaults(func=cmd_medir)

    # ── ocr ──────────────────────────────────────────────────────────────
    p_ocr = sub.add_parser("ocr",
        help="Executa OCR em imagem ou PDF e imprime o texto",
        description="Aplica OCR (Tesseract) em um arquivo de imagem ou em página(s) de PDF.")
    p_ocr.add_argument("entrada",
        help="Caminho para imagem (JPG/PNG/etc.) ou PDF")
    p_ocr.add_argument("-p", "--pagina", type=int, metavar="N",
        help="Número da página do PDF (padrão: todas)")
    p_ocr.add_argument("--json", metavar="ARQUIVO",
        help="Salva resultado em JSON")
    p_ocr.add_argument("-o", "--saida", metavar="ARQUIVO_TXT",
        help="Salva texto extraído em arquivo .txt")
    p_ocr.set_defaults(func=cmd_ocr)

    return parser


# ─────────────────────────────────────────────────────────────────────────────
#  MENU INTERATIVO
# ─────────────────────────────────────────────────────────────────────────────

def _input_req(prompt, default=None):
    """Lê entrada do usuário; usa default se Enter pressionado; repete se obrigatório e vazio."""
    sufixo = f" [{default}]" if default is not None else ""
    while True:  # loop infinito — só sai quando o usuário digitar algo válido
        val = input(f"  {prompt}{sufixo}: ").strip()  # .strip() remove espaços nas bordas
        if val:
            return val
        if default is not None:
            return default  # usuário apertou Enter sem digitar nada: usa o valor padrão
        # sem default = campo obrigatório, então repete a pergunta
        print("  ⚠  Campo obrigatório, tente novamente.")


def _input_opt(prompt, default=None):
    """Lê entrada opcional; retorna None se Enter pressionado sem default."""
    sufixo = f" [{default}]" if default is not None else " (Enter para pular)"
    val = input(f"  {prompt}{sufixo}: ").strip()
    if val:
        return val
    return default


def _split_paths(texto):
    """Divide caminhos separados por vírgula (compatível com caminhos Windows)."""
    # Não usar shlex.split — trata \ como escape e quebra caminhos Windows
    # então separo por vírgula e removo espaços/aspas manualmente
    partes = [p.strip().strip('"').strip("'") for p in texto.split(",")]
    return [p for p in partes if p]  # filtra strings vazias da lista


def _listar_jornais_inline():
    """Mostra jornais disponíveis de forma compacta."""
    from main import largura_coluna
    nomes = list(JORNAIS_CADASTRADOS.keys())
    print(f"  Jornais: {', '.join(nomes)}")


def _selecionar_jornal(obrigatorio=True):
    """Menu numerado para escolha do jornal. Retorna o nome do jornal ou None."""
    nomes = list(JORNAIS_CADASTRADOS.keys())
    print()
    for i, nome in enumerate(nomes, 1):
        j = JORNAIS_CADASTRADOS[nome]
        print(f"  [{i}] {nome}  ({j['largura']}x{j['altura']}cm, {j['colunas']}col)")
    if not obrigatorio:
        print("  [0] Pular")
    while True:
        try:
            entrada = input("  Jornal: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if not obrigatorio and entrada in ("0", ""):
            return None
        if entrada.isdigit():
            idx = int(entrada) - 1
            if 0 <= idx < len(nomes):
                return nomes[idx]
        # Também aceita digitar o nome diretamente
        if entrada in JORNAIS_CADASTRADOS:
            return entrada
        _aviso(f"Opção inválida. Digite um número de 1 a {len(nomes)}.")


def _rodar_cmd(fn, args):
    """Executa função de subcomando capturando SystemExit."""
    try:
        fn(args)
    except SystemExit as e:
        # capturo SystemExit pra não fechar o menu quando um subcomando dá erro
        if e.code not in (0, None):
            _aviso(f"Encerrado com código {e.code}.")


def menu_interativo():
    """Menu interativo — abre quando o script é chamado sem argumentos."""

    # lista de opções do menu: (código digitado, descrição exibida)
    OPCOES = [
        ("1", "Buscar anúncio por imagem/PDF"),
        ("2", "Buscar por texto"),
        ("3", "Listar anúncios de um PDF"),
        ("4", "Extrair autores/jornalistas"),
        ("5", "Verificar PDFs via API A Tarde"),
        ("6", "Medir colunagem (sem API)"),
        ("7", "OCR em imagem ou PDF"),
        ("8", "Listar jornais cadastrados"),
        ("0", "Sair"),
    ]

    while True:
        print("\n" + "═" * 60)
        print("   SISTEMA DE MEDIÇÃO DE ANÚNCIOS")
        print("═" * 60)
        for cod, desc in OPCOES:
            print(f"   [{cod}]  {desc}")
        print()

        try:
            escolha = input("  Opção: ").strip()  # .strip() pra não travar com espaço acidental
        except (EOFError, KeyboardInterrupt):
            print("\n\n  Até logo!\n")
            sys.exit(0)

        # ── 0 — Sair ────────────────────────────────────────────────────
        if escolha == "0":
            print("\n  Até logo!\n")
            sys.exit(0)

        # ── 1 — Buscar por imagem ────────────────────────────────────────
        elif escolha == "1":
            _titulo("BUSCAR ANÚNCIO POR IMAGEM")
            pdf       = _input_req("PDF do jornal (caminho)")
            an_str    = _input_req("Arquivo(s) do anúncio  (sep. por vírgula)")
            anuncios  = _split_paths(an_str)
            print(f"  Métodos disponíveis: {', '.join(METODOS.keys())}")
            metodo    = _input_req("Método de comparação", default="all")
            limiar    = float(_input_req("Score mínimo (0.0–1.0)", default="0.65"))
            saida_json= _input_opt("Salvar JSON em")
            saida_pdf = _input_opt("Salvar PDF marcado em")
            _rodar_cmd(cmd_buscar, argparse.Namespace(
                pdf=pdf, anuncio=anuncios, metodo=metodo, limiar=limiar,
                json=saida_json, marcar=saida_pdf,
            ))

        # ── 2 — Buscar por texto ─────────────────────────────────────────
        elif escolha == "2":
            _titulo("BUSCAR POR TEXTO")
            pdf       = _input_req("PDF do jornal (caminho)")
            texto     = _input_req("Texto a buscar")
            limiar    = float(_input_req("Score mínimo (0.0–1.0)", default="0.50"))
            saida_json= _input_opt("Salvar JSON em")
            saida_pdf = _input_opt("Salvar PDF marcado em")
            _rodar_cmd(cmd_texto, argparse.Namespace(
                pdf=pdf, texto=texto, limiar=limiar,
                json=saida_json, marcar=saida_pdf,
            ))

        # ── 3 — Listar anúncios ──────────────────────────────────────────
        elif escolha == "3":
            _titulo("LISTAR ANÚNCIOS")
            pdf       = _input_req("PDF (caminho)")
            jornal    = _selecionar_jornal(obrigatorio=False)
            saida_json= _input_opt("Salvar JSON em")
            saida_csv = _input_opt("Salvar CSV em")
            saida_pdf = _input_opt("Salvar PDF marcado em")
            _rodar_cmd(cmd_listar, argparse.Namespace(
                pdf=pdf, jornal=jornal,
                json=saida_json, csv=saida_csv, marcar=saida_pdf,
            ))

        # ── 4 — Extrair autores ──────────────────────────────────────────
        elif escolha == "4":
            _titulo("EXTRAIR AUTORES")
            pdf       = _input_req("PDF (caminho)")
            print("  Modos disponíveis: ataarde | heuristica | ia")
            modo      = _input_req("Modo", default="ataarde")
            modelo    = None
            gemini_key= None
            openai_key= None
            if modo == "ia":
                modelo     = _input_opt("Modelo IA")
                gemini_key = _input_opt("Chave Gemini API")
                openai_key = _input_opt("Chave OpenAI API")
            saida_json = _input_opt("Salvar JSON em")
            _rodar_cmd(cmd_autores, argparse.Namespace(
                pdf=pdf, modo=modo, modelo=modelo,
                gemini_key=gemini_key, openai_key=openai_key,
                json=saida_json,
            ))

        # ── 5 — Verificar via API ────────────────────────────────────────
        elif escolha == "5":
            _titulo("VERIFICAR VIA API A TARDE")
            pdfs_str  = _input_req("PDF(s) ou pasta  (sep. por vírgula)")
            pdfs      = _split_paths(pdfs_str)
            jornal    = _selecionar_jornal()
            url       = _input_opt("URL da API", default=_URL_BASE_API_DEFAULT)
            modulo_h  = float(_input_req("Módulo H (cm)", default="1.1"))
            saida_json= _input_opt("Salvar JSON em")
            saida_csv = _input_opt("Salvar CSV em")
            _rodar_cmd(cmd_api, argparse.Namespace(
                pdfs=pdfs, jornal=jornal, url=url, modulo_h=modulo_h,
                json=saida_json, csv=saida_csv,
            ))

        # ── 6 — Medir colunagem ──────────────────────────────────────────
        elif escolha == "6":
            _titulo("MEDIR COLUNAGEM")
            pdfs_str  = _input_req("PDF(s) ou pasta  (sep. por vírgula)")
            pdfs      = _split_paths(pdfs_str)
            jornal    = _selecionar_jornal()
            modulo_h  = float(_input_req("Módulo H (cm)", default="1.1"))
            saida_json= _input_opt("Salvar JSON em")
            saida_csv = _input_opt("Salvar CSV em")
            _rodar_cmd(cmd_medir, argparse.Namespace(
                pdfs=pdfs, jornal=jornal, modulo_h=modulo_h,
                json=saida_json, csv=saida_csv,
            ))

        # ── 7 — OCR ──────────────────────────────────────────────────────
        elif escolha == "7":
            _titulo("OCR")
            entrada   = _input_req("Imagem ou PDF (caminho)")
            pag_str   = _input_opt("Página do PDF")
            pagina    = int(pag_str) if pag_str else None
            saida_json= _input_opt("Salvar JSON em")
            saida_txt = _input_opt("Salvar texto em .txt")
            _rodar_cmd(cmd_ocr, argparse.Namespace(
                entrada=entrada, pagina=pagina,
                json=saida_json, saida=saida_txt,
            ))

        # ── 8 — Listar jornais ───────────────────────────────────────────
        elif escolha == "8":
            _titulo("JORNAIS CADASTRADOS")
            from main import largura_coluna
            for nome, j in JORNAIS_CADASTRADOS.items():
                lc = largura_coluna(j)
                print(f"  • {nome:<30}  {j['largura']}×{j['altura']}cm  "
                      f"{j['colunas']}col  margem={j['margem']}cm  "
                      f"1col={lc:.3f}cm")

        else:
            _aviso("Opção inválida. Escolha entre 0 e 8.")

        try:
            input("\n  [Enter para continuar]")
        except (EOFError, KeyboardInterrupt):
            print()


# ─────────────────────────────────────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main():
    # ponto de entrada principal — chamado quando roda "python main_cli.py ..."
    parser = _build_parser()
    args = parser.parse_args()  # lê os argumentos da linha de comando (sys.argv)

    # Opção global --listar-jornais
    if getattr(args, "listar_jornais", False):
        _titulo("JORNAIS CADASTRADOS")
        from main import largura_coluna
        for nome, j in JORNAIS_CADASTRADOS.items():
            lc = largura_coluna(j)
            print(f"  • {nome}")
            print(f"      {j['largura']}×{j['altura']}cm  "
                  f"{j['colunas']}col  margem={j['margem']}cm  "
                  f"1col={lc:.3f}cm")
        sys.exit(0)

    # sem subcomando — abre o menu interativo (quando roda só "python main_cli.py")
    if not hasattr(args, "func") or args.func is None:
        menu_interativo()
        return

    try:
        # chama a função do subcomando (cmd_buscar, cmd_texto, cmd_listar, etc.)
        args.func(args)
    except KeyboardInterrupt:
        # Ctrl+C — código 130 é o padrão Unix pra interrupção via sinal
        print("\n\n  Interrompido pelo usuário.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
