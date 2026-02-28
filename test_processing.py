"""
Testes unitários — Stack Landsat
=================================
Cobre as funções de lógica pura (sem GUI, sem rasterio, sem arquivos reais).

Executar:
    pip install pytest
    pytest test_processing.py -v
"""

import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch, call

from main import (
    extrair_id_cena,
    detectar_satelite,
    agrupar_cenas,
    ordenar_bandas,
    processar_pasta_raiz,
    BANDAS_POR_SATELITE,
    SUFIXO_SAIDA,
)


# =============================================================================
# extrair_id_cena
# =============================================================================

class TestExtrairIdCena:
    def test_landsat8_banda_valida(self):
        assert extrair_id_cena("LC08_L1TP_001001_20200101_20200101_02_T1_B4.TIF") == \
               "LC08_L1TP_001001_20200101_20200101_02_T1"

    def test_landsat5_banda_valida(self):
        assert extrair_id_cena("LT05_L1TP_001001_19980101_20200101_02_T1_B3.TIF") == \
               "LT05_L1TP_001001_19980101_20200101_02_T1"

    def test_landsat7_banda_valida(self):
        assert extrair_id_cena("LE07_L1TP_001001_20050101_20200101_02_T1_B2.TIF") == \
               "LE07_L1TP_001001_20050101_20200101_02_T1"

    def test_extensao_minuscula(self):
        assert extrair_id_cena("LC08_L1TP_001001_20200101_20200101_02_T1_B1.tif") == \
               "LC08_L1TP_001001_20200101_20200101_02_T1"

    def test_banda_b11_valida(self):
        # B11 Termal — presente no TIF mas excluída do VRT; o ID deve ser reconhecido
        resultado = extrair_id_cena("LC08_L1TP_001001_20200101_20200101_02_T1_B11.TIF")
        assert resultado == "LC08_L1TP_001001_20200101_20200101_02_T1"

    def test_banda_b12_invalida(self):
        # B12 não existe no Landsat
        assert extrair_id_cena("LC08_L1TP_001001_20200101_20200101_02_T1_B12.TIF") is None

    def test_arquivo_sem_banda(self):
        assert extrair_id_cena("LC08_L1TP_001001_20200101_20200101_02_T1_MTL.txt") is None

    def test_arquivo_produto_st(self):
        # _ST é produto derivado — deve ser ignorado
        assert extrair_id_cena("LC08_L1TP_001001_20200101_20200101_02_T1_ST_B1.TIF") is None

    def test_satelite_desconhecido(self):
        assert extrair_id_cena("XYZZ_L1TP_001001_20200101_20200101_02_T1_B1.TIF") is None


# =============================================================================
# detectar_satelite
# =============================================================================

class TestDetectarSatelite:
    @pytest.mark.parametrize("prefixo,esperado", [
        ("LT05_L1TP_001001_19980101_20200101_02_T1", "LT05"),
        ("LE07_L1TP_001001_20050101_20200101_02_T1", "LE07"),
        ("LC08_L1TP_001001_20200101_20200101_02_T1", "LC08"),
        ("LC09_L1TP_001001_20210101_20210101_02_T1", "LC09"),
    ])
    def test_satelites_reconhecidos(self, prefixo, esperado):
        assert detectar_satelite(prefixo) == esperado

    def test_produto_st_ignorado(self):
        assert detectar_satelite("LC08_L1TP_001001_20200101_20200101_02_T1_ST") is None

    def test_produto_tar_ignorado(self):
        assert detectar_satelite("LC08_L1TP_001001_20200101_20200101_02_T1_TAR") is None

    def test_prefixo_desconhecido(self):
        assert detectar_satelite("XYZZ_L1TP_001001_20200101_20200101_02_T1") is None

    def test_case_insensitive(self):
        # ID em minúsculo ainda deve ser reconhecido
        assert detectar_satelite("lc08_L1TP_001001_20200101_20200101_02_T1") == "LC08"


# =============================================================================
# agrupar_cenas
# =============================================================================

class TestAgruparCenas:
    def test_agrupa_por_id_de_cena(self, tmp_path):
        id_cena = "LC08_L1TP_001001_20200101_20200101_02_T1"
        for banda in ("B1", "B2", "B3"):
            (tmp_path / f"{id_cena}_{banda}.TIF").touch()

        grupos = agrupar_cenas(tmp_path)
        assert id_cena in grupos
        assert len(grupos[id_cena]) == 3

    def test_ignora_arquivos_sem_banda(self, tmp_path):
        (tmp_path / "LC08_L1TP_001001_20200101_20200101_02_T1_MTL.txt").touch()
        (tmp_path / "LC08_L1TP_001001_20200101_20200101_02_T1_ANG.txt").touch()

        grupos = agrupar_cenas(tmp_path)
        assert grupos == {}

    def test_duas_cenas_distintas(self, tmp_path):
        for id_cena in [
            "LC08_L1TP_001001_20200101_20200101_02_T1",
            "LC08_L1TP_001001_20210101_20210101_02_T1",
        ]:
            (tmp_path / f"{id_cena}_B1.TIF").touch()

        grupos = agrupar_cenas(tmp_path)
        assert len(grupos) == 2

    def test_pasta_vazia(self, tmp_path):
        assert agrupar_cenas(tmp_path) == {}

    def test_extensao_tif_minuscula(self, tmp_path):
        id_cena = "LC08_L1TP_001001_20200101_20200101_02_T1"
        (tmp_path / f"{id_cena}_B1.tif").touch()

        grupos = agrupar_cenas(tmp_path)
        assert id_cena in grupos


