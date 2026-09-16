"""Camada de anonimização do dataset de submissões VPL/Moodle.

Separa o que é público (ano, disciplina, códigos, enunciado da questão) do que
identifica pessoas (CPF e nome de aluno, identidade de docente). O que
identifica vira uma chave estável e opaca, calculada com HMAC-SHA256 sob uma
chave secreta que nunca entra no repositório.

Uso:
    python -m anonimizacao anonimizar    # gera dados_publicos/ a partir do TSV bruto
    python -m anonimizacao verificar     # audita dados_publicos/ antes de publicar
    python -m anonimizacao reidentificar ALU-XXXXXXXXXXXX
"""

__version__ = "1.0.0"
