"""Confere a unidade de análise, os quartis e a leitura do depósito."""
import gzip
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analise_tentativas import analisar, abrir_tabela


class TestAnaliseTentativas(unittest.TestCase):
    def test_conta_linhas_por_pessoa_e_questao_sem_usar_attempt(self):
        texto = 'SubjectID,ProblemID,EventType,Attempt\n'
        # Distribuição esperada [1, 2, 3, 4]; mesma questão, quatro pessoas.
        for pessoa, quantidade in enumerate([1, 2, 3, 4], 1):
            texto += f'{pessoa},10,Submit,99\n' * quantidade
        texto += '1,10,Run.Program,99\n'
        resumo, dist = analisar(io.StringIO(texto))
        self.assertEqual(resumo['total_submissoes'], 10)
        self.assertEqual(resumo['total_linhas'], 11)
        self.assertEqual(resumo['total_pares'], 4)
        self.assertEqual(resumo['mediana'], 2.5)
        self.assertEqual(resumo['terceiro_quartil'], 3.25)
        self.assertEqual(resumo['percentual_pares_com_mais_de_uma_submissao'], 75)
        self.assertEqual(dict(dist), {1: 1, 2: 1, 3: 1, 4: 1})

    def test_mesma_pessoa_em_questoes_diferentes_e_par_unico(self):
        resumo, _ = analisar(io.StringIO('SubjectID,ProblemID,EventType\n1,2,Submit\n1,3,Submit\n'))
        self.assertEqual(resumo['total_pares'], 2)
        self.assertEqual(resumo['total_pessoas'], 1)
        resumo, _ = analisar(io.StringIO('SubjectID,ProblemID,EventType\n1,2,Submit\n'))
        self.assertEqual(resumo['terceiro_quartil'], 1)

    def test_recusa_identificador_ausente(self):
        with self.assertRaises(ValueError):
            analisar(io.StringIO('SubjectID,ProblemID,EventType\n1,,Submit\n'))

    def test_zip_gzip_e_csv_produzem_o_mesmo_resultado(self):
        dados = b'SubjectID,ProblemID,EventType\n1,2,Submit\n1,2,Submit\n'
        with tempfile.TemporaryDirectory() as temp:
            pasta = Path(temp)
            (pasta / 'MainTable.csv').write_bytes(dados)
            with zipfile.ZipFile(pasta / 'pacote.zip', 'w') as z:
                z.writestr('dataset/MainTable.csv.gz', gzip.compress(dados))
            with abrir_tabela(pasta) as f:
                esperado = analisar(f)
            with abrir_tabela(pasta / 'pacote.zip') as f:
                self.assertEqual(analisar(f), esperado)


if __name__ == '__main__':
    unittest.main()
