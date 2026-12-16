# Normalização das notas

## Cálculo

A nota de cada submissão é dividida pela máxima numérica positiva configurada
na atividade (`mdl_vpl.grade`), associada por `ProblemID = mdl_vpl.id`:

```text
Score = round(nota_original / maxima_configurada, 4)
```

O resultado é publicado em `Score` no ProgSnap2 e `nota_normalizada` no JSON.
Zero é uma nota válida. Sem nota, sem máxima positiva disponível ou com nota
fora de `[0, máxima]`, o campo fica vazio no CSV e nulo no JSON. A submissão e
a nota original são preservadas em `X-Grade`/`nota`.

No VPL, `grade > 0` indica a máxima numérica, `grade = 0` indica configuração
sem atribuição de nota e `grade < 0` referencia uma escala. A configuração da
atividade é distinta da nota registrada em cada submissão. Referências:
[configuração da avaliação](https://github.com/jcrodriguez-dis/moodle-mod_vpl/blob/master/vpl.class.php)
e [esquema das tabelas](https://github.com/jcrodriguez-dis/moodle-mod_vpl/blob/master/db/install.xml).

## Cobertura

| Configuração da atividade | Questões | Submissões |
| --- | ---: | ---: |
| Máxima numérica positiva disponível | 10.556 | 1.418.086 |
| Sem atribuição de nota (`grade=0`) | 43 | 690 |
| Ausente da exportação de atividades | 42 | 2.178 |
| Total | 10.641 | 1.420.954 |

Das 773.674 submissões com nota original, 772.552 têm Score calculado;
1.118 não têm máxima positiva disponível e quatro têm nota acima da máxima
configurada. As 647.280 submissões sem nota original têm Score vazio.

## Metadados

`dataset/LinkTables/Problem.csv` descreve a configuração de cada questão:

| Campo | Conteúdo |
| --- | --- |
| `X-MaxGrade` | Máxima numérica positiva; vazio quando indisponível |
| `X-ObservedMaxGrade` | Maior nota observada, como estatística descritiva |
| `X-ConfiguredGrade` | Configuração original; vazio se a atividade estiver ausente |
| `X-MaxGradeSource` | `configurada`, `sem-avaliacao`, `escala-nao-numerica` ou `atividade-ausente` |

`DatasetMetadata.X-ScoreNormalization` identifica o método como `configurada`.

## Limitações

- A exportação de atividades não cobre 42 questões. Outras 43 têm `grade=0`.
  Todas as submissões dessas questões permanecem disponíveis, com Score vazio.
  A configuração `grade=0` não permite concluir se houve execução de testes.
- Quatro submissões têm nota original acima da máxima configurada. As fontes
  disponíveis não esclarecem a causa dessa incompatibilidade.
- As máximas representam a configuração na data da exportação. Sem histórico
  de alterações, não é possível confirmar a configuração vigente em cada envio.
- A normalização da escala não garante equivalência de dificuldade ou de
  critérios de avaliação entre questões.

Para gerar e verificar os dados, consulte [Processamento](README.md).
