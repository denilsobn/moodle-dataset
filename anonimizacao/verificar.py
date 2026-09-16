"""Auditoria do que está prestes a ser publicado.

Roda SEMPRE antes de um `git push`. Abre todos os arquivos de `dados_publicos/`
e procura por aquilo que não pode estar lá: CPF válido, nome de aluno do
cadastro, e-mail, telefone, além de conferir com o próprio Git se algum arquivo
sensível entrou no controle de versão.

Sai com código 1 se encontrar qualquer problema, o que permite usar como hook
de pre-commit ou passo de CI.
"""

from __future__ import annotations

import csv
import gzip
import re
import subprocess
import sys
from pathlib import Path

from . import config
from .texto import (
    PALAVRAS_LIGACAO,
    RE_EMAIL,
    RE_ONZE_DIGITOS,
    RE_PALAVRA,
    RE_TELEFONE,
    permitido_em_texto,
    sem_acento_minusculo,
)

RE_PSEUDONIMO = re.compile(r"^(ALU|PRF|SUB)-[0-9A-F]{12,16}$")

# Caminhos que nunca podem estar rastreados pelo Git.
PADROES_PROIBIDOS_NO_GIT = [
    "segredo/",
    "relatorio_com_notas.tsv",
    "relatorio_vpl_completo.tsv",
    "mdl_vpl_submissions.tsv",
    "dados_vpl_estruturados/",
    "dados_vpl_estruturados.zip",
    "entrada/docentes.csv",
    "entrada/redacoes_manuais.txt",
]


def cpf_valido(digitos: str) -> bool:
    """Confere os dois dígitos verificadores do CPF."""
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(digitos[i]) * ((n + 1) - i) for i in range(n))
        if soma * 10 % 11 % 10 != int(digitos[n]):
            return False
    return True


