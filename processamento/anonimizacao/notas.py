"""Testes da normalização das notas pela máxima configurada no VPL."""
from __future__ import annotations

import math
from pathlib import Path

from .bruto import ler_tsv


def carregar_configuracoes(caminho: Path) -> dict[str, float]:
    """Lê id/grade de mdl_vpl: positivo=máximo; zero/negativo não é máximo numérico.

    Configurações ausentes e escalas não são inferidas das notas obtidas.
    O arquivo deve representar a configuração aplicável aos registros exportados.
    """
    if not caminho.exists():
        raise FileNotFoundError(
            f'Falta {caminho.name}: exporte id e grade da tabela mdl_vpl.'
        )
    maximas = {}
    for linha in ler_tsv(caminho):
        if not {'id', 'grade'} <= linha.keys():
            raise ValueError('A exportação de mdl_vpl precisa das colunas id e grade.')
        atividade = linha['id'].strip()
        if not atividade.isdigit() or atividade in maximas:
            raise ValueError('Identificador de atividade inválido ou duplicado na exportação de máximas.')
        try:
            valor = float(linha['grade'])
        except ValueError as exc:
            raise ValueError('Configuração grade não numérica na exportação de mdl_vpl.') from exc
        if not math.isfinite(valor):
            raise ValueError('Configuração grade não finita na exportação de mdl_vpl.')
        maximas[atividade] = valor
    if not maximas:
        raise ValueError('A exportação de máximas está vazia.')
    return maximas


def normalizar(nota: float | None, maxima: float | None) -> float | None:
    """Retorna 0--1; sem máximo conhecido ou com nota inconsistente, retorna nulo.

    Não satura em 1: isso esconderia notas acima do máximo e configurações
    históricas incompatíveis. A nota original é preservada em X-Grade/nota.
    """
    if nota is None or maxima is None:
        return None
    if not math.isfinite(nota) or not math.isfinite(maxima) or maxima <= 0:
        return None
    if not 0 <= nota <= maxima:
        return None
    return round(nota / maxima, 4)
