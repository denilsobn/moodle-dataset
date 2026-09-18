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

Os dados são **anônimos**: não há nome, CPF, e-mail nem identificador do Moodle,
e nenhuma tabela ou chave permite voltar à pessoa.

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
└── CodeStates/                  código enviado: 12 partes de até ~43 MB
    ├── 2020_01.tar.zst          2020_01, 2021_01, 2022_01, 2023_01 a 03,
    ├── …                        2024_01 a 02, 2025_01 a 03, 2026_01
    └── 2026_01.tar.zst          todas extraem para <ano>/<id_submissao>/<arquivos>

json/                            as mesmas submissões em JSON
└── <ano>/
    ├── jsonl/submissoes_<ano>.jsonl.gz          um envio por linha
    ├── achatados/turma_<ano>_<turma>.json.gz    lista dos envios da turma
    └── agregados/turma_<ano>_<turma>.json.gz    questão → estudante → tentativas
```

Tudo fica no GitHub, sem Git LFS: o GitHub recusa arquivos acima de 100 MB, então
os arquivos grandes estão compactados (`.gz`, `.zst`) e o código de cada ano está
dividido em partes. Tamanho total: cerca de 390 MB (tabelas 22 MB, JSON 65 MB,
código 305 MB); nenhum arquivo passa de 45 MB.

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
| `Score` | real 0–1 | Nota normalizada: `X-Grade` dividida pela maior nota registrada na questão. Vazio se a submissão não foi avaliada |
| `X-Grade` | real | Nota original, na escala da questão (0–1, 0–10 ou 0–100). Vazio se não avaliada |
| `X-ManualGrade` | booleano | `true` quando a nota foi dada por uma pessoa (docente ou monitor); `false` quando veio da correção automática ou não houve nota |

### `LinkTables/`

| Arquivo | Coluna | Descrição |
| --- | --- | --- |
| `Subject.csv` | `SubjectID` | Pessoa (mesmo número da `MainTable`) |
| | `X-IsGrader` | `true` para as 21 pessoas que corrigiram submissões à mão (docentes e monitores, que também enviam código); filtre por ela para estudar só estudantes |
| `Problem.csv` | `ProblemID` | Id da questão no VPL |
| | `X-Title` | Título da questão, sem dados pessoais |
| | `X-MaxGrade` | Maior nota registrada na questão (base do `Score`) |
| `CourseSection.csv` | `CourseSectionID` | Turma. `OUTRAS` agrega as 11 turmas com menos de 5 pessoas |
| | `X-CourseCode` | Código da disciplina (vazio em turmas antigas e espaços livres) |
| | `X-CourseName` | Nome da disciplina ou do espaço (ex.: monitoria) |
| | `X-Section` | Turma (01A, 02A…) |
| | `X-Term` | Semestre (2023.1 a 2026.2); vazio em espaços sem oferta formal |

### `CodeStates/`

Formato *Directory* do ProgSnap2: uma pasta por submissão, com os arquivos
enviados e o nome original. 1.387 submissões não têm arquivo (pasta vazia).
Linguagens, por número de arquivos: C (40%), Java (30%), C++ (14%), Python (6%),
SQL (4%) e outras.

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
   relê todas as tabelas e todos os arquivos de código procurando CPF, e-mail e
   nome de qualquer pessoa do cadastro, e confere que cada pasta de código
   corresponde a uma linha da `MainTable`.

## Anonimização

| Dado da exportação | No dataset |
| --- | --- |
| Nome, CPF, e-mail | removidos |
| Id de usuário e de submissão do Moodle | substituídos por inteiros sequenciais (`SubjectID`/`id_aluno`, `EventID`/`id_submissao`); a correspondência não é gravada |
| Quem corrigiu cada submissão | removido; resta só a indicação de nota manual e de quem também corrigiu |
| Turma com menos de 5 pessoas | agregada em `OUTRAS` |
| Nome de pessoa no título da questão ou no nome do curso | removido (`[NOME REMOVIDO]`) |
| Nome, matrícula, CPF e e-mail dentro do código-fonte | removidos (`[NOME REMOVIDO]`, `[MATRICULA REMOVIDA]`…) em 6.386 arquivos |
| Arquivos binários enviados (.zip, .pdf, executáveis) | não publicados (1.615 arquivos) |
| Disciplina, turma, semestre, questão, data, nota | mantidos |

No código-fonte, a remoção pega nomes do cadastro escritos no texto (inclusive
com "de", "da" e sufixos como Júnior), o conteúdo de linhas de autoria em
comentários (`@author …`, `// Aluno: …`), números de matrícula e CPF. Arquivos
sem dado pessoal estão exatamente como foram enviados.

## Exemplos de uso

```python
import pandas as pd

eventos = pd.read_csv("dataset/MainTable.csv.gz")
pessoas = pd.read_csv("dataset/LinkTables/Subject.csv")

estudantes = pessoas.loc[~pessoas["X-IsGrader"], "SubjectID"]
eventos = eventos[eventos["SubjectID"].isin(estudantes)]
```

```python
import gzip, json

with gzip.open("json/2024/agregados/turma_2024_QXD0010-01A-2024.1.json.gz", "rt", encoding="utf-8") as f:
    arvore = json.load(f)

envios = pd.read_json("json/2024/jsonl/submissoes_2024.jsonl.gz", lines=True)
```

- `Score`/`nota_normalizada` usam a maior nota **observada** na questão, não a
  nota máxima configurada no VPL; use `X-Grade`/`nota` quando precisar da escala
  original.
- Ferramentas que exigem `MainTable.csv` sem compactação: `gunzip -k MainTable.csv.gz`.

## Limitações

- As submissões de 2020 a 2022 perderam a turma: os cursos foram apagados do
  Moodle antes da exportação.
- O Moodle não exporta o papel de cada usuário (estudante, monitor, docente);
  `X-IsGrader` só marca quem corrigiu à mão.


## Licença e citação

- Dados (`dataset/` e `json/`): [CC BY 4.0](dataset/LICENSE). Ao usar, não tente
  identificar as pessoas.
- Código (`processamento/`): [MIT](LICENSE).
- Como citar: veja [`CITATION.cff`](CITATION.cff).
