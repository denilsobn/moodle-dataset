# Processamento

Geração e anonimização do dataset em ProgSnap2 (`dataset/`) e JSON (`json/`).
Requer Python 3.10+. Para processar os pacotes de código, requer suporte a
Zstandard: Python 3.14+, o pacote `zstandard` ou o executável `zstd` no PATH.

## Entradas

As fontes contêm dados pessoais e não são distribuídas.

| Arquivo | Conteúdo |
| --- | --- |
| `../relatorio_com_notas.tsv` | Submissões, atividades, cursos, usuários, datas e notas |
| `../tabelas/mdl_vpl_submissions.tsv` | Submissões do VPL e identificação do avaliador (`grader`) |
| `../tabelas/mdl_vpl.tsv` | Configuração das atividades, incluindo `id` e `grade` |
| `../submissoes/<ano>.tar.zst` | Arquivos enviados, em `<ano>/<atividade>_<usuário>_<submissão>/` |
| `entrada/redacoes_manuais.txt` | Opcional: redações literais em títulos e nomes de cursos; modelo em `redacoes_manuais.exemplo.txt` |

## Execução

Execute dentro de `processamento/`:

```bash
python -m anonimizacao tabelas            # Gera tabelas ProgSnap2 e as três visões JSON
python -m anonimizacao codigo --saida /tmp/codestates_anuais  # Gera pacotes anuais em área separada
python -m anonimizacao verificar          # Verifica tabelas e JSON
python -m anonimizacao verificar-codigo   # Verifica os pacotes de código
python -m unittest discover -s testes
```

Para selecionar anos de código, use `codigo --anos 2023 2024`. Para fornecer
outra exportação de atividades, use `tabelas --atividades caminho/mdl_vpl.tsv`.

## Divisão dos pacotes para GitHub

Na raiz do repositório, execute o script com os pacotes anuais anonimizados
(origem distinta do destino):

```bash
python processamento/dividir_codestates.py /tmp/codestates_anuais dataset/CodeStates --max-size-mb 45
```

A divisão mantém as pastas de submissão inteiras e os arquivos de cada parte
independentemente extraíveis. Pacotes anuais que já cabem no limite apenas
recebem o sufixo `_01`. Para regenerar a partir dos dados brutos, gere os
pacotes anuais em uma área separada antes da divisão; não misture pacotes
anuais e partes no diretório de publicação.

## Saídas e validação

- `dataset/`: tabelas ProgSnap2 e pacotes de código em `CodeStates/`.
- `json/`: visões por ano e turma, com os mesmos identificadores e notas.
- `estatisticas_tabelas.json` e `estatisticas_codigo.json`: estatísticas agregadas.
- `revisao_local/`: registros locais para revisão das remoções; fora da publicação.

Os identificadores de pessoas e submissões são substituídos por números
sequenciais, sem gravar uma tabela de correspondência. O processamento trata
identificadores e linhas de autoria e agrega turmas com menos de cinco pessoas.

As regras, suas justificativas e limitações estão em
[Método de anonimização](ANONIMIZACAO.md).

O Score usa a máxima configurada na atividade. A fórmula, a cobertura das
configurações e os casos sem Score estão em [Normalização das notas](NORMALIZACAO_VPL.md).

As verificações conferem os padrões tratados, a estrutura dos registros, a
normalização das notas e a correspondência com os arquivos de código.

## Análise descritiva e leitura externa

Na raiz do pacote:

```bash
python processamento/analise_tentativas.py
python -B processamento/testar_leitor_progsnap2.py --baixar-leitor
```

A análise usa apenas a biblioteca padrão. O teste externo requer pandas
(execução verificada com 2.2.3) e baixa a versão registrada do leitor do CSEDM
Data Challenge, conferindo seu hash antes da execução. Abrange as tabelas e
os metadados; não certifica o formato inteiro nem a leitura do código-fonte.
Resultados, escopo e instruções de reprodução, incluindo execução sem rede,
estão em [Análise de tentativas](../analises/tentativas/README.md).
