Submissões de programação no VPL/Moodle (2020-2026) - dataset anônimo, formato ProgSnap2
=========================================================================================

CONTATO
  Nome:   Denilso Bernardo Nunes da Silva
  E-mail: denilsobn@alu.ufc.br

VISÃO GERAL
  1.420.954 submissões feitas por 1.861 pessoas a 10.641 questões do Virtual
  Programming Lab (VPL), módulo de correção automática de programas do Moodle,
  em disciplinas de programação de uma universidade pública brasileira, de
  junho de 2020 a agosto de 2026. Cada linha da MainTable é um envio (evento
  Submit) com data, nota, número da tentativa, turma, questão e ponteiro para o
  código enviado.

CONTEXTO
  Disciplinas de Fundamentos de Programação, Programação Orientada a Objetos,
  Estrutura de Dados, Banco de Dados, Lógica, Sistemas Embarcados e outras,
  além de espaços de monitoria e prática. Linguagens mais frequentes: C, Java,
  C++, Python e SQL.

FERRAMENTAS (coluna ToolInstances)
  VPL: executa o código do estudante contra casos de teste definidos pelo
  docente e grava uma nota a cada avaliação. Versões não registradas.

PROPRIEDADES DO DATASET
  - Anônimo: SubjectID e EventID são inteiros sequenciais sem correspondência
    gravada; nome, CPF, e-mail e ids do Moodle foram removidos; turmas com menos
    de 5 pessoas foram agregadas em CourseSectionID = OUTRAS; nomes, matrículas,
    CPFs e e-mails são tratados por padrões. No código, o conteúdo das linhas
    de autoria em comentários é substituído por marcadores.
  - EventID = Order = ordem cronológica global (EventOrderScope = Global).
  - ServerTimestamp está no horário local; ServerTimezone é sempre -0300.
  - Score = nota / máxima numérica positiva configurada em mdl_vpl.grade,
    ligada por ProblemID = mdl_vpl.id, com quatro casas decimais. Zero é válido.
    Sem nota, sem atividade correspondente, com configuração zero/não numérica
    ou com nota fora de [0, máxima], Score fica vazio; X-Grade é preservada.
    X-ScoreNormalization em DatasetMetadata.csv identifica o método como configurada.
  - CourseSectionID vazio: o curso foi apagado do Moodle antes da exportação
    (todas as submissões de 2020 a 2022).

COLUNAS DEFINIDAS PELO USUÁRIO (prefixo X-)
  MainTable.X-Grade              nota original na escala da questão
  MainTable.X-ManualGrade        true se a nota foi dada por uma pessoa (campo
                                 grader do VPL diferente de 0)
  Subject.X-IsGrader             true para quem corrigiu submissões à mão
                                 (participantes que também enviam código)
  Problem.X-Title                título da questão
  Problem.X-MaxGrade             máxima numérica positiva configurada na atividade
  Problem.X-ObservedMaxGrade     maior nota efetivamente registrada na questão
  Problem.X-MaxGradeSource       configurada, atividade-ausente, sem-avaliacao
                                 ou escala-nao-numerica
  Problem.X-ConfiguredGrade      configuração bruta: >0 máxima, 0 sem avaliação,
                                 <0 referência de escala; vazio se ausente
  CourseSection.X-CourseCode     código da disciplina
  CourseSection.X-CourseName     nome da disciplina
  CourseSection.X-Section        turma
  CourseSection.X-Term           semestre

CODESTATES
  Formato Directory. Pacotes independentes de até 45 MB, de 2020 a 2026:
  CodeStates/<ano>_01.tar.zst, <ano>_02.tar.zst, etc. Cada pacote extrai para
  CodeStates/<ano>/<EventID>/, que é o CodeStateID da MainTable. Arquivos
    binários enviados (.zip, .pdf, executáveis) não foram publicados.
    As 1.420.954 pastas foram preservadas. Há 1.711 pastas sem arquivo
    publicado: 1.387 já vazias na origem e 324 esvaziadas pela remoção de binários.

JSON
  As mesmas submissões também estão em ../json/<ano>/ (jsonl, achatados e
  agregados por turma), com os mesmos identificadores (id_submissao = EventID,
  id_aluno = SubjectID).

LIMITAÇÕES
  - Nomes fora dos formatos de autoria e grafias imprevistas podem escapar às
    regras. A descrição do método e das verificações está em
    ../processamento/ANONIMIZACAO.md.
  - A exportação de atividades não contém 42 das 10.641 questões, associadas a
    2.178 submissões. Outras 43 questões (690 submissões) têm grade=0, indicando
    configuração sem atribuição de nota. Todas as submissões foram mantidas;
    nessas questões, Score fica vazio e a nota original é preservada.
  - Quatro submissões têm nota acima da máxima configurada; mantêm X-Grade e
    Score vazio. A causa não pôde ser determinada pelas fontes disponíveis.
  - As máximas correspondem à data da exportação; não há histórico completo
    das configurações. A normalização não garante equivalência pedagógica
    entre questões.
  - As submissões de 2020 a 2022 não têm turma identificada. Os papéis do Moodle
    variam conforme o contexto e não têm histórico completo nas fontes disponíveis.
    X-IsGrader indica quem corrigiu à mão, sem classificar a função acadêmica.

Documentação completa: README.md na raiz do repositório.
Licença: CC BY 4.0 (arquivo LICENSE). Não tente identificar as pessoas.
