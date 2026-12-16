# Submissões por pessoa e questão

Análise integral de `dataset/MainTable.csv.gz`, sem modificar os dados.

## Resultados

| Medida | Valor |
| --- | ---: |
| Submissões | 1.420.954 |
| Pares pessoa–questão observados | 188.920 |
| Mediana de submissões por par | 4 |
| Terceiro quartil | 9 |
| Pares com mais de uma submissão | 145.775 (77,16%) |

A unidade de análise é o par `SubjectID`–`ProblemID`, contando as linhas
`Submit`. Inclui todos os anos e todas as pessoas, com envios salvos e avaliados,
independentemente de nota. Não classifica os participantes por papel, não
deduplica código e não usa o maior `Attempt` como contagem. Pares sem envios
não entram no cálculo; os valores não representam avaliações nem soluções
distintas. Os quartis usam interpolação linear inclusiva, na posição
`(n - 1) * p`, com índice inicial zero.

## Reprodução

Na raiz do pacote, com Python 3.10 ou superior:

```bash
python processamento/analise_tentativas.py
python -B -m unittest discover -s processamento/testes -p test_analise_tentativas.py
```

A análise requer apenas a biblioteca padrão. Aceita como primeiro argumento
uma pasta com a MainTable, o CSV/gzip ou um ZIP com uma única MainTable.
`--saida PASTA` seleciona o diretório dos resultados. Sem argumentos, lê
`dataset/` e grava nesta pasta.

- `resumo.json`: estatísticas, método e SHA-256 do texto da tabela em UTF-8,
  preservando os terminadores de linha.
- `distribuicao.csv`: quantidade e percentual de pares para cada número de envios.
- `trecho_artigo.tex`: descrição sucinta dos resultados para uso no artigo.
- `teste_leitor_externo.json`: evidências do teste de leitura externa.
- `leitor_externo/origem.json`: repositório, commit, URL e hash da ferramenta externa.

As saídas são agregadas, sem identificadores individuais. Quatro testes verificam
o agrupamento, os quartis, a independência do campo Attempt, a rejeição de IDs
ausentes e a equivalência de leitura CSV/ZIP com gzip.

## Teste de leitura externa

Foi utilizado o leitor `ProgSnap2.py` do
[CSEDM Data Challenge](https://github.com/YangAzure/CSEDMDataChallenge), no commit
`92c4735605e9b86af38c51402bded6fc14d6ec41`, sem modificações.
A cópia da ferramenta não integra esta distribuição; o comando abaixo baixa
o arquivo original para uma pasta temporária e confere seu SHA-256 antes de
executá-lo. Nenhum dado do conjunto é enviado pela rede.

```bash
python -m pip install pandas==2.2.3
python -B processamento/testar_leitor_progsnap2.py --baixar-leitor
```

Para execução sem rede, baixe previamente a URL registrada em
`leitor_externo/origem.json` e use:

```bash
python -B processamento/testar_leitor_progsnap2.py --modulo CAMINHO/ProgSnap2.py
```

O teste descompacta a MainTable em uma pasta temporária, preserva os metadados
e as LinkTables e usa os métodos originais do leitor para carregá-los.
Foram lidos 1.420.954 eventos, os metadados e três tabelas auxiliares: 1.861
pessoas, 10.641 questões e 153 linhas de turmas (152 turmas e OUTRAS).
Os cálculos com `groupby` e `quantile` do pandas reproduziram o total de pares,
a mediana, o terceiro quartil e a proporção de pares com múltiplos envios.

O leitor emitiu um `DtypeWarning` durante a inferência de tipos mistos em
`CourseSectionID`, sem impedir a leitura ou a reprodução dos resultados.

Este teste demonstra compatibilidade de leitura das tabelas e metadados;
não certifica conformidade integral com ProgSnap2. A leitura do código-fonte
não foi testada com essa ferramenta, que utiliza `CodeStates.csv`, enquanto
este conjunto declara a representação `Directory`, no formato versão 6.
