# Dataset de submissões VPL — Moodle

Histórico de submissões de exercícios de programação feitas no
[VPL](https://vpl.dis.ulpgc.es/) dentro do Moodle, de 2020 a 2026. Cada linha é
uma tentativa de um aluno em uma questão, com data e nota, o que permite
estudar **como um aluno evolui ao longo das tentativas** de um mesmo exercício e
ao longo das disciplinas.

O dataset publicado aqui é **pseudonimizado**: disciplina, turma, semestre,
código e enunciado das questões são públicos; aluno e docente aparecem apenas
como chaves opacas e estáveis.

---

## O que é público e o que não é

| Informação | No dataset público | Por quê |
| --- | --- | --- |
| Ano e semestre | valor real | Informação de oferta, pública |
| Código e nome da disciplina | valor real | Informação de oferta, pública |
| Turma (01A, 02A…) | valor real | Informação de oferta, pública |
| Código da questão no VPL | valor real | Permite rastrear a questão |
| Enunciado/título da questão | valor real, higienizado | Conteúdo didático |
| Data e hora do envio | valor real | Base da análise de evolução |
| Nota | valor real | Base da análise de evolução |
| **Aluno** | `ALU-…` | Chave estável; o nome e o CPF ficam fora do repositório |
| **Docente** | `PRF-…` | Chave estável; o nome fica fora do repositório |
| **Submissão** | `SUB-…` | Chave estável; o id original fica fora do repositório |
| Nome civil do aluno | **removido** | Não entra em nenhuma forma |
| CPF do aluno | **removido** | Não entra em nenhuma forma |

As chaves são **estáveis**: o mesmo aluno recebe o mesmo `ALU-…` em todas as
disciplinas e em todos os anos. É isso que permite responder "este aluno
melhorou entre Fundamentos e Estrutura de Dados?" sem que se saiba quem ele é.

> **Atenção a quem gerou os dados brutos:** a coluna `matricula` da exportação
> do Moodle não é a matrícula — é o **CPF** do aluno (confere nos dígitos
> verificadores em 100% das linhas). Os arquivos `.tsv` originais e a pasta
> `dados_vpl_estruturados/` contêm CPF e nome completo em texto puro e estão
> bloqueados pelo `.gitignore`. Não publique nenhum dos dois.

---

## Estrutura

```
dados_publicos/
├── submissoes/
│   └── submissoes_<ano>.csv.gz   uma linha por submissão, particionado por ano
├── dim_turma.csv                 uma linha por oferta (disciplina+turma+semestre)
├── dim_disciplina.csv            uma linha por disciplina
├── dim_atividade.csv             uma linha por questão do VPL
├── dim_aluno.csv                 uma linha por aluno pseudonimizado
├── dim_professor.csv             uma linha por docente pseudonimizado
├── esquema.json                  descrição legível por máquina das colunas
├── RESUMO.md                     estatísticas da geração
└── revisao_texto.txt             o que a higienização removeu e o que ficou para revisão
```

### `submissoes_<ano>.csv.gz`

| Coluna | Descrição |
| --- | --- |
| `id_submissao` | Pseudônimo da submissão (`SUB-…`) |
| `id_aluno` | Pseudônimo do aluno (`ALU-…`), estável entre disciplinas e anos |
| `id_atividade` | Id real da questão no VPL — junta com `dim_atividade` |
| `id_turma` | Chave da oferta — junta com `dim_turma` |
| `id_avaliador` | Pseudônimo de quem corrigiu à mão; vazio quando o VPL corrigiu sozinho |
| `data_envio` | ISO 8601 em UTC |
| `ano` | Ano do envio (igual ao da partição) |
| `nota` | Nota bruta do VPL; vazio = não avaliada |
| `nota_normalizada` | `nota` dividida pela maior nota vista naquela questão (0 a 1) — as questões usam escalas diferentes (0–1, 0–10, 0–100) |
| `tentativa` | Ordem cronológica da submissão do aluno naquela questão: 1 = primeira tentativa |

`tentativa` é o campo central para análise de evolução: comparar `nota` entre
`tentativa = 1` e a última tentativa mostra o quanto o aluno avançou sozinho.

---

## Como reproduzir

Só precisa de Python 3.10+. Nenhuma dependência externa.

```bash
python -m anonimizacao anonimizar
```

Isso lê `relatorio_com_notas.tsv` (que fica fora do Git) e escreve
`dados_publicos/`. Na primeira execução, uma chave secreta de 256 bits é criada
em `segredo/chave.key`.

Antes de publicar qualquer coisa:

```bash
python -m anonimizacao verificar
```

A auditoria abre todos os arquivos de `dados_publicos/` procurando CPF válido,
nome do cadastro, e-mail e telefone, confere que as colunas de identificador só
contêm pseudônimos, e pergunta ao Git se algum arquivo sensível foi rastreado
por engano. Sai com código 1 se achar qualquer coisa — dá para usar em CI ou
como hook de pre-commit (veja `scripts/pre-commit`).

### Comandos

| Comando | O que faz |
| --- | --- |
| `python -m anonimizacao anonimizar` | Gera `dados_publicos/` a partir do TSV bruto |
| `python -m anonimizacao verificar` | Audita `dados_publicos/` antes de publicar |
| `python -m anonimizacao reidentificar ALU-…` | Resolve um pseudônimo usando `segredo/` |
| `python -m anonimizacao modelo-docentes` | Gera a planilha de cursos para informar os docentes |

Use `--limite 50000` em `anonimizar` para um teste rápido.

### Informando os docentes

A exportação do Moodle não traz o professor responsável por cada turma. Para
que `dim_turma.id_professor` seja preenchido:

```bash
python -m anonimizacao modelo-docentes      # gera entrada/docentes.exemplo.csv
```

Preencha a coluna `professor`, salve como `entrada/docentes.csv` (esse arquivo
é ignorado pelo Git) e rode a anonimização de novo. Os nomes informados são
pseudonimizados em `PRF-…` e passam a alimentar também a higienização de texto.

Sem esse arquivo, `id_professor` fica vazio nas turmas, mas `id_avaliador`
continua sendo preenchido nas submissões corrigidas manualmente, a partir do
campo `grader` de `mdl_vpl_submissions.tsv`.

---

## Método de anonimização

Os identificadores são transformados com **HMAC-SHA256** sob uma chave secreta
de 256 bits, e o resultado é truncado (48 bits para pessoas, 64 bits para
submissões; colisões são detectadas e abortam a geração).

A chave importa. A `matricula` é um CPF, e o espaço de CPFs válidos tem cerca de
10¹⁰ elementos: um SHA-256 simples de CPF é quebrado por força bruta em minutos
numa GPU comum, bastando testar todos os candidatos e comparar os hashes. Um
"salt" publicado junto com os dados não resolveria nada. Com HMAC e uma chave
que nunca entra no repositório, não há como gerar os candidatos.

É o que a LGPD (art. 13) e as diretrizes da ENISA chamam de pseudonimização com
chave mantida separadamente. **Pseudonimizado não é o mesmo que anônimo:** com a
chave e as tabelas de `segredo/`, a reidentificação é possível — e é justamente
por isso que essa pasta fica fora do Git.

### Texto livre

Enunciado de questão e nome de curso são texto digitado à mão e já carregaram
nome de gente (havia um curso chamado `Lógica-Fortaleza <nome de docente>`).
Antes de publicar, esses campos passam por três camadas:

1. **Padrões**, sempre removidos: CPF, e-mail, telefone, sequências de 11 dígitos.
2. **Nomes do cadastro**: pares de palavras adjacentes que coincidem com o nome
   real de um aluno ou docente do próprio dataset. A comparação usa pares, e não
   palavras soltas, para não destruir um enunciado por causa de um "Ana" ou
   "Silva" isolado.
3. **Revisão humana**: o que parece nome próprio mas não está no cadastro é
   listado em `dados_publicos/revisao_texto.txt`. Para remover de vez, copie o
   trecho para `entrada/redacoes_manuais.txt` e rode a anonimização de novo.
   Esse arquivo **fica fora do Git** (o modelo versionado é
   `redacoes_manuais.exemplo.txt`): ele lista justamente os nomes que a limpeza
   precisa esconder, então publicá-lo anularia a limpeza.

As chaves de turma (`id_turma`) são montadas **depois** dessa limpeza. Isso não
é detalhe: como a chave de um curso sem oferta formal é um slug do próprio nome,
montá-la antes republicaria no identificador o nome que a limpeza tinha
removido do rótulo.

Nomes de autores e algoritmos que devem permanecer (Fibonacci, Hanói, "Ana
Fernanda Ascencio"…) estão em `PERMITIDOS_EM_TEXTO`, em
[`anonimizacao/config.py`](anonimizacao/config.py).

---

## Riscos residuais

Nenhuma pseudonimização é perfeita. O que continua valendo neste dataset:

- **Turmas pequenas.** Quem sabe que uma turma teve 3 alunos e conhece esses
  alunos pode adivinhar quem é quem. `RESUMO.md` lista as turmas com menos de 5
  alunos para você decidir se vale publicá-las.
- **Docente identificável pela oferta.** Disciplina, turma e semestre são
  públicos, e quem ministrou cada oferta costuma ser informação pública na
  universidade. Nesse caso, o `PRF-…` daquela turma é dedutível. Manter isso é
  uma escolha consciente: sem código, turma e semestre o dataset perde a
  utilidade. Se for um problema, publique `dim_turma` sem `turma`/`semestre`.
- **Horário de envio.** Timestamps completos permitem que alguém que saiba a
  hora exata de um envio localize a linha. Para reduzir, mude `PRECISAO_DATA`
  para `"hora"` ou `"dia"` em `anonimizacao/config.py` — ao custo da análise de
  ritmo de estudo.
- **Padrão de trajetória.** Um aluno com uma combinação rara de disciplinas e
  semestres pode ser único no dataset mesmo sem nome.

---

## A pasta `segredo/`

Contém a chave e as tabelas que ligam cada pseudônimo à pessoa real. É o que
permite responder internamente "quem é `ALU-8AC31FE4B380`?" quando há motivo
legítimo para isso.

Ela **não pode** ser publicada, enviada por e-mail, nem sincronizada em nuvem
compartilhada. Se `segredo/` vazar junto com `dados_publicos/`, a anonimização
deixa de existir.

> Este projeto está dentro de uma pasta do OneDrive. Se o OneDrive estiver
> sincronizando, `segredo/` e os `.tsv` brutos já estão na nuvem da Microsoft.
> Considere mover a pasta `segredo/` e os brutos para um diretório local fora
> da sincronização, ou excluí-los do OneDrive pelas configurações do cliente.

Guarde um backup da chave fora do repositório: sem ela, os dados publicados
continuam válidos, mas nenhuma reidentificação é mais possível e nenhuma
exportação futura será compatível com a atual.

---

## Histórico

`script.py`, na raiz, é o script original que estruturava a exportação por ano e
por curso. Ele continua no repositório como referência, mas **a saída dele
(`dados_vpl_estruturados/`) não pode ser publicada**: ela repete o CPF do aluno
em texto puro, tanto no campo `matricula` quanto dentro de `link_submissao`.
Quem quiser aquela organização em árvore deve gerá-la a partir de
`dados_publicos/`, não do TSV bruto.

---

## Licença

- Código (`anonimizacao/`, `scripts/`): [MIT](LICENSE).
- Dados (`dados_publicos/`): [CC BY 4.0](dados_publicos/LICENSE), citando a
  fonte.

Ao usar este dataset, você se compromete a **não tentar reidentificar** os
alunos e docentes, nem a combinar estes dados com outras bases com esse fim.
