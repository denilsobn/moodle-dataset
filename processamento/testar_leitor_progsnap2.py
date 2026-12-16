"""Teste de leitura das tabelas com o leitor externo do CSEDM Data Challenge.

Não é certificação de conformidade ProgSnap2, nem teste dos arquivos de código.
O leitor original usa CodeStates.csv para ler código; nosso pacote usa pastas.
Requer pandas. --baixar-leitor obtém uma cópia verificada da ferramenta externa.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile


def main():
    raiz = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    entrada_padrao = raiz / 'publicar_zenodo.zip' if (raiz / 'publicar_zenodo.zip').exists() else raiz / 'dataset'
    parser.add_argument('entrada', type=Path, nargs='?', default=entrada_padrao)
    parser.add_argument('--evidencias', type=Path, default=raiz / 'analises/tentativas')
    parser.add_argument('--modulo', type=Path, help='Cópia local de ProgSnap2.py, conferida pelo hash registrado.')
    parser.add_argument('--baixar-leitor', action='store_true', help='Baixa a versão original registrada antes do teste.')
    args = parser.parse_args()
    externo = args.evidencias / 'leitor_externo'
    origem = json.loads((externo / 'origem.json').read_text(encoding='utf-8'))
    if not args.modulo and not args.baixar_leitor:
        parser.error('Use --baixar-leitor ou --modulo caminho/ProgSnap2.py.')
    esperado = json.loads((args.evidencias / 'resumo.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='leitura_', dir=args.evidencias) as tmp:
        pasta = Path(tmp)
        modulo = args.modulo
        if args.baixar_leitor:
            if args.modulo:
                parser.error('Escolha apenas --baixar-leitor ou --modulo.')
            modulo = pasta / 'ProgSnap2.py'
            with urllib.request.urlopen(origem['url'], timeout=60) as resposta:
                modulo.write_bytes(resposta.read())
        if hashlib.sha256(modulo.read_bytes()).hexdigest() != origem['sha256']:
            raise ValueError('O leitor externo foi modificado.')
        spec = importlib.util.spec_from_file_location('leitor_csedm', modulo)
        leitor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(leitor)
        if args.entrada.is_dir():
            for nome in ['DatasetMetadata.csv', 'LinkTables/Subject.csv',
                         'LinkTables/Problem.csv', 'LinkTables/CourseSection.csv']:
                destino = pasta / nome
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(args.entrada / nome, destino)
            comprimida = args.entrada / 'MainTable.csv.gz'
            if comprimida.exists():
                with gzip.open(comprimida, 'rb') as src, (pasta / 'MainTable.csv').open('wb') as dst:
                    shutil.copyfileobj(src, dst)
            else:
                shutil.copyfile(args.entrada / 'MainTable.csv', pasta / 'MainTable.csv')
        else:
            with zipfile.ZipFile(args.entrada) as pacote:
                # Materializa apenas as tabelas públicas, em uma pasta temporária.
                membros = [n for n in pacote.namelist() if n.endswith('dataset/MainTable.csv.gz')]
                if len(membros) != 1:
                    raise ValueError('O ZIP deve conter uma única dataset/MainTable.csv.gz.')
                prefixo = membros[0][:-len('MainTable.csv.gz')]
                tabelas = ['DatasetMetadata.csv', 'LinkTables/Subject.csv',
                           'LinkTables/Problem.csv', 'LinkTables/CourseSection.csv']
                for nome in tabelas:
                    destino = pasta / nome
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    with pacote.open(prefixo + nome) as src, destino.open('wb') as dst:
                        shutil.copyfileobj(src, dst)
                with pacote.open(prefixo + 'MainTable.csv.gz') as src:
                    with gzip.GzipFile(fileobj=src) as gz, (pasta / 'MainTable.csv').open('wb') as dst:
                        shutil.copyfileobj(gz, dst)
        dados = leitor.ProgSnap2Dataset(str(pasta))
        eventos = dados.get_main_table()
        assert len(eventos) == esperado['total_linhas']
        assert len(dados.get_subject_ids()) == esperado['total_pessoas']
        assert len(dados.get_problem_ids()) == esperado['total_questoes']
        assert eventos['Order'].is_monotonic_increasing
        links = {n: len(dados.load_link_table(n)) for n in dados.list_link_tables()}
        submissoes = eventos.loc[eventos['EventType'].eq('Submit')]
        assert submissoes[['SubjectID', 'ProblemID']].notna().all().all()
        contagens = submissoes.groupby(['SubjectID', 'ProblemID']).size()
        calculos = {
            'total_pares': int(len(contagens)),
            'mediana': float(contagens.median()),
            'terceiro_quartil': float(contagens.quantile(0.75, interpolation='linear')),
            'percentual_pares_com_mais_de_uma_submissao': float(contagens.gt(1).mean() * 100),
        }
        for chave, valor in calculos.items():
            assert math.isclose(valor, esperado[chave], rel_tol=1e-12), chave
        evidencia = {
            'resultado': 'sucesso',
            'escopo': 'Leitura integral da MainTable, metadados e três LinkTables pelo leitor externo; reprodução das estatísticas com pandas.',
            'limite': 'Não certifica conformidade integral com a especificação. Não testa leitura do código: o leitor usa CodeStates.csv, e este dataset usa representação Directory.',
            'preparo': 'Descompactar MainTable.csv.gz; preservar DatasetMetadata.csv e LinkTables/. Nenhum campo renomeado e nenhuma alteração no leitor.',
            'ferramenta': origem,
            'versao_pandas': leitor.pd.__version__,
            'versao_formato': str(dados.get_metadata_property('Version')),
            'representacao_codigo': str(dados.get_metadata_property('CodeStateRepresentation')),
            'total_eventos': int(len(eventos)),
            'link_tables_linhas': links,
            'estatisticas_reproduzidas': calculos,
            'sha256_tabela_utf8': esperado['sha256_tabela_utf8'],
        }
    (args.evidencias / 'teste_leitor_externo.json').write_text(json.dumps(evidencia, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(evidencia, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
