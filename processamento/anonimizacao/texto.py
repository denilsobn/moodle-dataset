"""Limpeza de identificadores e redações literais em títulos e nomes de curso.

Não compara palavras com nomes de pessoas. A revisão contextual desses campos
usa trechos literais definidos em arquivo local, que não é distribuído.
"""
from __future__ import annotations

import re
from pathlib import Path

MARCA = "[NOME REMOVIDO]"
RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
RE_CPF_FORMATADO = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
RE_ONZE_DIGITOS = re.compile(r"(?<![0-9A-Za-z])(\d{11})(?![0-9A-Za-z])")
RE_TELEFONE = re.compile(r"(?<!\d)(?:\(\d{2}\)\s?)?9?\d{4}[-\s]\d{4}(?!\d)")
PADROES = [(RE_EMAIL, "[EMAIL REMOVIDO]"),
           (RE_CPF_FORMATADO, "[CPF REMOVIDO]"),
           (RE_TELEFONE, "[TELEFONE REMOVIDO]"),
           (RE_ONZE_DIGITOS, "[ID REMOVIDO]")]


class Higienizador:
    def __init__(self) -> None:
        self._redacoes_manuais: list[str] = []
        self._cache: dict[str, str] = {}
        self.removidos: dict[str, int] = {}

    def carregar_redacoes_manuais(self, caminho: Path) -> int:
        if caminho.exists():
            self._redacoes_manuais = sorted(
                {l.strip() for l in caminho.read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.strip().startswith("#")}, key=len, reverse=True)
            self._cache.clear()
        return len(self._redacoes_manuais)

    def limpar(self, texto: str, origem: str = "") -> str:
        if texto in self._cache:
            return self._cache[texto]
        limpo = texto
        for trecho in self._redacoes_manuais:
            limpo, n = re.subn(re.escape(trecho), MARCA, limpo, flags=re.IGNORECASE)
            if n:
                self.removidos[trecho] = self.removidos.get(trecho, 0) + n
        for padrao, marca in PADROES:
            limpo, n = padrao.subn(marca, limpo)
            if n:
                self.removidos[marca] = self.removidos.get(marca, 0) + n
        limpo = re.sub(r"\s{2,}", " ", limpo).strip()
        self._cache[texto] = limpo
        return limpo

    def relatorio(self) -> str:
        linhas = ["# Redações de identificadores e trechos literais (revisão local)"]
        linhas.extend(f"{n}\t{trecho}" for trecho, n in sorted(self.removidos.items()))
        return "\n".join(linhas) + "\n"
