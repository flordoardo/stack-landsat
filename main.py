"""
Stack Landsat — App Desktop
============================
Interface gráfica para empilhar bandas espectrais de imagens Landsat 5, 7, 8 e 9.

Gera arquivos VRT (Virtual Raster) — formato XML leve que referencia as
bandas originais sem copiar dados. Lido normalmente pelo QGIS e qualquer SIG.

Requisitos:
    Python >= 3.10
    pip install rasterio

Para gerar o .exe:
    pip install pyinstaller
    pyinstaller --onefile --windowed --name "StackLandsat" main.py
"""

import re
import threading
import tkinter as tk
from tkinter import filedialog, scrolledtext, ttk
from pathlib import Path
from typing import Callable, Optional
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom

import rasterio


# =============================================================================
# CONFIGURAÇÕES DE BANDAS
# =============================================================================

BANDAS_POR_SATELITE: dict[str, list[tuple[str, str]]] = {
    "LT05": [
        ("B1", "B1 - Azul (0.45-0.52 µm)"),
        ("B2", "B2 - Verde (0.52-0.60 µm)"),
        ("B3", "B3 - Vermelho (0.63-0.69 µm)"),
        ("B4", "B4 - Infravermelho Próximo NIR (0.76-0.90 µm)"),
        ("B5", "B5 - Infravermelho Médio SWIR-1 (1.55-1.75 µm)"),
        ("B7", "B7 - Infravermelho Médio SWIR-2 (2.08-2.35 µm)"),
        # B6 Termal — EXCLUÍDA
    ],
    "LE07": [
        ("B1", "B1 - Azul (0.45-0.52 µm)"),
        ("B2", "B2 - Verde (0.52-0.60 µm)"),
        ("B3", "B3 - Vermelho (0.63-0.69 µm)"),
        ("B4", "B4 - Infravermelho Próximo NIR (0.77-0.90 µm)"),
        ("B5", "B5 - Infravermelho Médio SWIR-1 (1.55-1.75 µm)"),
        ("B7", "B7 - Infravermelho Médio SWIR-2 (2.09-2.35 µm)"),
        ("B8", "B8 - Pancromático (0.52-0.90 µm)"),
        # B6 Termal — EXCLUÍDA
    ],
    "LC08": [
        ("B1",  "B1 - Aerossol Costeiro (0.43-0.45 µm)"),
        ("B2",  "B2 - Azul (0.45-0.51 µm)"),
        ("B3",  "B3 - Verde (0.53-0.59 µm)"),
        ("B4",  "B4 - Vermelho (0.64-0.67 µm)"),
        ("B5",  "B5 - Infravermelho Próximo NIR (0.85-0.88 µm)"),
        ("B6",  "B6 - Infravermelho Médio SWIR-1 (1.57-1.65 µm)"),
        ("B7",  "B7 - Infravermelho Médio SWIR-2 (2.11-2.29 µm)"),
        ("B8",  "B8 - Pancromático (0.50-0.68 µm)"),
        # B9 Cirrus, B10 e B11 Termais — EXCLUÍDAS
    ],
    "LC09": [
        ("B1",  "B1 - Aerossol Costeiro (0.43-0.45 µm)"),
        ("B2",  "B2 - Azul (0.45-0.51 µm)"),
        ("B3",  "B3 - Verde (0.53-0.59 µm)"),
        ("B4",  "B4 - Vermelho (0.64-0.67 µm)"),
        ("B5",  "B5 - Infravermelho Próximo NIR (0.85-0.88 µm)"),
        ("B6",  "B6 - Infravermelho Médio SWIR-1 (1.57-1.65 µm)"),
        ("B7",  "B7 - Infravermelho Médio SWIR-2 (2.11-2.29 µm)"),
        ("B8",  "B8 - Pancromático (0.50-0.68 µm)"),
        # B9 Cirrus, B10 e B11 Termais — EXCLUÍDAS
    ],
}

# Sufixos de produtos derivados ignorados silenciosamente
SUFIXOS_IGNORADOS: tuple[str, ...] = ("_ST", "_TAR")

SUFIXO_SAIDA = "_stack.vrt"

# Mapeamento de dtype numpy → tipo GDAL (constante de módulo; não recriada a cada chamada)
TIPOS_GDAL: dict[str, str] = {
    "uint8":   "Byte",
    "uint16":  "UInt16",
    "int16":   "Int16",
    "uint32":  "UInt32",
    "int32":   "Int32",
    "float32": "Float32",
    "float64": "Float64",
}

