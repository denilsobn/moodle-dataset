"""Política de anonimização e caminhos: fonte única de verdade.

Os identificadores diretos são removidos, sem publicar chave ou tabela de
correspondência. O alcance e as limitações estão em ANONIMIZACAO.md.
Os identificadores publicados são números sequenciais atribuídos na ordem
cronológica. As correspondências com CPF e id de usuário ou submissão do
Moodle existem apenas em memória durante a execução.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]          # raiz do repositório
DIR_PROCESSAMENTO = RAIZ / "processamento"

# Entradas (exportação bruta do Moodle; ficam fora do Git)
ARQ_RELATORIO = RAIZ / "relatorio_com_notas.tsv"     # submissões + curso + aluno + nota
DIR_TABELAS = RAIZ / 'tabelas'
ARQ_SUBMISSOES_MOODLE = DIR_TABELAS / 'mdl_vpl_submissions.tsv'
ARQ_ATIVIDADES_MOODLE = DIR_TABELAS / 'mdl_vpl.tsv'  # id e grade: máxima configurada
DIR_CODIGO_BRUTO = RAIZ / "submissoes"               # <ano>.tar.zst com o código enviado
DIR_ENTRADA = DIR_PROCESSAMENTO / "entrada"          # redacoes_manuais.txt (local)

# Relatórios de revisão do que foi removido do texto. Contêm os trechos
# originais (nomes, matrículas), por isso ficam fora do Git e nunca são publicados.
DIR_REVISAO = DIR_PROCESSAMENTO / "revisao_local"

# Saída: dataset no formato ProgSnap2 (https://cssplice.org/progsnap2/)
DIR_DATASET = RAIZ / "dataset"
DIR_CODESTATES = DIR_DATASET / "CodeStates"          # <ano>.tar.zst
VERSAO_PROGSNAP2 = 6
FERRAMENTA = "VPL"                                   # valor de ToolInstances
NIVEL_ZSTD = 10

# Mesmas submissões em JSON: por ano, um
# registro por linha (jsonl), a lista de envios de cada turma (achatados) e a
# árvore questão -> estudante -> tentativas de cada turma (agregados).
DIR_JSON = RAIZ / "json"

# As datas do relatório usam o horário local do servidor, em Fortaleza (UTC-3).
FUSO = "-0300"                                       # formato Timezone do ProgSnap2
FUSO_SEGUNDOS = -3 * 3600

# Anonimização
# Turmas com menos estudantes que isto são agregadas em CourseSectionID = OUTRAS:
# uma turma com 1 ou 2 pessoas identifica essas pessoas para quem conhece a turma.
K_MINIMO_TURMA = 5
TURMA_AGREGADA = "OUTRAS"

# Arquivos que não são texto não passam pela limpeza e por isso não são
# publicados: um .zip, .pdf ou .docx pode carregar nome e matrícula sem que
# nenhuma regra de texto consiga enxergar. Também vale para qualquer arquivo
# com byte nulo nos primeiros 8 KB.
EXTENSOES_BINARIAS = {
    ".zip", ".rar", ".7z", ".gz", ".tar", ".jar", ".class", ".exe", ".dll", ".so",
    ".o", ".obj", ".out", ".bin", ".pyc", ".pdf", ".doc", ".docx", ".odt", ".xls",
    ".xlsx", ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".mp3",
    ".mp4", ".wav",
}
