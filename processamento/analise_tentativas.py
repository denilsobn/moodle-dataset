"""Descrição das submissões por par pessoa--questão, sem dependências externas.

Aceita MainTable.csv[.gz], a pasta do dataset ou o ZIP do depósito.
Inclui todos os envios Submit, salvos e avaliados, de todas as pessoas.
Conta linhas por (SubjectID, ProblemID), sem usar a maior coluna Attempt.
Exporta apenas estatísticas agregadas, sem identificadores individuais.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import statistics
import zipfile


@contextmanager
def abrir_tabela(entrada: Path):
    if entrada.is_dir():
        candidatos = [entrada / n for n in ('MainTable.csv.gz', 'MainTable.csv')]
        encontrados = [p for p in candidatos if p.is_file()]
        if len(encontrados) != 1:
            raise ValueError('Informe uma pasta com uma única MainTable.csv[.gz].')
        entrada = encontrados[0]
    if entrada.suffix.lower() == '.zip':
        with zipfile.ZipFile(entrada) as pacote:
            nomes = [n for n in pacote.namelist()
                     if Path(n).name in ('MainTable.csv.gz', 'MainTable.csv')]
            if len(nomes) != 1:
                raise ValueError('O ZIP deve conter uma única MainTable.csv[.gz].')
            with pacote.open(nomes[0]) as bruto:
                if nomes[0].endswith('.gz'):
                    with gzip.GzipFile(fileobj=bruto) as gz:
                        with io.TextIOWrapper(gz, encoding='utf-8-sig', newline='') as texto:
                            yield texto
                else:
                    with io.TextIOWrapper(bruto, encoding='utf-8-sig', newline='') as texto:
                        yield texto
    else:
        abrir = gzip.open if entrada.suffix.lower() == '.gz' else open
        with abrir(entrada, 'rt', encoding='utf-8-sig', newline='') as texto:
            yield texto


def analisar(texto):
    leitor = csv.DictReader(texto)
    obrigatorias = {'SubjectID', 'ProblemID', 'EventType'}
    if not obrigatorias.issubset(leitor.fieldnames or []):
        raise ValueError('Faltam colunas obrigatórias: ' + ', '.join(sorted(obrigatorias)))
    pares = Counter()
    eventos = Counter()
    for numero, linha in enumerate(leitor, 2):
        eventos[linha['EventType']] += 1
        if linha['EventType'] != 'Submit':
            continue
        pessoa, questao = linha['SubjectID'], linha['ProblemID']
        if not pessoa or not questao:
            raise ValueError(f'Pessoa ou questão ausente na linha {numero}.')
        pares[(pessoa, questao)] += 1
    if not pares:
        raise ValueError('Nenhum par pessoa--questão com submissões.')
    valores = list(pares.values())
    distribuicao = Counter(valores)
    total = len(pares)
    repetidos = total - distribuicao[1]
    quartis = statistics.quantiles(valores, n=4, method='inclusive') if total > 1 else valores * 3
    resultado = {
        'unidade': 'par pessoa--questão observado',
        'escopo': 'Todos os eventos Submit; envios salvos e avaliados; todas as pessoas; sem deduplicação de código.',
        'metodo_quartis': 'Interpolação linear inclusiva, posição (n-1)*p nos valores ordenados (base zero).',
        'total_linhas': sum(eventos.values()),
        'eventos_por_tipo': dict(sorted(eventos.items())),
        'total_submissoes': sum(valores),
        'total_pessoas': len({p for p, _ in pares}),
        'total_questoes': len({q for _, q in pares}),
        'total_pares': total,
        'pares_com_uma_submissao': distribuicao[1],
        'pares_com_mais_de_uma_submissao': repetidos,
        'percentual_pares_com_mais_de_uma_submissao': 100 * repetidos / total,
        'minimo': min(valores),
        'primeiro_quartil': quartis[0],
        'mediana': statistics.median(valores),
        'terceiro_quartil': quartis[2],
        'maximo': max(valores),
        'media': statistics.mean(valores),
    }
    if sum(k * v for k, v in distribuicao.items()) != eventos['Submit']:
        raise AssertionError('A distribuição não preserva a contagem de submissões.')
    return resultado, distribuicao


def main():
    raiz = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    entrada_padrao = raiz / 'publicar_zenodo.zip' if (raiz / 'publicar_zenodo.zip').exists() else raiz / 'dataset'
    parser.add_argument('entrada', type=Path, nargs='?', default=entrada_padrao)
    parser.add_argument('--saida', type=Path, default=raiz / 'analises/tentativas')
    args = parser.parse_args()
    with abrir_tabela(args.entrada) as texto:
        resultado, distribuicao = analisar(texto)
    # Identifica o conteúdo efetivamente analisado, normalizado para UTF-8.
    digest = hashlib.sha256()
    with abrir_tabela(args.entrada) as texto:
        for linha in texto:
            digest.update(linha.encode('utf-8'))
    resultado['sha256_tabela_utf8'] = digest.hexdigest()
    args.saida.mkdir(parents=True, exist_ok=True)
    (args.saida / 'resumo.json').write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (args.saida / 'distribuicao.csv').open('w', encoding='utf-8', newline='') as f:
        escritor = csv.writer(f)
        escritor.writerow(['submissoes_por_par', 'quantidade_pares', 'percentual_pares'])
        for n, quantidade in sorted(distribuicao.items()):
            escritor.writerow([n, quantidade, 100 * quantidade / resultado['total_pares']])
    def numero(n):
        return f'{n:g}'.replace('.', ',')
    total = f"{resultado['total_pares']:,}".replace(',', '.')
    percentual = f"{resultado['percentual_pares_com_mais_de_uma_submissao']:.2f}".replace('.', ',')
    trecho = (f'Nos {total} pares pessoa--questão observados, a quantidade de submissões '
              f'apresentou mediana de {numero(resultado["mediana"])} e terceiro quartil de '
              f'{numero(resultado["terceiro_quartil"])}; {percentual}\\% dos pares tiveram '
              'mais de uma submissão, considerando envios salvos e avaliados.\n')
    (args.saida / 'trecho_artigo.tex').write_text(trecho, encoding='utf-8')
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    print(trecho)


if __name__ == '__main__':
    main()
