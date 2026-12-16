"""Gera o dataset anônimo de submissões VPL/Moodle no formato ProgSnap2.

Lê a exportação bruta do Moodle, troca identificadores por inteiros sequenciais
sem guardar a correspondência e trata autoria e padrões de identificação.
O alcance e as limitações estão em processamento/ANONIMIZACAO.md.

Uso (de dentro de `processamento/`):
    python -m anonimizacao tabelas
    python -m anonimizacao codigo
    python -m anonimizacao verificar
    python -m anonimizacao verificar-codigo
"""

__version__ = "2.0.0"
