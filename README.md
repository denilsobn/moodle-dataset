# Submissões de programação no VPL/Moodle (2020–2026) — dataset anônimo

Todas as submissões feitas no [Virtual Programming Lab (VPL)](https://vpl.dis.ulpgc.es/)
do Moodle de uma universidade pública brasileira entre junho de 2020 e agosto de
2026: nota de cada envio, número da tentativa, turma, questão e o código-fonte
enviado.

O repositório traz **o dataset inteiro**, em dois formatos com o mesmo conteúdo:

- **`dataset/`** — formato [ProgSnap2](https://cssplice.org/progsnap2/), o padrão
  da área para dados de submissões de programação: tabelas CSV e o código de
  cada envio;
- **`json/`** — as mesmas submissões em JSON, organizadas por ano e por turma
  (lista de envios e árvore questão → estudante → tentativas).

Os identificadores de pessoa e submissão são substituídos por números
sequenciais, sem publicar uma tabela de correspondência. O tratamento de
identificadores em textos e código segue as regras e limitações descritas no
[método de anonimização](processamento/ANONIMIZACAO.md).

| | |
| --- | ---: |
| Submissões | 1.420.954 |
| Pessoas | 1.861 |
| Questões do VPL | 10.641 |
| Turmas | 152 (+ 11 turmas pequenas agregadas) |
| Arquivos de código | 1.946.325 |
| Período | 28/06/2020 a 24/08/2026 |

| Ano | Submissões | Pessoas | Questões | Arquivos de código |
| --- | ---: | ---: | ---: | ---: |
| 2020 | 38.041 | 218 | 234 | 52.370 |
| 2021 | 34.571 | 336 | 186 | 61.162 |
| 2022 | 25.312 | 61 | 134 | 28.095 |
| 2023 | 430.601 | 703 | 2.396 | 550.240 |
| 2024 | 284.969 | 684 | 2.020 | 331.604 |
| 2025 | 395.910 | 853 | 3.567 | 645.766 |
| 2026 | 211.550 | 768 | 2.801 | 277.088 |

---

## Estrutura do repositório

```
dataset/                         formato ProgSnap2
├── README.txt                   resumo e contato (exigido pelo ProgSnap2)
├── DatasetMetadata.csv          propriedades do dataset
├── MainTable.csv.gz             uma linha por submissão
├── LinkTables/
│   ├── Subject.csv              uma linha por pessoa
│   ├── Problem.csv              uma linha por questão
│   └── CourseSection.csv        uma linha por turma
└── CodeStates/                  código enviado em partes de até 45 MB
    ├── 2020_01.tar.zst
    ├── …
    └── 2026_01.tar.zst          extraem para <ano>/<id_submissao>/<arquivos>

json/                            as mesmas submissões em JSON
└── <ano>/
    ├── jsonl/submissoes_<ano>.jsonl.gz          um envio por linha
    ├── achatados/turma_<ano>_<turma>.json.gz    lista dos envios da turma
    └── agregados/turma_<ano>_<turma>.json.gz    questão → estudante → tentativas
```

Esta distribuição é adaptada para o GitHub, sem Git LFS. As tabelas e os arquivos
JSON estão compactados com gzip; o código-fonte está dividido em pacotes
independentes `.tar.zst` de até 45 MB, sem redução das submissões.
O arquivo `SHA256SUMS` contém os hashes dos arquivos para conferir a integridade
do download (`sha256sum -c SHA256SUMS` na raiz).

Os arquivos `.gz` abrem direto em Python e no pandas, sem descompactar. Para
extrair o código:

```bash
cd dataset/CodeStates
for f in *.tar.zst; do zstd -dc "$f" | tar -xf -; done
```

Cada envio aponta para a pasta do seu código: `CodeStateID` na `MainTable` e
`link_codigo` no JSON (`2024/512345` → `dataset/CodeStates/2024/512345/`).

---

## Formato ProgSnap2 (`dataset/`)

### `MainTable.csv.gz`

Uma linha por submissão ao VPL (evento `Submit`), em ordem cronológica.

| Coluna | Tipo | Descrição |
| --- | --- | --- |
| `EventID` | inteiro | Identificador da submissão: 1, 2, 3… na ordem cronológica |
| `Order` | inteiro | Ordem cronológica global (igual a `EventID`) |
| `SubjectID` | inteiro | Pessoa que enviou, numerada pela ordem da primeira submissão; é a mesma pessoa em todas as turmas e anos |
| `ToolInstances` | texto | Sempre `VPL` |
| `EventType` | texto | Sempre `Submit` |
| `CodeStateID` | texto | Pasta do código: `<ano>/<EventID>` dentro de `CodeStates/` |
| `ServerTimestamp` | data-hora | Momento do envio, horário local, sem fuso (`2024-03-12T14:03:27`) |
| `ServerTimezone` | fuso | Sempre `-0300` (Fortaleza) |
| `CourseSectionID` | texto | Turma; junta com `LinkTables/CourseSection.csv`. Vazio quando o curso foi apagado do Moodle (todas as submissões de 2020 a 2022) |
| `ProblemID` | inteiro | Questão do VPL; junta com `LinkTables/Problem.csv` |
| `Attempt` | inteiro | Número da tentativa da pessoa naquela questão (1 = primeira) |
| `Score` | real 0–1 | `X-Grade / mdl_vpl.grade`, usando a máxima numérica positiva da atividade na exportação. Vazio sem nota, sem máxima disponível, em configuração não numérica ou se a nota ultrapassa a escala |
| `X-Grade` | real | Nota original preservada, sem reescalonamento. Vazio se não avaliada |
| `X-ManualGrade` | booleano | `true` quando a nota foi dada por uma pessoa (docente ou monitor); `false` quando veio da correção automática ou não houve nota |

### `LinkTables/`

| Arquivo | Coluna | Descrição |
| --- | --- | --- |
| `Subject.csv` | `SubjectID` | Pessoa (mesmo número da `MainTable`) |
| | `X-IsGrader` | `true` para as 21 pessoas que corrigiram submissões à mão; indica atuação em correções, sem determinar o papel acadêmico |
| `Problem.csv` | `ProblemID` | Id da questão no VPL |
| | `X-Title` | Título da questão, sem dados pessoais |
| | `X-MaxGrade` | Máxima numérica positiva configurada em `mdl_vpl.grade`. Vazio se a atividade está ausente, sem avaliação ou usa escala não numérica |
| | `X-ObservedMaxGrade` | Maior nota efetivamente registrada na questão; vazio se nenhuma submissão tem nota |
| | `X-MaxGradeSource` | `configurada`, `atividade-ausente`, `sem-avaliacao` ou `escala-nao-numerica` |
| | `X-ConfiguredGrade` | Valor bruto da configuração: positivo = máxima numérica; zero = sem avaliação; negativo = referência a escala; vazio = atividade ausente |
| `CourseSection.csv` | `CourseSectionID` | Turma. `OUTRAS` agrega as 11 turmas com menos de 5 pessoas |
| | `X-CourseCode` | Código da disciplina (vazio em turmas antigas e espaços livres) |
| | `X-CourseName` | Nome da disciplina ou do espaço (ex.: monitoria) |
| | `X-Section` | Turma (01A, 02A…) |
| | `X-Term` | Semestre (2023.1 a 2026.2); vazio em espaços sem oferta formal |

### `CodeStates/`

Formato *Directory* do ProgSnap2: uma pasta por submissão, com os arquivos
enviados e o nome original. As 1.420.954 pastas de submissão foram mantidas.
Na origem, 1.387 estavam vazias; outras 324 ficaram vazias após a exclusão
de arquivos binários, totalizando **1.711 submissões sem arquivo publicado**.
Classificação por extensão dos 1.946.325 arquivos publicados: C (40,09%),
Java (29,90%), C++ (13,73%), Python (6,09%), SQL (3,86%) e demais categorias
(6,33%). Os percentuais são por **arquivo**, não por submissão, e incluem
arquivos de apoio; a extensão é um indicador, não uma identificação pelo conteúdo.

As demais categorias incluem cabeçalhos `.h` compartilhados por C/C++ (4,03%),
arquivos sem extensão (0,78%), TypeScript (0,58%), Prolog (0,26%), Haskell
(0,18%), Assembly (0,16%) e texto `.txt`/`.md` (0,12%), além de Go, JavaScript
e outras extensões menos frequentes. Cabeçalhos não foram atribuídos
arbitrariamente a C ou C++; extensões desconhecidas não são tratadas como
linguagens confirmadas.

---

## JSON (`json/`)

A organização do primeiro script que estruturou o relatório do Moodle, agora
anônima. Para cada ano (ano da data do envio) há três visões dos mesmos envios:

| Pasta | Arquivo | Conteúdo |
| --- | --- | --- |
| `jsonl/` | `submissoes_<ano>.jsonl.gz` | todos os envios do ano, um objeto JSON por linha, em ordem cronológica |
| `achatados/` | `turma_<ano>_<turma>.json.gz` | lista (array) com os envios daquela turma |
| `agregados/` | `turma_<ano>_<turma>.json.gz` | árvore da turma: questão → estudante → lista de tentativas |

`<turma>` é o `CourseSectionID` (`QXD0001-05A-2024.1`, `LIVRE-FUP-IS-FUN`…),
`OUTRAS` para as turmas pequenas agregadas e `SEM-TURMA` para 2020 a 2022.

Cada envio, em `jsonl/` e `achatados/`:

```json
{
  "id_submissao": 533525,
  "id_aluno": 1033,
  "turma": "QXD0001-05A-2024.1",
  "curso": "FUNDAMENTOS DE PROGRAMAÇÃO",
  "id_atividade": 15972,
  "nome_atividade": "[ope] Repartindo prêmio da loteria",
  "data_envio": "2024-03-09T17:02:39-03:00",
  "tentativa": 19,
  "nota": null,
  "nota_normalizada": null,
  "nota_manual": false,
  "link_codigo": "dataset/CodeStates/2024/533525"
}
```

| Campo | Equivale na `MainTable` |
| --- | --- |
| `id_submissao` | `EventID` |
| `id_aluno` | `SubjectID` |
| `turma` | `CourseSectionID` |
| `curso` | `X-CourseName` da turma |
| `id_atividade`, `nome_atividade` | `ProblemID`, `X-Title` |
| `data_envio` | `ServerTimestamp` + `ServerTimezone` |
| `tentativa` | `Attempt` |
| `nota`, `nota_normalizada`, `nota_manual` | `X-Grade`, `Score`, `X-ManualGrade` |
| `link_codigo` | pasta do `CodeStateID` |

Em `agregados/`, a chave de primeiro nível é `"<id_atividade> - <nome_atividade>"`,
a de segundo nível é o `id_aluno` e o valor é a lista de tentativas:

```json
{
  "17392 - Imprimindo Sufixos de uma Palavra": {
    "130": [
      {"id_submissao": 541922, "tentativa": 1, "data_envio": "2024-03-18T23:33:39-03:00",
       "nota": 10.0, "nota_normalizada": 1.0, "nota_manual": false,
       "link_codigo": "dataset/CodeStates/2024/541922"}
    ]
  }
}
```

---

## De onde vem a nota

O VPL guarda uma nota por submissão e registra quem a deu no campo `grader`: `0`
quando a nota veio da correção automática por casos de teste, e o id do usuário
quando alguém corrigiu pela interface (a nota manual substitui a automática no
mesmo registro). Nos dados, a nota automática chega em mediana 5 segundos depois
do envio; as notas manuais chegaram em mediana 6,5 dias depois.

| Nota | Manual | Significado | Submissões |
| --- | --- | --- | ---: |
| preenchida | não | nota automática do VPL | 768.709 |
| preenchida | sim | nota dada por docente/monitor | 4.965 |
| vazia | não | não avaliada (salva sem executar os testes) | 647.280 |

---

## Como os dados foram obtidos

1. **Extração.** Do banco do Moodle foram exportadas a tabela
   `mdl_vpl_submissions` (uma linha por envio: atividade, usuário, data, nota e
   quem deu a nota) e o relatório `relatorio_com_notas`, que junta essa tabela
   às de atividades (`mdl_vpl`), cursos (`mdl_course`) e usuários (`mdl_user`).
   Os arquivos enviados foram exportados em um pacote por ano, com uma pasta
   por submissão.
2. **Estruturação.** O relatório virou o elo entre notas, pessoas e arquivos, e
   foi organizado em JSON por ano e por turma.
3. **Conferência.** Não há submissão repetida; cada submissão tem exatamente
   uma pasta de código e vice-versa; atividade e usuário coincidem com a tabela
   de origem. A conferência mostrou que o campo "matrícula" era o CPF e que as
   datas estavam no horário local, não em UTC.
4. **Anonimização**, descrita abaixo.
5. **Formatação** em ProgSnap2 e JSON e **auditoria automática**: um programa
   relê todas as tabelas e todos os arquivos de código verificando os padrões
   de identificação e autoria tratados, e confere que cada pasta de código
   corresponde a uma linha da `MainTable`.

## Anonimização

O código do processamento e suas instruções estão em
[`processamento/`](processamento/README.md).

| Dado da exportação | No dataset |
| --- | --- |
| Nome, CPF, e-mail | removidos |
| Id de usuário e de submissão do Moodle | substituídos por inteiros sequenciais (`SubjectID`/`id_aluno`, `EventID`/`id_submissao`); a correspondência não é gravada |
| Quem corrigiu cada submissão | removido; resta só a indicação de nota manual e de quem também corrigiu |
| Turma com menos de 5 pessoas | agregada em `OUTRAS` |
| Nome de pessoa no título da questão ou no nome do curso | removido (`[NOME REMOVIDO]`) |
| Conteúdo de linhas de autoria, matrículas, CPFs e e-mails no código-fonte | substituídos por marcadores (`[NOME REMOVIDO]`, `[MATRICULA REMOVIDA]`…) |
| Arquivos binários enviados (.zip, .pdf, executáveis) | não publicados (1.615 arquivos) |
| Disciplina, turma, semestre, questão, data, nota | mantidos |

No código-fonte, o conteúdo de linhas de autoria em comentários, como `@author`
e `Aluno:`, matrículas, CPFs e e-mails é substituído por marcadores. Arquivos
binários não são publicados. Arquivos textuais sem ocorrência dos padrões
tratados são preservados byte a byte. As escolhas e limitações estão em
[Método de anonimização](processamento/ANONIMIZACAO.md).

## Exemplos de uso

```python
import pandas as pd

eventos = pd.read_csv("dataset/MainTable.csv.gz")
pessoas = pd.read_csv("dataset/LinkTables/Subject.csv")

sem_correcao_manual = pessoas.loc[~pessoas["X-IsGrader"], "SubjectID"]
eventos = eventos[eventos["SubjectID"].isin(sem_correcao_manual)]
```

```python
import gzip, json

with gzip.open("json/2024/agregados/turma_2024_QXD0010-01A-2024.1.json.gz", "rt", encoding="utf-8") as f:
    arvore = json.load(f)

envios = pd.read_json("json/2024/jsonl/submissoes_2024.jsonl.gz", lines=True)
```

- `Score`/`nota_normalizada` usam a **máxima configurada na atividade**, obtida
  pela ligação de `ProblemID` com `mdl_vpl.id`: nota dividida por `mdl_vpl.grade`
  positivo, arredondada a quatro casas decimais.
- Zero é uma nota válida. Configuração ausente, zero ou não numérica e notas
  fora de `[0, máxima]` resultam em Score vazio, preservando a nota original
  em `X-Grade`/`nota`.

Detalhes, cobertura, exceções e fontes oficiais estão na
[documentação da normalização](processamento/NORMALIZACAO_VPL.md).

- Ferramentas que exigem `MainTable.csv` sem compactação: `gunzip -k MainTable.csv.gz`.

## Análise descritiva e teste de leitura externa

Nos 188.920 pares pessoa–questão observados, o número de submissões apresentou
mediana de 4 e terceiro quartil de 9; 77,16% dos pares tiveram mais de um envio.
A contagem inclui envios salvos e avaliados de todas as pessoas.

A MainTable, os metadados e as três LinkTables foram carregados pelo leitor
externo `ProgSnap2.py` do CSEDM Data Challenge, sem alterações na ferramenta,
após descompactação da tabela principal. Esse teste abrange as tabelas e os
metadados, sem certificar conformidade integral ou a leitura do código-fonte.

Scripts, resultados e instruções estão em
[Análise de submissões por pessoa e questão](analises/tentativas/README.md).

## Limitações

- As submissões de 2020 a 2022 perderam a turma: os cursos foram apagados do
  Moodle antes da exportação.
- A função de cada usuário não pode ser determinada em todo o período, pois os
  papéis registrados no Moodle variam conforme o contexto e não possuem
  histórico completo nas fontes disponíveis. `X-IsGrader` só marca quem
  corrigiu à mão.
- Nomes fora dos formatos de autoria e grafias imprevistas podem escapar às
  regras. As verificações cobrem os padrões implementados, sem garantir
  ausência de toda informação identificadora.
- **Cobertura das configurações de nota:** das 10.641 questões, 42 não foram
  encontradas na exportação de atividades (2.178 submissões) e 43 estão
  configuradas sem atribuição de nota (`grade=0`; 690 submissões). Essas
  submissões permanecem no dataset, com Score vazio. Entre os registros dessas
  85 questões, 1.118 possuem nota original, que foi preservada.
- Quatro submissões têm nota acima da máxima configurada. A nota original foi
  mantida, com Score vazio; os dados disponíveis não esclarecem a causa.
- As máximas refletem a configuração na data da exportação. Não há histórico
  para confirmar qual configuração valia no momento de cada envio.
- Notas normalizadas não garantem equivalência de dificuldade ou de critérios
  de avaliação entre questões.


## Licença e citação

- Dados (`dataset/` e `json/`): [CC BY 4.0](dataset/LICENSE). Ao usar, não tente
  identificar as pessoas.
- Código (`processamento/`): [MIT](LICENSE).
- Como citar: veja [`CITATION.cff`](CITATION.cff).
