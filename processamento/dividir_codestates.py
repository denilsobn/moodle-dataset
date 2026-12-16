"""Divide os pacotes anuais publicados em tar.zst independentes para o GitHub."""
from __future__ import annotations

import argparse
import shutil
import tarfile
import tempfile
from pathlib import Path

from anonimizacao.arquivos import abrir_zstd_escrita, abrir_zstd_leitura


def dividir(origem: Path, destino: Path, max_bytes: int = 45_000_000,
            nivel: int = 6) -> list[Path]:
    ano = origem.name.split(".")[0]
    if len(ano) != 4 or not ano.isdigit():
        raise ValueError("A origem deve se chamar <ano>.tar.zst")
    destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino) as temp:
        pasta = Path(temp)
        if origem.stat().st_size <= max_bytes:
            shutil.copyfile(origem, pasta / f"{ano}_01.tar.zst")
        else:
            # Reserva espaço para buffers do compressor e para a última submissão.
            limite = int(max_bytes * 0.88)
            with abrir_zstd_leitura(origem) as entrada, tarfile.open(fileobj=entrada, mode="r|") as tar:
                raiz = tar.next()
                if raiz is None or not raiz.isdir() or raiz.name.rstrip("/") != ano:
                    raise ValueError("Pacote sem diretório raiz anual")
                numero = 0
                grupo = None
                vistos = set()
                contexto = saida = None
                try:
                    for membro in tar:
                        tar.members.clear()
                        if membro.name.rstrip("/") == ano:
                            continue
                        partes = membro.name.strip("/").split("/")
                        if len(partes) < 2 or partes[0] != ano or not partes[1].isdigit():
                            raise ValueError("Caminho inesperado no pacote anual")
                        novo = partes[1]
                        if novo != grupo:
                            if novo in vistos:
                                raise ValueError("Submissões não contíguas no pacote anual")
                            vistos.add(novo)
                            grupo = novo
                            if saida is None or (caminho.exists() and caminho.stat().st_size >= limite):
                                if saida is not None:
                                    saida.close()
                                    contexto.__exit__(None, None, None)
                                    saida = contexto = None
                                numero += 1
                                caminho = pasta / f"{ano}_{numero:02d}.tar.zst"
                                contexto = abrir_zstd_escrita(caminho, nivel)
                                fluxo = contexto.__enter__()
                                saida = tarfile.open(fileobj=fluxo, mode="w|", format=tarfile.PAX_FORMAT)
                                saida.addfile(raiz)
                        saida.addfile(membro, tar.extractfile(membro) if membro.isfile() else None)
                        saida.members.clear()
                    if saida is not None:
                        saida.close()
                        contexto.__exit__(None, None, None)
                        saida = contexto = None
                except BaseException as exc:
                    if contexto is not None:
                        contexto.__exit__(type(exc), exc, exc.__traceback__)
                    raise
        partes = sorted(pasta.glob("*.tar.zst"))
        if not partes or any(p.stat().st_size > max_bytes for p in partes):
            raise ValueError("Divisão excedeu o tamanho máximo; nenhuma parte instalada")
        novos = {p.name for p in partes}
        for p in partes:
            p.replace(destino / p.name)
        for p in destino.glob(f"{ano}_*.tar.zst"):
            if p.name not in novos:
                p.unlink()
        return [destino / nome for nome in sorted(novos)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origem", type=Path, help="Diretório dos pacotes anuais originais")
    parser.add_argument("destino", type=Path, help="Diretório das partes para GitHub")
    parser.add_argument("--max-size-mb", type=int, default=45)
    parser.add_argument("--nivel", type=int, default=6)
    parser.add_argument("--anos", nargs="+")
    args = parser.parse_args()
    if args.origem.resolve() == args.destino.resolve():
        parser.error("Use diretórios de origem e destino diferentes")
    if args.max_size_mb <= 0:
        parser.error("O tamanho deve ser positivo")
    for origem in sorted(args.origem.glob("????.tar.zst")):
        if args.anos and origem.name[:4] not in args.anos:
            continue
        for parte in dividir(origem, args.destino, args.max_size_mb * 1_000_000, args.nivel):
            print(f"{parte.name}: {parte.stat().st_size / 1e6:.2f} MB", flush=True)


if __name__ == "__main__":
    main()
