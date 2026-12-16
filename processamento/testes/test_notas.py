"""Testes da normalização das notas pela máxima configurada no VPL."""
import math
import csv
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from anonimizacao.notas import carregar_configuracoes, normalizar


class TesteNotas(unittest.TestCase):
    def test_nao_promove_melhor_nota_obtida_a_nota_perfeita(self):
        self.assertEqual(normalizar(8, 10), 0.8)

    def test_zero_e_nota_valida(self):
        self.assertEqual(normalizar(0, 10), 0)

    def test_ausencia_escala_e_valores_invalidos(self):
        for n, maxima in [(None, 10), (8, None), (0, 0), (1, -3),
                          (11, 10), (-1, 10), (math.nan, 10), (1, math.inf)]:
            with self.subTest(n=n, maxima=maxima):
                self.assertIsNone(normalizar(n, maxima))

    def test_exportacao_configurada_e_nao_notas_observadas(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / 'mdl_vpl.tsv'
            caminho.write_text('id\tgrade\n1\t10\n2\t100\n3\t0\n4\t-2\n', encoding='utf-8')
            self.assertEqual(carregar_configuracoes(caminho), {'1': 10, '2': 100, '3': 0, '4': -2})
            caminho.write_text('id\tgrade\n1\t10\n1\t100\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                carregar_configuracoes(caminho)

    def test_entrada_ausente_nao_usa_fallback_observado(self):
        with tempfile.TemporaryDirectory() as pasta:
            with self.assertRaises(FileNotFoundError):
                carregar_configuracoes(Path(pasta) / 'ausente.tsv')

    def test_pipeline_preserva_registros_e_alinha_csv_com_tres_json(self):
        from anonimizacao import config
        from anonimizacao.pipeline import gerar_tabelas
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            fonte = base / 'fonte.tsv'
            fonte.write_text(
                'nome_do_curso\tid_da_atividade_vpl\tnome_da_atividade\tid_do_usuario\t'
                'matricula\tnome_do_aluno\tid_da_submissao\tdata_do_envio\tnota\n'
                'NULL\t1\tSoma\t10\t\t\t101\t2024-01-01 00:00:00\t8\n'
                'NULL\t2\tZero\t10\t\t\t102\t2024-01-01 00:00:01\t0\n'
                'NULL\t3\tSem configuração\t10\t\t\t103\t2024-01-01 00:00:02\t5\n'
                'NULL\t1\tSoma\t10\t\t\t104\t2024-01-01 00:00:03\t11\n', encoding='utf-8')
            atividades = base / 'maximas.tsv'
            atividades.write_text('id\tgrade\n1\t10\n2\t10\n', encoding='utf-8')
            with patch.object(config, 'DIR_REVISAO', base / 'revisao'), \
                 patch.object(config, 'DIR_PROCESSAMENTO', base), \
                 patch.object(config, 'DIR_ENTRADA', base / 'entrada'):
                est = gerar_tabelas(destino=base / 'dataset', relatorio=fonte,
                                   moodle=base / 'sem_avaliacoes.tsv',
                                   destino_json=base / 'json', atividades=atividades)
            self.assertEqual(est['submissoes'], 4)
            self.assertEqual(est['notas_sem_divisor'], 1)
            self.assertEqual(est['notas_fora_da_escala'], 1)
            with gzip.open(base / 'dataset/MainTable.csv.gz', 'rt', encoding='utf-8') as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual([r['Score'] for r in linhas], ['0.8', '0', '', ''])
            self.assertEqual([r['X-Grade'] for r in linhas], ['8', '0', '5', '11'])
            for visao in ('jsonl', 'achatados', 'agregados'):
                arquivo = next((base / 'json' / '2024' / visao).glob('*.gz'))
                with gzip.open(arquivo, 'rt', encoding='utf-8') as f:
                    if visao == 'jsonl':
                        registros = [json.loads(l) for l in f]
                    elif visao == 'achatados':
                        registros = json.load(f)
                    else:
                        arvore = json.load(f)
                        registros = [r for pessoas in arvore.values() for tentativas in pessoas.values()
                                     for r in tentativas]
                registros.sort(key=lambda r: r['id_submissao'])
                self.assertEqual([r['nota_normalizada'] for r in registros], [0.8, 0, None, None])
            from anonimizacao.verificar import Auditoria
            auditoria = Auditoria()
            auditoria.verificar_normalizacao(base / 'dataset')
            self.assertFalse(auditoria.erros)
            linhas[0]['Score'] = '1'  # regressão: melhor nota obtida promovida a máxima
            with gzip.open(base / 'dataset/MainTable.csv.gz', 'wt', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=list(linhas[0]))
                writer.writeheader()
                writer.writerows(linhas)
            auditoria.verificar_normalizacao(base / 'dataset')
            self.assertEqual(len(auditoria.erros), 1)


    def test_configuracao_real_distingue_maxima_dois_zero_escala_e_atividade_ausente(self):
        from anonimizacao import config
        from anonimizacao.pipeline import gerar_tabelas
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            fonte = base / 'fonte.tsv'
            cabecalho = ('nome_do_curso\tid_da_atividade_vpl\tnome_da_atividade\tid_do_usuario\t'
                         'matricula\tnome_do_aluno\tid_da_submissao\tdata_do_envio\tnota\n')
            linhas = ''.join(f'NULL\t{i}\tExercicio\t10\t\t\t{100+i}\t2024-01-01 00:00:0{i}\t1\n'
                             for i in range(1, 5))
            fonte.write_text(cabecalho + linhas, encoding='utf-8')
            atividades = base / 'mdl_vpl.tsv'
            atividades.write_text('id\tgrade\n1\t2\n2\t0\n3\t-5\n', encoding='utf-8')
            with patch.object(config, 'DIR_REVISAO', base / 'revisao'), \
                 patch.object(config, 'DIR_PROCESSAMENTO', base), \
                 patch.object(config, 'DIR_ENTRADA', base / 'entrada'):
                gerar_tabelas(destino=base / 'dataset', relatorio=fonte,
                              moodle=base / 'ausente.tsv', destino_json=base / 'json',
                              atividades=atividades)
            with gzip.open(base / 'dataset/MainTable.csv.gz', 'rt', encoding='utf-8') as f:
                registros = list(csv.DictReader(f))
            self.assertEqual([r['Score'] for r in registros], ['0.5', '', '', ''])
            self.assertEqual([r['X-Grade'] for r in registros], ['1'] * 4)
            with (base / 'dataset/LinkTables/Problem.csv').open(encoding='utf-8') as f:
                qs = list(csv.DictReader(f))
            self.assertEqual([q['X-MaxGradeSource'] for q in qs],
                             ['configurada', 'sem-avaliacao', 'escala-nao-numerica', 'atividade-ausente'])
            self.assertEqual([q['X-ConfiguredGrade'] for q in qs], ['2', '0', '-5', ''])