# Cores da interface
COR_FUNDO       = "#1e2329"
COR_PAINEL      = "#262d36"
COR_BORDA       = "#2e3a4a"
COR_PRIMARIA    = "#4a9eda"
COR_SUCESSO     = "#4caf82"
COR_AVISO       = "#e6a817"
COR_ERRO        = "#e05c5c"
COR_TEXTO       = "#d4dde8"
COR_TEXTO_FRACO = "#6b7f96"

TEXTO_AJUDA_DRIVE = """Como usar imagens armazenadas no Google Drive?

O Stack Landsat trabalha com pastas locais do seu computador.
Se suas imagens estão no Google Drive, siga os passos abaixo:

✅  OPÇÃO RECOMENDADA — Google Drive para Desktop

  1. Instale o app "Google Drive para Desktop":
     https://drive.google.com/drive/download

  2. Durante a configuração, escolha o modo:
     "Espelhar arquivos" (não "Em Streaming")
     → Isso garante que os arquivos fiquem salvos
       também no seu HD, não só na nuvem.

  3. Após instalar, o Drive aparecerá como uma
     unidade no seu Explorador de Arquivos,
     por exemplo:  G:\\Meu Drive\\

  4. No Stack Landsat, clique em "Selecionar" e
     navegue até a pasta dentro do Drive normalmente.

⚠️  ATENÇÃO — Modo "Em Streaming"

  Se o Drive estiver no modo Streaming (arquivos
  só na nuvem), o processamento funcionará, porém
  será muito mais lento pois cada arquivo precisará
  ser baixado durante o empilhamento.
  Recomendamos o modo Espelhado para melhor desempenho.

❌  Acesso pelo navegador (drive.google.com)

  Não é possível selecionar pastas acessadas apenas
  pelo navegador. O app Google Drive para Desktop
  é necessário."""


# =============================================================================
# LÓGICA DE PROCESSAMENTO  (pura — sem dependências de GUI)
# =============================================================================

def extrair_id_cena(nome_arquivo: str) -> Optional[str]:
    """
    Extrai o ID da cena removendo o sufixo de banda.
    Só reconhece arquivos que terminem em _B1 … _B11.
    Qualquer outro arquivo retorna None e é ignorado.
    """
    nome_sem_extensao = Path(nome_arquivo).stem
    match = re.match(r"^(.+)_(B\d+)$", nome_sem_extensao, re.IGNORECASE)
    if not match:
        return None

    id_cena      = match.group(1)
    codigo_banda = match.group(2).upper()

    bandas_validas = {f"B{n}" for n in range(1, 12)}
    if codigo_banda not in bandas_validas:
        return None

    if not detectar_satelite(id_cena):
        return None

    return id_cena


def detectar_satelite(id_cena: str) -> Optional[str]:
    """
    Detecta o satélite pelo prefixo do ID da cena.
    Retorna None para produtos derivados (_ST, _TAR etc.).
    """
    id_upper = id_cena.upper()
    if any(id_upper.endswith(s) for s in SUFIXOS_IGNORADOS):
        return None
    for prefixo in BANDAS_POR_SATELITE:
        if id_upper.startswith(prefixo):
            return prefixo
    return None


def listar_tifs(pasta: Path) -> list[Path]:
    """
    Retorna todos os arquivos .tif/.TIF de uma pasta (sem recursão).
    Usa padrão glob case-insensitive portável em todas as versões do Python.
    """
    return sorted({
        *pasta.glob("*.tif"),
        *pasta.glob("*.TIF"),
    })


def agrupar_cenas(pasta: Path) -> dict[str, list[Path]]:
    """
    Agrupa arquivos de banda por ID de cena dentro de uma pasta.
    """
    grupos: dict[str, list[Path]] = {}
    for arquivo in listar_tifs(pasta):
        id_cena = extrair_id_cena(arquivo.name)
        if id_cena:
            grupos.setdefault(id_cena, []).append(arquivo)
    return grupos


def ordenar_bandas(arquivos: list[Path], satelite: str) -> list[tuple[Path, str]]:
    """
    Retorna as bandas na ordem correta com suas descrições.
    """
    resultado: list[tuple[Path, str]] = []
    for codigo, descricao in BANDAS_POR_SATELITE[satelite]:
        padrao = re.compile(rf"_{codigo}\.tif$", re.IGNORECASE)
        for arquivo in arquivos:
            if padrao.search(arquivo.name):
                resultado.append((arquivo, descricao))
                break
    return resultado