# --------------------------------------------------------------------------
class Auditoria:
    def __init__(self) -> None:
        self.erros: list[str] = []
        self.avisos: list[str] = []
        # Pares de palavras adjacentes dos nomes reais. Guardar pares, e não os
        # nomes inteiros, é o que torna a auditoria viável: comparar 1.861 nomes
        # contra 1,4 milhão de linhas seriam bilhões de buscas de substring;
        # extrair os pares de cada linha e consultar o conjunto é linear no
        # tamanho da linha.
        self.bigramas: set[tuple[str, str]] = set()
        self.nomes_conhecidos = 0

    def erro(self, msg: str) -> None:
        self.erros.append(msg)

    def aviso(self, msg: str) -> None:
        self.avisos.append(msg)

    # ----------------------------------------------------------------------
    def carregar_nomes_do_cadastro(self) -> None:
        """Nomes reais conhecidos, para procurar literalmente na saída pública."""
        tabela = config.DIR_SEGREDO / "reidentificacao_aluno.csv"
        if not tabela.exists():
            self.aviso(
                "segredo/reidentificacao_aluno.csv não encontrado: a busca por nomes "
                "de aluno no texto público foi pulada. Rode a anonimização antes."
            )
            return
        with open(tabela, "r", encoding="utf-8", newline="") as f:
            for linha in csv.DictReader(f):
                nome = (linha.get("nome") or "").strip()
                if not nome:
                    continue
                self.nomes_conhecidos += 1
                tokens = [
                    t for t in RE_PALAVRA.findall(sem_acento_minusculo(nome))
                    if t not in PALAVRAS_LIGACAO and len(t) >= 3
                ]
                self.bigramas.update(zip(tokens, tokens[1:]))

    # ----------------------------------------------------------------------
    def verificar_arquivo(self, caminho: Path) -> None:
        abrir = (
            (lambda p: gzip.open(p, "rt", encoding="utf-8", errors="replace"))
            if caminho.suffix == ".gz"
            else (lambda p: open(p, "r", encoding="utf-8", errors="replace"))
        )
        with abrir(caminho) as f:
            for n, linha in enumerate(f, start=1):
                self._verificar_linha(caminho, n, linha)

    def _verificar_linha(self, caminho: Path, n: int, linha: str) -> None:
        local = f"{caminho.name}:{n}"

        for digitos in RE_ONZE_DIGITOS.findall(linha):
            if cpf_valido(digitos):
                self.erro(f"{local}: CPF válido no texto ({digitos[:3]}…{digitos[-2:]})")

        if RE_EMAIL.search(linha):
            self.erro(f"{local}: endereço de e-mail no texto")

        if RE_TELEFONE.search(linha):
            self.aviso(f"{local}: sequência parecida com telefone")

        if self.bigramas:
            tokens = [
                t for t in RE_PALAVRA.findall(sem_acento_minusculo(linha))
                if t not in PALAVRAS_LIGACAO and len(t) >= 3
            ]
            for par in zip(tokens, tokens[1:]):
                if par in self.bigramas and not permitido_em_texto(" ".join(par)):
                    self.erro(
                        f"{local}: nome do cadastro no texto público "
                        f"({par[0]} {par[1]})"
                    )
                    break

    # ----------------------------------------------------------------------
    def verificar_pseudonimos(self, destino: Path) -> None:
        """Confere que as colunas de identificador só contêm pseudônimos."""
        colunas_pessoa = {"id_aluno", "id_avaliador", "id_professor", "id_submissao"}
        for caminho in sorted(destino.rglob("*.csv*")):
            if caminho.suffix == ".gz":
                abrir = lambda p: gzip.open(p, "rt", encoding="utf-8", newline="")
            elif caminho.suffix == ".csv":
                abrir = lambda p: open(p, "r", encoding="utf-8", newline="")
            else:
                continue
            with abrir(caminho) as f:
                leitor = csv.DictReader(f)
                alvos = colunas_pessoa & set(leitor.fieldnames or [])
                if not alvos:
                    continue
                for n, linha in enumerate(leitor, start=2):
                    for coluna in alvos:
                        valor = (linha.get(coluna) or "").strip()
                        if valor and not RE_PSEUDONIMO.match(valor):
                            self.erro(
                                f"{caminho.name}:{n}: coluna {coluna} com valor não "
                                f"pseudonimizado ({valor!r})"
                            )
                            return

    # ----------------------------------------------------------------------
    def verificar_git(self, raiz: Path) -> None:
        """Pergunta ao próprio Git se algum arquivo sensível está rastreado."""
        try:
            saida = subprocess.run(
                ["git", "ls-files"], cwd=raiz, capture_output=True, text=True, timeout=60
            )
        except (OSError, subprocess.SubprocessError):
            self.aviso("Git não disponível: pulei a checagem de arquivos rastreados.")
            return
        if saida.returncode != 0:
            self.aviso("Ainda não é um repositório Git: rode `git init` antes de publicar.")
            return

        rastreados = [l.strip() for l in saida.stdout.splitlines() if l.strip()]
        for caminho in rastreados:
            for proibido in PADROES_PROIBIDOS_NO_GIT:
                if caminho.startswith(proibido.rstrip("/")):
                    self.erro(f"ARQUIVO SENSÍVEL RASTREADO PELO GIT: {caminho}")
        if not rastreados:
            self.aviso("Nenhum arquivo commitado ainda.")


# --------------------------------------------------------------------------
def verificar(destino: Path = config.DIR_PUBLICO, raiz: Path = config.RAIZ) -> int:
    print(f"Auditando {destino}")
    if not destino.exists():
        print(f"  {destino} não existe. Rode `python -m anonimizacao anonimizar` antes.")
        return 1

    auditoria = Auditoria()
    auditoria.carregar_nomes_do_cadastro()
    print(f"  nomes do cadastro carregados: {auditoria.nomes_conhecidos} "
          f"({len(auditoria.bigramas)} pares de palavras)")

    arquivos = [
        p for p in sorted(destino.rglob("*"))
        if p.is_file() and p.suffix in {".csv", ".gz", ".json", ".md", ".txt", ".jsonl"}
    ]
    for caminho in arquivos:
        auditoria.verificar_arquivo(caminho)
    print(f"  arquivos inspecionados: {len(arquivos)}")

    auditoria.verificar_pseudonimos(destino)
    auditoria.verificar_git(raiz)

    print()
    for aviso in auditoria.avisos[:40]:
        print(f"  AVISO  {aviso}")
    if len(auditoria.avisos) > 40:
        print(f"  AVISO  … e mais {len(auditoria.avisos) - 40}")

    if auditoria.erros:
        print()
        for erro in auditoria.erros[:40]:
            print(f"  ERRO   {erro}")
        if len(auditoria.erros) > 40:
            print(f"  ERRO   … e mais {len(auditoria.erros) - 40}")
        print(f"\nREPROVADO: {len(auditoria.erros)} problema(s). NÃO publique ainda.")
        return 1

    print("\nAPROVADO: nenhum dado pessoal encontrado em dados_publicos/.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(verificar())
