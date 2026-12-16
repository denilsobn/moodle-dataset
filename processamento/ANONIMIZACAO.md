# Método de anonimização

O tratamento reduz a exposição de identificadores e preserva submissões,
notas, tentativas e código para pesquisa. Fontes brutas e relatórios locais
de revisão não são distribuídos.

## Identificadores e contexto

Os identificadores de pessoa e submissão do Moodle são substituídos por
inteiros sequenciais. A correspondência é calculada em memória e não é
publicada. Nomes, CPFs, e-mails e identificação do avaliador não são incluídos
como atributos dos participantes. Datas, questões e notas são preservadas
para permitir análises de trajetória e desempenho.

Turmas com menos de cinco participantes são reunidas em `OUTRAS` para reduzir
a exposição de grupos pequenos. Esse limiar é uma escolha prática do projeto;
não representa uma demonstração de k-anonimato do conjunto inteiro.

## Texto e código-fonte

No código-fonte, o conteúdo de linhas de autoria em comentários, como
`@author` e `Aluno:`, matrículas, CPFs e e-mails é substituído por marcadores.
As regras usam rótulos de autoria e matrícula, CPFs formatados ou do cadastro
e padrões de e-mail.

Binários, identificados pela extensão ou por bytes nulos nos primeiros 8 KiB,
não são publicados, pois as regras de texto não examinam seu conteúdo.
Arquivos textuais sem alteração são preservados byte a byte. Os pacotes
não incluem nomes de usuários ou grupos do sistema nos cabeçalhos.

Títulos de questões e nomes de cursos passam por limpeza de identificadores
e revisão contextual, com redações literais em configuração local.

## Validação e limites

Testes e auditorias conferem os padrões tratados, os Scores, a coerência entre
CSV e JSON e a correspondência entre código e submissões. Sua aprovação não
comprova ausência de toda informação identificadora.

Nomes fora dos formatos de autoria e grafias imprevistas podem escapar às
regras. Datas, contexto acadêmico e programas mantêm risco residual de
associação com informações externas.

A função de cada participante não pode ser determinada em todo o período,
pois os papéis registrados no Moodle variam conforme o contexto e não possuem
histórico completo nas fontes disponíveis. `X-IsGrader` indica correção manual,
não uma classificação definitiva como estudante, docente ou monitor.

A discussão do risco residual segue os conceitos do
[NIST IR 8053](https://doi.org/10.6028/NIST.IR.8053); as regras e os limiares
operacionais são decisões deste projeto.
