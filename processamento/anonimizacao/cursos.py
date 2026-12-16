"""Quebra o nome do curso do Moodle em campos estruturados e públicos.

O Moodle guarda o curso como uma única string livre. No dataset ela aparece
em três formatos:

    QXD0010 - ESTRUTURA DE DADOS - 04A - 2026.2   código + nome + turma + semestre
    ESTRUTURA DE DADOS - 01A - 2023.1             sem código (ofertas antigas)
    FUP is FUN                                    espaço livre, sem oferta formal

Separar isso importa para a anonimização: o campo bruto às vezes carrega o nome
de um docente ("Lógica-Fortaleza <nome do docente>"), e um campo livre publicado é uma
porta de vazamento. Depois de estruturado, o que sai é só código, nome da
disciplina, turma e semestre — tudo informação pública de oferta.
"""

from __future__ import annotations

import re
import unicodedata

# QXD0001, QPC0018, ... : código da disciplina na UFC
RE_CODIGO = re.compile(r"^([A-Z]{2,4}\d{3,5})\s*[-–]\s*(.*)$")
# 2024.1, 2023.2 no fim da string
RE_SEMESTRE = re.compile(r"^(.*?)\s*[-–]\s*(\d{4}\.\d)\s*$")
# 01A, 4A, 1, 10A (Python), 05A (CC) imediatamente antes do semestre
RE_TURMA = re.compile(r"^(.*?)\s*[-–]\s*(\d{1,2}\s*[A-Za-z]?(?:\s*\([^)]{1,20}\))?)\s*$")


def _sem_acento(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normalizado if not unicodedata.combining(c))


def slug(texto: str, limite: int = 48) -> str:
    """Identificador ASCII estável e legível, para usar como chave de turma."""
    base = _sem_acento(texto).upper()
    base = re.sub(r"[^A-Z0-9]+", "-", base).strip("-")
    return base[:limite].strip("-") or "SEM-NOME"


def analisar(curso_bruto: str) -> dict[str, str]:
    """Devolve os campos públicos de uma string de curso.

    Chaves: codigo_disciplina, nome_disciplina, turma, semestre, ano_letivo,
    tipo_curso ('oferta' | 'espaco_livre' | 'desconhecido').

    A chave da turma NÃO sai daqui: ela é montada por `montar_id`, depois que o
    nome passou pela higienização de texto. Derivar a chave do nome cru geraria
    identificadores como `LIVRE-LOGICA-FORTALEZA-<NOME>-<SOBRENOME>`, que republicariam
    no identificador exatamente o nome que a higienização tinha removido.
    """
    bruto = (curso_bruto or "").strip()
    if not bruto or bruto.upper() == "NULL":
        return {
            "codigo_disciplina": "",
            "nome_disciplina": "",
            "turma": "",
            "semestre": "",
            "ano_letivo": "",
            "tipo_curso": "desconhecido",
        }

    resto = bruto
    codigo = ""
    if (m := RE_CODIGO.match(resto)):
        codigo, resto = m.group(1), m.group(2).strip()

    semestre = ""
    if (m := RE_SEMESTRE.match(resto)):
        resto, semestre = m.group(1).strip(), m.group(2)

    turma = ""
    if semestre and (m := RE_TURMA.match(resto)):
        resto, turma = m.group(1).strip(), re.sub(r"\s+", "", m.group(2)).upper()

    nome = resto.strip(" -–")

    if semestre:
        tipo = "oferta"
        ano_letivo = semestre.split(".")[0]
    else:
        # Espaço sem oferta formal: monitoria, sandbox, repositório de questões.
        tipo = "espaco_livre"
        ano_letivo = ""
        turma = ""

    return {
        "codigo_disciplina": codigo,
        "nome_disciplina": nome,
        "turma": turma,
        "semestre": semestre,
        "ano_letivo": ano_letivo,
        "tipo_curso": tipo,
    }


def montar_id(info: dict[str, str], nome_higienizado: str) -> str:
    """Chave pública da turma, montada a partir do nome já higienizado.

    `nome_higienizado` é o `nome_disciplina` depois de passar pela remoção de
    nomes próprios — é ele, e não o texto original, que pode virar parte de um
    identificador publicado.
    """
    if info["tipo_curso"] == "desconhecido":
        return "SEM-CURSO"

    nome = re.sub(r"\[[A-Z ]+REMOVIDO\]", " ", nome_higienizado or "")

    if info["tipo_curso"] == "oferta":
        partes = [
            info["codigo_disciplina"] or slug(nome, 24),
            info["turma"] or "UNICA",
            info["semestre"],
        ]
        return "-".join(p for p in partes if p)

    return "LIVRE-" + slug(nome, 32)