def fazer_stack_vrt(bandas_ordenadas: list[tuple[Path, str]], caminho_saida: Path) -> None:
    """
    Gera um arquivo VRT (Virtual Raster) sem usar GDAL diretamente.
    Usa rasterio apenas para ler metadados — nenhum pixel é copiado.
    """
    with rasterio.open(bandas_ordenadas[0][0]) as ref:
        largura  = ref.width
        altura   = ref.height
        crs      = ref.crs.to_wkt() if ref.crs else ""
        tipo     = ref.dtypes[0]
        gt       = ref.transform
        geotransform = f"{gt.c}, {gt.a}, {gt.b}, {gt.f}, {gt.d}, {gt.e}"

    tipo_gdal = TIPOS_GDAL.get(tipo, "Int16")

    raiz_xml = Element("VRTDataset", RasterXSize=str(largura), RasterYSize=str(altura))

    if crs:
        SubElement(raiz_xml, "SRS").text = crs

    SubElement(raiz_xml, "GeoTransform").text = geotransform

    for i, (arquivo, descricao) in enumerate(bandas_ordenadas, start=1):
        banda_elem = SubElement(raiz_xml, "VRTRasterBand", dataType=tipo_gdal, band=str(i))
        SubElement(banda_elem, "Description").text = descricao

        source = SubElement(banda_elem, "SimpleSource")
        SubElement(source, "SourceFilename", relativeToVRT="1").text = arquivo.name
        SubElement(source, "SourceBand").text = "1"
        SubElement(source, "SrcRect", xOff="0", yOff="0", xSize=str(largura), ySize=str(altura))
        SubElement(source, "DstRect", xOff="0", yOff="0", xSize=str(largura), ySize=str(altura))

    xml_bruto     = tostring(raiz_xml, encoding="unicode")
    xml_formatado = minidom.parseString(xml_bruto).toprettyxml(indent="  ")
    xml_final     = "\n".join(xml_formatado.splitlines()[1:])
    caminho_saida.write_text(xml_final, encoding="utf-8")


# ---- Orquestrador ----

LogCallback = Callable[[str, str], None]  # (mensagem, tag)


def processar_pasta_raiz(raiz: Path, log: LogCallback) -> tuple[int, int]:
    """
    Percorre *raiz* e todas as subpastas, gerando um VRT por cena encontrada.

    Separado da GUI para poder ser chamado em testes ou CLI sem Tkinter.

    Retorna (total_stacks, total_erros).
    """
    log(f"🚀 Iniciando processamento", "info")
    log(f"📂 Raiz: {raiz}", "fraco")

    todas_pastas = sorted([raiz] + [p for p in raiz.rglob("*") if p.is_dir()])
    log(f"📁 {len(todas_pastas)} pasta(s) encontrada(s)\n", "fraco")

    total_stacks = 0
    total_erros  = 0

    for pasta in todas_pastas:
        grupos = agrupar_cenas(pasta)
        if not grupos:
            continue

        caminho_relativo = pasta.relative_to(raiz) if pasta != raiz else Path(".")
        log(f"📁 {caminho_relativo}", "info")
        log(f"   🔍 {len(grupos)} cena(s) encontrada(s)", "fraco")

        for id_cena, arquivos in sorted(grupos.items()):
            caminho_saida = pasta / f"{id_cena}{SUFIXO_SAIDA}"

            if caminho_saida.exists():
                log(f"   ⏭  {id_cena} — já existe, pulando.", "fraco")
                continue

            satelite = detectar_satelite(id_cena)
            if not satelite:
                continue

            log(f"   🛰  {id_cena} ({satelite})", "")

            bandas_ordenadas = ordenar_bandas(arquivos, satelite)
            if not bandas_ordenadas:
                log("      ✗  Nenhuma banda válida encontrada.", "erro")
                total_erros += 1
                continue

            nomes = ", ".join(c for c, _ in BANDAS_POR_SATELITE[satelite])
            log(f"      Bandas: {nomes}", "fraco")

            try:
                fazer_stack_vrt(bandas_ordenadas, caminho_saida)
                log(f"      ✔  {caminho_saida.name} — {len(bandas_ordenadas)} bandas", "ok")
                total_stacks += 1
            except Exception as exc:
                log(f"      ✗  Erro: {exc}", "erro")
                total_erros += 1

    log(f"\n{'─'*55}", "fraco")
    log(f"✔  Concluído! {total_stacks} stack(s) gerado(s).", "ok")
    if total_erros:
        log(f"⚠  {total_erros} erro(s) encontrado(s).", "aviso")

    return total_stacks, total_erros


# =============================================================================
# INTERFACE GRÁFICA
# =============================================================================

