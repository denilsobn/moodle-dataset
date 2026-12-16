"""Linha de comando: gera e audita o dataset a partir da exportação do Moodle.

Rode da pasta `processamento/`:

    python -m anonimizacao tabelas            # dataset/MainTable.csv.gz, LinkTables/, metadados
    python -m anonimizacao codigo             # dataset/CodeStates/<ano>.tar.zst
    python -m anonimizacao verificar          # audita as tabelas
    python -m anonimizacao verificar-codigo   # audita os pacotes de código
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config


def _cmd_tabelas(args) -> int:
    from .pipeline import gerar_tabelas

    e = gerar_tabelas(destino=Path(args.saida), relatorio=Path(args.entrada), limite=args.limite,
                     atividades=Path(args.atividades))
    print(f"\nPronto: {e['submissoes']:,} submissões, {e['pessoas']:,} pessoas, "
          f"{e['questoes']:,} questões. Rode: python -m anonimizacao verificar")
    return 0


def _cmd_codigo(args) -> int:
    from .arquivos import gerar_codigo

    gerar_codigo(anos=args.anos, relatorio=Path(args.entrada), nivel=args.nivel, destino=Path(args.saida))
    print("\nConfira revisao_local/revisao_codigo_<ano>.txt e rode:")
    print("  python -m anonimizacao verificar-codigo")
    return 0


def _cmd_verificar(args) -> int:
    from .verificar import verificar

    return verificar(destino=Path(args.saida))


def _cmd_verificar_codigo(args) -> int:
    from .arquivos import verificar_codigo

    return verificar_codigo(anos=args.anos)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m anonimizacao",
        description="Gera o dataset anônimo (ProgSnap2) a partir da exportação do VPL/Moodle.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("tabelas", help="gera MainTable, LinkTables e DatasetMetadata")
    p.add_argument("--entrada", default=str(config.ARQ_RELATORIO))
    p.add_argument("--saida", default=str(config.DIR_DATASET))
    p.add_argument("--atividades", default=str(config.ARQ_ATIVIDADES_MOODLE),
                   help="TSV com id e grade de mdl_vpl (máxima configurada)")
    p.add_argument("--limite", type=int, default=None,
                   help="lê só as N primeiras linhas (teste rápido)")
    p.set_defaults(func=_cmd_tabelas)

    p = sub.add_parser("codigo", help="gera pacotes anuais <ano>.tar.zst")
    p.add_argument("--saida", default=str(config.DIR_CODESTATES),
                   help="diretório de saída anual; para GitHub use pasta separada")
    p.add_argument("--anos", nargs="+", default=None,
                   help="anos a processar (padrão: todos os .tar.zst de submissoes/)")
    p.add_argument("--entrada", default=str(config.ARQ_RELATORIO))
    p.add_argument("--nivel", type=int, default=config.NIVEL_ZSTD,
                   help="nível de compressão zstd (1-22)")
    p.set_defaults(func=_cmd_codigo)

    p = sub.add_parser("verificar", help="audita as tabelas de dataset/")
    p.add_argument("--saida", default=str(config.DIR_DATASET))
    p.set_defaults(func=_cmd_verificar)

    p = sub.add_parser("verificar-codigo", help="audita dataset/CodeStates/")
    p.add_argument("--anos", nargs="+", default=None)
    p.set_defaults(func=_cmd_verificar_codigo)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
