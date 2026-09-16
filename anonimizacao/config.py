"""Política de anonimização: o que é público, o que vira pseudônimo, o que some.

Este módulo é a fonte única de verdade da política. Qualquer mudança sobre o que
pode ou não ser publicado deve ser feita aqui, e não espalhada pelo pipeline.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------
# Caminhos
# --------------------------------------------------------------------------
DIR_SEGREDO = RAIZ / "segredo"            # chave + tabelas de reidentificação (git-ignored)
DIR_ENTRADA = RAIZ / "entrada"            # insumos locais opcionais (docentes.csv)
DIR_PUBLICO = RAIZ / "dados_publicos"     # saída publicável (versionada)

ARQ_CHAVE = DIR_SEGREDO / "chave.key"
ARQ_DOCENTES = DIR_ENTRADA / "docentes.csv"

# Arquivo bruto padrão exportado do Moodle (fica fora do Git)
ARQ_BRUTO_PADRAO = RAIZ / "relatorio_com_notas.tsv"
ARQ_SUBMISSOES_MOODLE = RAIZ / "mdl_vpl_submissions.tsv"

# --------------------------------------------------------------------------
# Classificação dos campos de entrada
# --------------------------------------------------------------------------
# PÚBLICO: sai no dataset como está.
CAMPOS_PUBLICOS = {
    "id_da_atividade_vpl",   # código da questão no VPL
    "nome_da_atividade",     # enunciado/descrição da questão
    "nome_do_curso",         # disciplina + turma + semestre (passa por limpeza de nomes)
    "data_do_envio",
    "nota",
}

# PSEUDONIMIZADO: vira uma chave estável (HMAC), reversível só com o segredo.
CAMPOS_PSEUDONIMIZADOS = {
    "matricula": "aluno",         # na prática é o CPF do aluno
    "id_do_usuario": "aluno",     # id Moodle do aluno (mesma pessoa, outro identificador)
    "id_da_submissao": "submissao",
    "grader": "professor",        # id Moodle de quem avaliou manualmente
}

# DESCARTADO: não entra no dataset público em nenhuma forma, nem pseudonimizado.
CAMPOS_DESCARTADOS = {
    "nome_do_aluno",   # nome civil: só serve para reidentificar
}

# --------------------------------------------------------------------------
# Prefixos e tamanhos dos pseudônimos
# --------------------------------------------------------------------------
# Tamanho em caracteres hexadecimais. 12 hex = 48 bits; 16 hex = 64 bits.
# Para ~1,4 milhão de submissões, 48 bits daria ~0,4% de chance de colisão,
# então submissões usam 64 bits. Colisões ainda são checadas em tempo de build.
PSEUDONIMOS = {
    "aluno":     {"prefixo": "ALU", "tamanho": 12},
    "professor": {"prefixo": "PRF", "tamanho": 12},
    "submissao": {"prefixo": "SUB", "tamanho": 16},
}

# --------------------------------------------------------------------------
# Precisão temporal
# --------------------------------------------------------------------------
# "segundo"  -> 2024-03-12T14:03:27Z  (padrão: necessário para analisar evolução)
# "hora"     -> 2024-03-12T14:00:00Z
# "dia"      -> 2024-03-12
# Reduzir a precisão diminui o risco de reidentificação por quem sabe a hora em
# que um aluno específico enviou algo, mas destrói a análise de ritmo de estudo.
PRECISAO_DATA = "segundo"

# --------------------------------------------------------------------------
# Limpeza de texto livre (títulos de questão, nomes de curso)
# --------------------------------------------------------------------------
# Nomes próprios que PODEM permanecer no texto público: autores de livro,
# personagens, nomes de ferramentas. Comparação sem acento e sem caixa.
PERMITIDOS_EM_TEXTO = {
    "ana fernanda ascencio",
    "fibonacci",
    "hanoi",
    "pascal",
    "fermat",
    "euclides",
    "collatz",
    "huffman",
    "dijkstra",
    "kruskal",
    "prim",
    "knuth",
    "turing",
    "boole",
    "morgan",
    "newton",
    "gauss",
    "nadia",
    "anita",
}

# Sobrenomes/nomes curtos demais para serem redigidos isoladamente sem
# destruir o enunciado (ex.: "Lima" em "Lima Barreto", "Luz" etc.).
# Só são redigidos quando aparecem colados a outro nome do cadastro.
TAMANHO_MINIMO_NOME_ISOLADO = 5

# Nível mínimo de agrupamento: turmas com menos alunos que isto ganham um aviso
# no relatório (um aluno único numa turma é trivialmente reidentificável por
# quem conhece a turma).
K_ANONIMATO_MINIMO = 5
