"""Leitura da exportação bruta do Moodle e atribuição dos identificadores anônimos.

Identificadores
---------------
Nenhum identificador do Moodle (id de usuário, id de submissão, CPF) sai no
dataset, nem transformado. Eles são substituídos por inteiros sequenciais:

    EventID    posição da submissão na ordem cronológica global (1, 2, 3, ...)
    SubjectID  ordem em que a pessoa fez a primeira submissão
    Attempt    ordem da submissão da pessoa naquela questão (1 = primeira)

Empates de horário são desfeitos pelo id original da submissão, o que torna a
numeração determinística: rodar de novo sobre a mesma exportação gera os mesmos
números, e uma exportação futura mantém os números de quem já estava nela. A
correspondência número -> pessoa nunca é gravada; existe só em memória, durante
a execução.
"""

from __future__ import annotations

import calendar
import csv
import gzip
import io
import sys
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

csv.field_size_limit(10_000_000)


@contextmanager
def gz_texto(caminho: Path):
    """Abre um .gz de texto UTF-8 para escrita, sem data nem nome no cabeçalho.

    O gzip grava por padrão a hora da compressão: sem isso, gerar o dataset de
    novo mudaria todos os .gz no Git mesmo com o conteúdo idêntico.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "wb") as arquivo, \
            gzip.GzipFile(filename="", mode="wb", fileobj=arquivo, mtime=0) as gz, \
            io.TextIOWrapper(gz, encoding="utf-8", newline="") as texto:
        yield texto


def ler_tsv(caminho: Path, limite: int | None = None):
    """Lê um dump TSV do Moodle, uma linha física por registro.

    O dump segue a convenção do CSV para aspas (campo que contém `"` vem entre
    aspas, com as internas dobradas), mas não para quebra de linha: 149
    comentários de avaliador em `mdl_vpl_submissions.tsv` trazem `\\r` solto
    num campo sem aspas. Aberto direto com o módulo `csv`, esse `\\r` vira fim de
    registro e parte a linha ao meio. Aqui o registro é delimitado só por `\\n`
    e o `csv` entra apenas para desfazer as aspas da linha já isolada.
    """
    with open(caminho, "rb") as f:
        cabecalho = f.readline().rstrip(b"\r\n").decode("utf-8").split("\t")
        for i, bruto in enumerate(f):
            if limite and i >= limite:
                break
            if bruto.endswith(b"\n"):
                bruto = bruto[:-1]
            if bruto.endswith(b"\r"):
                bruto = bruto[:-1]
            texto = bruto.decode("utf-8")
            if '"' in texto:
                campos = next(csv.reader([texto.replace("\r", "\x00")], delimiter="\t"))
                campos = [c.replace("\x00", "\r") for c in campos]
            else:
                campos = texto.split("\t")
            if len(campos) != len(cabecalho):
                raise ValueError(
                    f"{caminho.name}, linha {i + 2}: {len(campos)} campos, "
                    f"esperado {len(cabecalho)}"
                )
            yield dict(zip(cabecalho, campos))


def epoch_local(data: str) -> int:
    """'2026-08-24 15:22:44' -> segundos, lendo a hora local como se fosse UTC.

    Serve para ordenar e para calcular intervalos. Para o instante real (UTC),
    subtraia `config.FUSO_SEGUNDOS`.
    """
    try:
        return calendar.timegm(
            (int(data[0:4]), int(data[5:7]), int(data[8:10]),
             int(data[11:13]), int(data[14:16]), int(data[17:19]), 0, 0, 0)
        )
    except (ValueError, IndexError):
        return 0


def nota(valor: str) -> float | None:
    if not valor or valor.strip().upper() == "NULL":
        return None
    try:
        return float(valor)
    except ValueError:
        return None


class Envio(NamedTuple):
    """Uma linha do relatório, já com os identificadores anônimos."""
    event_id: int
    subject_id: int
    attempt: int
    id_moodle: str        # id original da submissão (só em memória)
    usuario_moodle: str   # id original do usuário (só em memória)
    cpf: str              # só em memória
    nome: str             # só em memória, para a limpeza de texto
    data: str             # 'AAAA-MM-DD HH:MM:SS', horário local
    atividade: str        # id da questão no VPL (público)
    titulo: str
    curso: str
    nota: str


def carregar_relatorio(caminho: Path, limite: int | None = None) -> list[Envio]:
    """Lê `relatorio_com_notas.tsv` e devolve os envios em ordem cronológica."""
    # sys.intern: curso, questão e pessoa se repetem em milhares de linhas;
    # sem isso, 1,4 milhão de cópias dos mesmos textos ocupariam gigabytes.
    i_ = sys.intern
    linhas = []
    for l in ler_tsv(caminho, limite):
        sub = l["id_da_submissao"].strip()
        linhas.append((
            l["data_do_envio"].strip(), int(sub), sub,
            i_(l["id_do_usuario"].strip()), i_(l["matricula"].strip()),
            i_(l["nome_do_aluno"].strip()), i_(l["id_da_atividade_vpl"].strip()),
            i_(l["nome_da_atividade"].strip()), i_(l["nome_do_curso"].strip()),
            i_(l["nota"].strip()),
        ))
    linhas.sort(key=lambda x: (x[0], x[1]))

    subject: dict[str, int] = {}
    tentativas: dict[tuple[str, str], int] = defaultdict(int)
    envios: list[Envio] = []
    for i, (data, _, sub, usuario, cpf, nome, atv, titulo, curso, nt) in enumerate(linhas, 1):
        # A pessoa é o CPF: é o único identificador que não muda entre cursos.
        pessoa = cpf or f"usuario:{usuario}"
        if pessoa not in subject:
            subject[pessoa] = len(subject) + 1
        tentativas[(pessoa, atv)] += 1
        envios.append(Envio(i, subject[pessoa], tentativas[(pessoa, atv)], sub, usuario,
                            cpf, nome, data, atv, titulo, curso, nt))
    return envios


def carregar_avaliacoes(caminho: Path) -> tuple[set[str], set[str]]:
    """(ids de submissão corrigidas à mão, ids de usuário de quem corrigiu).

    O VPL grava em `grader` o id de quem deu a nota: 0 quando a nota veio da
    avaliação automática (`set_grade($info, $automatic = true)` no código do
    módulo) e o id do usuário quando alguém corrigiu pela interface.
    """
    manuais: set[str] = set()
    avaliadores: set[str] = set()
    if not caminho.exists():
        return manuais, avaliadores
    for l in ler_tsv(caminho):
        grader = (l.get("grader") or "").strip()
        if grader and grader not in {"0", "NULL"}:
            manuais.add(l["id"].strip())
            avaliadores.add(grader)
    return manuais, avaliadores
