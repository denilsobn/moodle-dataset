import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from anonimizacao.arquivos import abrir_zstd_escrita, abrir_zstd_leitura
from dividir_codestates import dividir


class TesteDivisao(unittest.TestCase):
    def test_pacote_pequeno_preservado_e_nomeado(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            origem = base / "2020.tar.zst"
            with abrir_zstd_escrita(origem, 1) as fluxo:
                with tarfile.open(fileobj=fluxo, mode="w|") as tar:
                    for nome in ["2020", "2020/1"]:
                        info = tarfile.TarInfo(nome)
                        info.type = tarfile.DIRTYPE
                        tar.addfile(info)
                    info = tarfile.TarInfo("2020/1/main.py")
                    dados = b"print(1)\n"
                    info.size = len(dados)
                    tar.addfile(info, io.BytesIO(dados))
            partes = dividir(origem, base / "partes")
            self.assertEqual([p.name for p in partes], ["2020_01.tar.zst"])
            self.assertEqual(partes[0].read_bytes(), origem.read_bytes())
            with abrir_zstd_leitura(partes[0]) as fluxo:
                with tarfile.open(fileobj=fluxo, mode="r|") as tar:
                    self.assertEqual([m.name for m in tar], ["2020", "2020/1", "2020/1/main.py"])

    def test_rejeita_nome_nao_anual(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            with self.assertRaises(ValueError):
                dividir(base / "2020_01.tar.zst", base / "saida")
