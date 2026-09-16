"""Interface de linha de comando da camada de anonimização."""

from __future__ import annotations

import argparse
import csv
import gzip
import sys
from pathlib import Path

from . import config


def _cmd_anonimizar(args) -> int:
    from .pipeline import anonimizar

    estatisticas = anonimizar(
        arquivo_bruto=Path(args.entrada),
        destino=Path(args.saida),
        arquivo_moodle=Path(args.submissoes_moodle),
        limite=args.limite,
    )
    print(
        f"\nPronto: {estatisticas['submissoes']:,} submissões, "
        f"{estatisticas['alunos']:,} alunos, {estatisticas['atividades']:,} questões."
    )
    print("Confira segredo/revisao_texto.txt e rode:")
    print("  python -m anonimizacao verificar")
    return 0


def _cmd_verificar(args) -> int:
    from .verificar import verificar

    return verificar(destino=Path(args.saida))


def _cmd_reidentificar(args) -> int:
    """Resolve pseudônimos usando as tabelas locais de `segredo/`."""
    procurados = {p.strip().upper() for p in args.pseudonimos}
    achados = 0
    for tabela in sorted(config.DIR_SEGREDO.glob("reidentificacao_*.csv*")):
        abrir = (
            (lambda p: gzip.open(p, "rt", encoding="utf-8", newline=""))
            if tabela.suffix == ".gz"
            else (lambda p: open(p, "r", encoding="utf-8", newline=""))
        )
        with abrir(tabela) as f:
            for linha in csv.DictReader(f):
                if linha["pseudonimo"].upper() in procurados:
                    achados += 1
                    detalhes = ", ".join(
                        f"{k}={v}" for k, v in linha.items() if k != "pseudonimo" and v
                    )
                    print(f"{linha['pseudonimo']}  {detalhes}")
    if not achados:
        print("Nenhum pseudônimo encontrado. As tabelas ficam em segredo/ e são")
        print("geradas junto com o dataset; confira se a anonimização já rodou.")
        return 1
    return 0


def _cmd_modelo_docentes(args) -> int:
    """Preenche entrada/docentes.csv com a lista de cursos, pronta para editar.

    Escreve direto no arquivo ignorado pelo Git, e não num `.exemplo` versionado:
    os nomes de curso da base já incluem nome de docente em alguns casos, e um
    modelo versionado publicaria exatamente o que a anonimização esconde.
    """
    entrada = Path(args.entrada)
    if not entrada.exists():
        print(f"Arquivo bruto não encontrado: {entrada}")
        return 1

    destino = config.ARQ_DOCENTES
    if destino.exists() and not args.forcar:
        print(f"{destino} já existe. Use --forcar para sobrescrever (apaga o que")
        print("você já preencheu).")
        return 1

    cursos_vistos: set[str] = set()
    with open(entrada, "r", encoding="utf-8", newline="") as f:
        for linha in csv.DictReader(f, delimiter="\t"):
            cursos_vistos.add((linha.get("nome_do_curso") or "").strip())

    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(["curso", "professor"])
        for curso in sorted(cursos_vistos):
            escritor.writerow([curso, ""])
    print(f"{len(cursos_vistos)} cursos escritos em {destino}")
    print("Preencha a coluna 'professor' e rode a anonimização de novo.")
    print("Esse arquivo fica fora do Git: ele contém nomes reais.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m anonimizacao",
        description="Camada de anonimização do dataset VPL/Moodle.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("anonimizar", help="gera dados_publicos/ a partir do TSV bruto")
    p.add_argument("--entrada", default=str(config.ARQ_BRUTO_PADRAO))
    p.add_argument("--saida", default=str(config.DIR_PUBLICO))
    p.add_argument("--submissoes-moodle", default=str(config.ARQ_SUBMISSOES_MOODLE))
    p.add_argument("--limite", type=int, default=None,
                   help="processa só as N primeiras linhas (teste rápido)")
    p.set_defaults(func=_cmd_anonimizar)

    p = sub.add_parser("verificar", help="audita dados_publicos/ antes de publicar")
    p.add_argument("--saida", default=str(config.DIR_PUBLICO))
    p.set_defaults(func=_cmd_verificar)

    p = sub.add_parser("reidentificar", help="resolve pseudônimos usando segredo/")
    p.add_argument("pseudonimos", nargs="+")
    p.set_defaults(func=_cmd_reidentificar)

    p = sub.add_parser("modelo-docentes", help="gera a planilha de cursos para preencher")
    p.add_argument("--entrada", default=str(config.ARQ_BRUTO_PADRAO))
    p.add_argument("--forcar", action="store_true",
                   help="sobrescreve entrada/docentes.csv se já existir")
    p.set_defaults(func=_cmd_modelo_docentes)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
