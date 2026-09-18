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
    CPFs e e-mails foram removidos do texto e do código-fonte.
  - EventID = Order = ordem cronológica global (EventOrderScope = Global).
  - ServerTimestamp está no horário local; ServerTimezone é sempre -0300.
  - Score é a nota dividida pela maior nota registrada na questão (0 a 1);
    submissões parcialmente corretas têm valores intermediários. Vazio quando
    a submissão não foi avaliada.
  - CourseSectionID vazio: o curso foi apagado do Moodle antes da exportação
    (todas as submissões de 2020 a 2022).

COLUNAS DEFINIDAS PELO USUÁRIO (prefixo X-)
  MainTable.X-Grade              nota original na escala da questão
  MainTable.X-ManualGrade        true se a nota foi dada por uma pessoa (campo
                                 grader do VPL diferente de 0)
  Subject.X-IsGrader             true para quem corrigiu submissões à mão
                                 (docentes/monitores, que também enviam código)
  Problem.X-Title                título da questão
  Problem.X-MaxGrade             maior nota registrada na questão
  CourseSection.X-CourseCode     código da disciplina
  CourseSection.X-CourseName     nome da disciplina
  CourseSection.X-Section        turma
  CourseSection.X-Term           semestre

CODESTATES
  Formato Directory. O código de cada ano está dividido em partes
  CodeStates/<ano>_01.tar.zst, <ano>_02.tar.zst, ..., até ~40 MB cada. Todas as partes extraem para
  CodeStates/<ano>/<EventID>/, que é o CodeStateID da MainTable. Arquivos
  binários enviados (.zip, .pdf, executáveis) não foram publicados.

JSON
  As mesmas submissões também estão em ../json/<ano>/ (jsonl, achatados e
  agregados por turma), com os mesmos identificadores (id_submissao = EventID,
  id_aluno = SubjectID).

Documentação completa: README.md na raiz do repositório.
Licença: CC BY 4.0 (arquivo LICENSE). Não tente identificar as pessoas.