class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Stack Landsat")
        self.geometry("720x580")
        self.minsize(600, 480)
        self.configure(bg=COR_FUNDO)
        self.resizable(True, True)

        self._pasta_raiz      = tk.StringVar()
        self._em_processamento = False

        self._construir_interface()

    # ------------------------------------------------------------------
    # Construção da interface
    # ------------------------------------------------------------------

    def _construir_interface(self) -> None:
        self._construir_cabecalho()
        self._construir_corpo()
        self._construir_rodape()

    def _construir_cabecalho(self) -> None:
        cabecalho = tk.Frame(self, bg=COR_PAINEL, pady=18)
        cabecalho.pack(fill="x")

        tk.Label(
            cabecalho,
            text="🛰  Stack Landsat",
            font=("Segoe UI", 18, "bold"),
            bg=COR_PAINEL,
            fg=COR_PRIMARIA,
        ).pack()

        tk.Label(
            cabecalho,
            text="Empilhamento de bandas espectrais — Landsat 5, 7, 8 e 9",
            font=("Segoe UI", 9),
            bg=COR_PAINEL,
            fg=COR_TEXTO_FRACO,
        ).pack()

    def _construir_corpo(self) -> None:
        corpo = tk.Frame(self, bg=COR_FUNDO, padx=24, pady=20)
        corpo.pack(fill="both", expand=True)

        self._construir_selecao_pasta(corpo)
        self._construir_barra_progresso(corpo)
        self._construir_log(corpo)

    def _construir_selecao_pasta(self, pai: tk.Frame) -> None:
        tk.Label(
            pai,
            text="Pasta raiz das imagens",
            font=("Segoe UI", 10, "bold"),
            bg=COR_FUNDO,
            fg=COR_TEXTO,
        ).pack(anchor="w", pady=(0, 6))

        frame = tk.Frame(pai, bg=COR_FUNDO)
        frame.pack(fill="x", pady=(0, 16))

        self._entry_pasta = tk.Entry(
            frame,
            textvariable=self._pasta_raiz,
            font=("Segoe UI", 10),
            bg=COR_PAINEL,
            fg=COR_TEXTO,
            insertbackground=COR_TEXTO,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=COR_BORDA,
            highlightcolor=COR_PRIMARIA,
        )
        self._entry_pasta.pack(side="left", fill="x", expand=True, ipady=8, ipadx=8)

        for texto, cor, cmd in [
            ("  Selecionar  ", COR_PRIMARIA, self._selecionar_pasta),
            ("▶  Processar",   COR_SUCESSO,  self._iniciar_processamento),
        ]:
            tk.Button(
                frame,
                text=texto,
                font=("Segoe UI", 10, "bold") if "Processar" in texto else ("Segoe UI", 10),
                bg=cor,
                fg="#ffffff",
                activebackground=cor,
                activeforeground="#ffffff",
                relief="flat",
                bd=0,
                cursor="hand2",
                command=cmd,
            ).pack(side="left", padx=(8, 0), ipady=8)

        # Guarda referência ao botão Processar para desabilitá-lo durante o processamento
        self._btn_processar = frame.winfo_children()[-1]

    def _construir_barra_progresso(self, pai: tk.Frame) -> None:
        frame = tk.Frame(pai, bg=COR_FUNDO)
        frame.pack(fill="x", pady=(0, 4))

        tk.Label(
            frame,
            text="Progresso",
            font=("Segoe UI", 10, "bold"),
            bg=COR_FUNDO,
            fg=COR_TEXTO,
        ).pack(anchor="w")

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "verde.Horizontal.TProgressbar",
            troughcolor=COR_PAINEL,
            background=COR_SUCESSO,
            bordercolor=COR_BORDA,
            lightcolor=COR_SUCESSO,
            darkcolor=COR_SUCESSO,
        )

        self._barra = ttk.Progressbar(
            frame,
            style="verde.Horizontal.TProgressbar",
            mode="indeterminate",
            length=200,
        )
        self._barra.pack(fill="x", pady=(4, 0))

    def _construir_log(self, pai: tk.Frame) -> None:
        tk.Label(
            pai,
            text="Log de execução",
            font=("Segoe UI", 10, "bold"),
            bg=COR_FUNDO,
            fg=COR_TEXTO,
        ).pack(anchor="w", pady=(14, 6))

        self._log = scrolledtext.ScrolledText(
            pai,
            font=("Consolas", 9),
            bg=COR_PAINEL,
            fg=COR_TEXTO,
            insertbackground=COR_TEXTO,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=COR_BORDA,
            state="disabled",
            wrap="word",
        )
        self._log.pack(fill="both", expand=True)

        for tag, cor in [
            ("ok",    COR_SUCESSO),
            ("erro",  COR_ERRO),
            ("aviso", COR_AVISO),
            ("info",  COR_PRIMARIA),
            ("fraco", COR_TEXTO_FRACO),
        ]:
            self._log.tag_config(tag, foreground=cor)

    def _construir_rodape(self) -> None:
        rodape = tk.Frame(self, bg=COR_PAINEL, pady=14, padx=24)
        rodape.pack(fill="x", side="bottom")

        tk.Button(
            rodape,
            text="Limpar log",
            font=("Segoe UI", 9),
            bg=COR_PAINEL,
            fg=COR_TEXTO_FRACO,
            activebackground=COR_BORDA,
            activeforeground=COR_TEXTO,
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self._limpar_log,
        ).pack(side="right", ipady=10)

        tk.Button(
            rodape,
            text="☁  Usando Google Drive?",
            font=("Segoe UI", 9),
            bg=COR_PAINEL,
            fg=COR_PRIMARIA,
            activebackground=COR_BORDA,
            activeforeground=COR_PRIMARIA,
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self._mostrar_ajuda_drive,
        ).pack(side="left", ipady=10)

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def _mostrar_ajuda_drive(self) -> None:
        janela = tk.Toplevel(self)
        janela.title("Como usar o Google Drive")
        janela.geometry("520x480")
        janela.resizable(False, False)
        janela.configure(bg=COR_FUNDO)
        janela.grab_set()

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width()  // 2) - 260
        y = self.winfo_y() + (self.winfo_height() // 2) - 240
        janela.geometry(f"+{x}+{y}")

        tk.Label(
            janela,
            text="☁  Usando Google Drive?",
            font=("Segoe UI", 13, "bold"),
            bg=COR_FUNDO,
            fg=COR_PRIMARIA,
            pady=16,
        ).pack()

        area = scrolledtext.ScrolledText(
            janela,
            font=("Segoe UI", 9),
            bg=COR_PAINEL,
            fg=COR_TEXTO,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=COR_BORDA,
            wrap="word",
            padx=16,
            pady=12,
        )
        area.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        area.insert("1.0", TEXTO_AJUDA_DRIVE)
        area.configure(state="disabled")

        tk.Button(
            janela,
            text="Fechar",
            font=("Segoe UI", 10),
            bg=COR_PRIMARIA,
            fg="#ffffff",
            activebackground="#3a8ec9",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            cursor="hand2",
            width=12,
            command=janela.destroy,
        ).pack(pady=(0, 16), ipady=8)

    def _selecionar_pasta(self) -> None:
        pasta = filedialog.askdirectory(title="Selecione a pasta raiz das imagens Landsat")
        if pasta:
            self._pasta_raiz.set(pasta)

    def _limpar_log(self) -> None:
        self._log.configure(state="normal")
        self._log.delete("1.0", "end")
        self._log.configure(state="disabled")

    def _log_escrever(self, mensagem: str, tag: str = "") -> None:
        """Escreve no widget de log a partir de qualquer thread."""
        def _escrever() -> None:
            self._log.configure(state="normal")
            self._log.insert("end", mensagem + "\n", tag)
            self._log.see("end")
            self._log.configure(state="disabled")
        self.after(0, _escrever)

    def _iniciar_processamento(self) -> None:
        if self._em_processamento:
            return

        pasta_raiz = self._pasta_raiz.get().strip()
        if not pasta_raiz:
            self._log_escrever("⚠  Selecione uma pasta antes de processar.", "aviso")
            return

        raiz = Path(pasta_raiz)
        if not raiz.exists():
            self._log_escrever(f"✗  Pasta não encontrada: {pasta_raiz}", "erro")
            return

        self._em_processamento = True
        self._btn_processar.configure(state="disabled", text="Processando...")
        self._barra.start(12)

        thread = threading.Thread(
            target=self._executar_em_thread,
            args=(raiz,),
            daemon=True,
        )
        thread.start()

    def _executar_em_thread(self, raiz: Path) -> None:
        """Executa o processamento em thread secundária e notifica a GUI ao terminar."""
        try:
            processar_pasta_raiz(raiz, self._log_escrever)
        except Exception as exc:
            self._log_escrever(f"✗  Erro inesperado: {exc}", "erro")
        finally:
            self.after(0, self._finalizar_processamento)

    def _finalizar_processamento(self) -> None:
        self._barra.stop()
        self._em_processamento = False
        self._btn_processar.configure(state="normal", text="▶  Processar")


# =============================================================================
# EXECUÇÃO
# =============================================================================

if __name__ == "__main__":
    app = App()
    app.mainloop()
