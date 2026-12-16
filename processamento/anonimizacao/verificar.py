"""Auditoria das tabelas do dataset antes de publicar.

Abre tudo o que está em `dataset/` e `json/` (menos os pacotes de código,
auditados por `verificar-codigo`) e procura o que não pode estar lá: CPF, e-mail e identificador que não seja o inteiro anônimo.

Os CPFs usados na busca vêm da exportação bruta, lida só em memória.
Sai com código 1 se encontrar qualquer problema.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import sys
from pathlib import Path

from . import bruto, config
from .notas import normalizar
from .texto import RE_EMAIL, RE_ONZE_DIGITOS, RE_TELEFONE


RE_INTEIRO = re.compile(r"^\d+$")
COLUNAS_ID = {"EventID", "SubjectID", "Order", "Attempt"}

def cpf_valido(digitos: str) -> bool:
    """Confere os dois dígitos verificadores do CPF."""
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(digitos[i]) * ((n + 1) - i) for i in range(n))
        if soma * 10 % 11 % 10 != int(digitos[n]):
            return False
    return True


class Auditoria:
    def __init__(self) -> None:
        self.erros: list[str] = []
        self.avisos: list[str] = []
        self.cpfs: set[str] = set()

    def carregar_cadastro(self, relatorio: Path) -> None:
        if not relatorio.exists():
            self.avisos.append(f"{relatorio.name} ausente: busca por CPF do cadastro pulada.")
            return
        print(f"  lendo CPFs de {relatorio.name} (leva alguns segundos)...", flush=True)
        for l in bruto.ler_tsv(relatorio):
            self.cpfs.add(l["matricula"].strip())
        self.cpfs.discard("")

    # ----------------------------------------------------------------------
    def verificar_texto(self, local: str, linha: str) -> None:
        for digitos in RE_ONZE_DIGITOS.findall(linha):
            if digitos in self.cpfs or cpf_valido(digitos):
                self.erros.append(f"{local}: sequência de 11 dígitos com cara de CPF")
                break
        if RE_EMAIL.search(linha):
            self.erros.append(f"{local}: endereço de e-mail")
        if RE_TELEFONE.search(linha):
            self.avisos.append(f"{local}: sequência parecida com telefone")

    def verificar_tabela(self, caminho: Path) -> int:
        abrir = gzip.open if caminho.suffix == ".gz" else open
        n = 0
        with abrir(caminho, "rt", encoding="utf-8", newline="") as f:
            leitor = csv.DictReader(f)
            ids = COLUNAS_ID & set(leitor.fieldnames or [])
            texto = [c for c in leitor.fieldnames or [] if c.startswith("X-") and c not in {
                "X-Grade", "X-ManualGrade", "X-IsGrader", "X-MaxGrade", "X-ObservedMaxGrade",
                'X-ConfiguredGrade'}]
            for n, linha in enumerate(leitor, start=2):
                local = f"{caminho.name}:{n}"
                for coluna in ids:
                    valor = linha.get(coluna) or ""
                    if valor and not RE_INTEIRO.match(valor):
                        self.erros.append(f"{local}: {coluna} não é o inteiro anônimo ({valor!r})")
                if texto:
                    self.verificar_texto(local, " | ".join(linha.get(c) or "" for c in texto))
        return n

    def verificar_normalizacao(self, destino: Path) -> None:
        """Confere todas as notas contra os máximos publicados em Problem.csv."""
        with (destino / 'LinkTables' / 'Problem.csv').open(encoding='utf-8', newline='') as f:
            maximas = {r['ProblemID']: bruto.nota(r['X-MaxGrade']) for r in csv.DictReader(f)}
        total = 0
        with gzip.open(destino / 'MainTable.csv.gz', 'rt', encoding='utf-8', newline='') as f:
            for total, r in enumerate(csv.DictReader(f), 1):
                if r['ProblemID'] not in maximas:
                    self.erros.append('MainTable: questão sem registro em Problem.csv')
                    continue
                esperado = normalizar(bruto.nota(r['X-Grade']), maximas[r['ProblemID']])
                obtido = bruto.nota(r['Score'])
                if (r['Score'] and obtido is None) or obtido != esperado:
                    self.erros.append(f'MainTable.csv.gz:{total + 1}: Score incompatível com X-MaxGrade')
        print(f'  normalização: {total:,} submissões conferidas contra Problem.csv')

    # ----------------------------------------------------------------------
    def verificar_json(self, pasta: Path) -> None:
        """Confere json/: só os campos esperados, ids inteiros, texto sem dado pessoal.

        Os arquivos achatados/ e agregados/ são rearranjos dos mesmos registros
        do jsonl/; basta auditar o jsonl/ e conferir que os outros existem.
        """
        esperados = {"id_submissao", "id_aluno", "turma", "curso", "id_atividade",
                     "nome_atividade", "data_envio", "tentativa", "nota",
                     "nota_normalizada", "nota_manual", "link_codigo"}
        if not pasta.exists():
            self.avisos.append(f"{pasta.name}/ não existe: JSON não auditado.")
            return
        textos: set[str] = set()
        total = 0
        for arquivo in sorted(pasta.glob("*/jsonl/*.jsonl.gz")):
            with gzip.open(arquivo, "rt", encoding="utf-8") as f:
                for n, linha in enumerate(f, start=1):
                    registro = json.loads(linha)
                    total += 1
                    if set(registro) != esperados:
                        self.erros.append(f"{arquivo.name}:{n}: campos inesperados {sorted(set(registro) ^ esperados)}")
                        return
                    for campo in ("id_submissao", "id_aluno", "tentativa"):
                        if not isinstance(registro[campo], int):
                            self.erros.append(f"{arquivo.name}:{n}: {campo} não é o inteiro anônimo")
                    for campo in ("curso", "nome_atividade", "turma"):
                        if registro[campo]:
                            textos.add(registro[campo])
            ano = arquivo.parent.parent.name
            for visao in ("achatados", "agregados"):
                if not any((pasta / ano / visao).glob("*.json.gz")):
                    self.erros.append(f"json/{ano}/{visao}/ vazio")
        for texto in sorted(textos):
            self.verificar_texto("json (título/curso/turma)", texto)
        print(f"  json/: {total:,} registros, {len(textos):,} textos distintos auditados")


def verificar(destino: Path = config.DIR_DATASET, relatorio: Path = config.ARQ_RELATORIO) -> int:
    print(f"Auditando {destino}")
    if not (destino / "MainTable.csv.gz").exists():
        print("  MainTable.csv.gz não existe. Rode `python -m anonimizacao tabelas` antes.")
        return 1
    auditoria = Auditoria()
    auditoria.carregar_cadastro(relatorio)
    print(f"  cadastro: {len(auditoria.cpfs):,} CPFs")

    for caminho in sorted(destino.rglob("*")):
        if caminho.is_file() and caminho.name.endswith((".csv", ".csv.gz")):
            n = auditoria.verificar_tabela(caminho)
            print(f"  {caminho.relative_to(destino)}: {max(n - 1, 0):,} linhas")
        elif caminho.is_file() and caminho.suffix in {".txt", ".md"}:
            # O bloco CONTATO do README.txt tem, de propósito, nome e e-mail do
            # responsável (o ProgSnap2 exige). Ele vai até a primeira linha em
            # branco; o resto do arquivo é auditado normalmente.
            no_contato = False
            for i, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), 1):
                if linha.strip().upper() == "CONTATO":
                    no_contato = True
                    continue
                if no_contato:
                    no_contato = bool(linha.strip())
                    continue
                auditoria.verificar_texto(f"{caminho.name}:{i}", linha)
    auditoria.verificar_normalizacao(destino)
    auditoria.verificar_json(config.DIR_JSON)

    for aviso in auditoria.avisos[:20]:
        print(f"  AVISO  {aviso}")
    if auditoria.erros:
        for erro in auditoria.erros[:40]:
            print(f"  ERRO   {erro}")
        if len(auditoria.erros) > 40:
            print(f"  ERRO   … e mais {len(auditoria.erros) - 40}")
        print(f"\nREPROVADO: {len(auditoria.erros)} problema(s). NÃO publique ainda.")
        return 1
    print("\nAPROVADO: padrões de identificação e estrutura das tabelas verificados.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(verificar())