# =============================================================================
# ordenar_bandas
# =============================================================================

class TestOrdenarBandas:
    def _criar_arquivos_lc08(self, tmp_path: Path) -> list[Path]:
        """Cria arquivos TIF fictícios para LC08 em ordem embaralhada."""
        id_cena = "LC08_L1TP_001001_20200101_20200101_02_T1"
        bandas = ["B5", "B1", "B8", "B3", "B7", "B2", "B6", "B4"]
        arquivos = []
        for b in bandas:
            p = tmp_path / f"{id_cena}_{b}.TIF"
            p.touch()
            arquivos.append(p)
        return arquivos

    def test_ordem_correta_lc08(self, tmp_path):
        arquivos = self._criar_arquivos_lc08(tmp_path)
        resultado = ordenar_bandas(arquivos, "LC08")

        codigos_resultado = [
            arquivo.stem.split("_")[-1].upper()
            for arquivo, _ in resultado
        ]
        codigos_esperados = [c for c, _ in BANDAS_POR_SATELITE["LC08"]]
        assert codigos_resultado == codigos_esperados

    def test_descricao_presente(self, tmp_path):
        arquivos = self._criar_arquivos_lc08(tmp_path)
        resultado = ordenar_bandas(arquivos, "LC08")

        for _, descricao in resultado:
            assert descricao  # não deve ser vazio

    def test_banda_ausente_nao_incluida(self, tmp_path):
        # Apenas B2 presente; B1 ausente
        id_cena = "LC08_L1TP_001001_20200101_20200101_02_T1"
        (tmp_path / f"{id_cena}_B2.TIF").touch()

        resultado = ordenar_bandas([tmp_path / f"{id_cena}_B2.TIF"], "LC08")
        assert len(resultado) == 1

    def test_lt05_sem_b6(self, tmp_path):
        """B6 Termal do LT05 não deve aparecer no resultado."""
        id_cena = "LT05_L1TP_001001_19980101_20200101_02_T1"
        for b in ("B1", "B2", "B3", "B4", "B5", "B6", "B7"):
            (tmp_path / f"{id_cena}_{b}.TIF").touch()

        arquivos = list(tmp_path.glob("*.TIF"))
        resultado = ordenar_bandas(arquivos, "LT05")
        codigos = [arq.stem.split("_")[-1].upper() for arq, _ in resultado]

        assert "B6" not in codigos
        assert len(resultado) == 6  # LT05 tem 6 bandas espectrais


# =============================================================================
# processar_pasta_raiz  (integração leve — sem rasterio)
# =============================================================================

class TestProcessarPastaRaiz:
    """
    Testa o orquestrador sem invocar rasterio.
    fazer_stack_vrt é mockado para evitar I/O real.
    """

    ID_CENA = "LC08_L1TP_001001_20200101_20200101_02_T1"
    BANDAS_LC08 = [f"B{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8)]

    def _criar_cena(self, pasta: Path) -> None:
        for b in self.BANDAS_LC08:
            (pasta / f"{self.ID_CENA}_{b}.TIF").touch()

    def test_cria_stack_quando_nao_existe(self, tmp_path):
        self._criar_cena(tmp_path)
        log_calls: list[tuple[str, str]] = []

        with patch("main.fazer_stack_vrt") as mock_vrt:
            total_stacks, total_erros = processar_pasta_raiz(
                tmp_path, lambda m, t: log_calls.append((m, t))
            )

        assert total_stacks == 1
        assert total_erros  == 0
        mock_vrt.assert_called_once()

    def test_pula_stack_ja_existente(self, tmp_path):
        self._criar_cena(tmp_path)
        # Cria o arquivo de saída antecipadamente
        (tmp_path / f"{self.ID_CENA}{SUFIXO_SAIDA}").touch()
        log_calls: list[tuple[str, str]] = []

        with patch("main.fazer_stack_vrt") as mock_vrt:
            total_stacks, total_erros = processar_pasta_raiz(
                tmp_path, lambda m, t: log_calls.append((m, t))
            )

        mock_vrt.assert_not_called()
        assert total_stacks == 0

    def test_conta_erros_em_fazer_stack_vrt(self, tmp_path):
        self._criar_cena(tmp_path)

        with patch("main.fazer_stack_vrt", side_effect=RuntimeError("erro simulado")):
            total_stacks, total_erros = processar_pasta_raiz(tmp_path, lambda m, t: None)

        assert total_erros  == 1
        assert total_stacks == 0

    def test_processa_subpastas(self, tmp_path):
        subpasta = tmp_path / "2020"
        subpasta.mkdir()
        self._criar_cena(subpasta)

        with patch("main.fazer_stack_vrt") as mock_vrt:
            total_stacks, _ = processar_pasta_raiz(tmp_path, lambda m, t: None)

        assert total_stacks == 1

    def test_pasta_vazia(self, tmp_path):
        total_stacks, total_erros = processar_pasta_raiz(tmp_path, lambda m, t: None)
        assert total_stacks == 0
        assert total_erros  == 0

    def test_log_recebe_mensagens(self, tmp_path):
        self._criar_cena(tmp_path)
        mensagens: list[str] = []

        with patch("main.fazer_stack_vrt"):
            processar_pasta_raiz(tmp_path, lambda m, t: mensagens.append(m))

        assert any("Concluído" in m for m in mensagens)
        assert any("stack" in m.lower() for m in mensagens)
