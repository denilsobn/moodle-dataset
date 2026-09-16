"""Pseudonimização com chave secreta (HMAC-SHA256) e tabela de reidentificação.

Por que HMAC e não SHA-256 puro
-------------------------------
A `matricula` deste dataset é, na verdade, o CPF do aluno. O espaço de CPFs
válidos tem ~10^10 elementos. Um SHA-256 simples de um CPF é quebrado por força
bruta em minutos numa GPU comum: bastaria testar todos os CPFs, comparar o hash
e reidentificar o dataset inteiro. Um "salt" público não resolve nada nesse caso.

HMAC-SHA256 com uma chave secreta de 256 bits torna o ataque inviável: sem a
chave não existe forma de gerar os candidatos. A chave fica em `segredo/`, que é
ignorado pelo Git. Isso é o que a LGPD (art. 13) e as diretrizes da ENISA
descrevem como pseudonimização com chave separada.

Consequência prática: a chave é o que permite reidentificar. Se ela vazar junto
com o dataset, o dataset deixa de ser anônimo. Se ela for perdida, os dados já
publicados continuam válidos, mas nenhuma reidentificação é mais possível e
nenhuma exportação futura será compatível com a antiga.
"""

from __future__ import annotations

import csv
import gzip
import hmac
import os
import secrets
import stat
from hashlib import sha256
from pathlib import Path

from . import config


# --------------------------------------------------------------------------
# Chave
# --------------------------------------------------------------------------
def carregar_ou_criar_chave(caminho: Path = config.ARQ_CHAVE) -> bytes:
    """Lê a chave secreta; cria uma nova de 256 bits na primeira execução."""
    if caminho.exists():
        chave = bytes.fromhex(caminho.read_text(encoding="ascii").strip())
        if len(chave) < 32:
            raise ValueError(
                f"Chave em {caminho} tem apenas {len(chave)} bytes; esperado >= 32."
            )
        return chave

    caminho.parent.mkdir(parents=True, exist_ok=True)
    chave = secrets.token_bytes(32)
    caminho.write_text(chave.hex(), encoding="ascii")
    try:
        os.chmod(caminho, stat.S_IRUSR | stat.S_IWUSR)  # 0600 onde houver suporte
    except OSError:
        pass
    print(f"  [chave] nova chave de 256 bits criada em {caminho}")
    print("  [chave] guarde um backup FORA do repositório: sem ela não há reidentificação.")
    return chave


# --------------------------------------------------------------------------
# Pseudonimizador
# --------------------------------------------------------------------------
class Pseudonimizador:
    """Converte identificadores reais em chaves estáveis e opacas.

    Estável: o mesmo valor de entrada sempre gera o mesmo pseudônimo, entre
    execuções e entre anos, o que é exatamente o que permite acompanhar um
    aluno ao longo de várias disciplinas sem saber quem ele é.
    """

    def __init__(self, chave: bytes):
        self._chave = chave
        self._cache: dict[tuple[str, str], str] = {}
        # dominio -> {pseudonimo: valor_original}, usado para detectar colisão
        self._vistos: dict[str, dict[str, str]] = {}
        # dominio -> {pseudonimo: {atributo: valor}}, base da tabela de reidentificação
        self.correspondencias: dict[str, dict[str, dict[str, str]]] = {}

    def __call__(self, dominio: str, valor: str) -> str:
        return self.pseudonimo(dominio, valor)

    def pseudonimo(self, dominio: str, valor: str) -> str:
        """Devolve o pseudônimo de `valor` dentro de `dominio` ('aluno', etc.)."""
        valor = (valor or "").strip()
        if not valor or valor.upper() == "NULL":
            return ""

        chave_cache = (dominio, valor)
        if chave_cache in self._cache:
            return self._cache[chave_cache]

        regra = config.PSEUDONIMOS[dominio]
        # O domínio entra na mensagem para que o mesmo número usado como id de
        # aluno e como id de professor não gere o mesmo pseudônimo.
        mensagem = f"{dominio}\x00{valor}".encode("utf-8")
        digest = hmac.new(self._chave, mensagem, sha256).hexdigest()
        pseudo = f"{regra['prefixo']}-{digest[: regra['tamanho']].upper()}"

        vistos = self._vistos.setdefault(dominio, {})
        anterior = vistos.get(pseudo)
        if anterior is not None and anterior != valor:
            raise RuntimeError(
                f"Colisão de pseudônimo em '{dominio}': {anterior!r} e {valor!r} "
                f"geraram {pseudo}. Aumente 'tamanho' em config.PSEUDONIMOS."
            )
        vistos[pseudo] = valor

        self._cache[chave_cache] = pseudo
        return pseudo

    def registrar(self, dominio: str, pseudo: str, **atributos: str) -> None:
        """Guarda os dados reais ligados a um pseudônimo, para a tabela local."""
        if not pseudo:
            return
        registro = self.correspondencias.setdefault(dominio, {}).setdefault(pseudo, {})
        for nome, valor in atributos.items():
            if valor and not registro.get(nome):
                registro[nome] = valor

    # ----------------------------------------------------------------------
    def gravar_tabelas(self, destino: Path = config.DIR_SEGREDO) -> list[Path]:
        """Grava as tabelas de reidentificação em `segredo/` (nunca versionadas)."""
        destino.mkdir(parents=True, exist_ok=True)
        gerados: list[Path] = []

        for dominio, registros in sorted(self.correspondencias.items()):
            colunas = ["pseudonimo"]
            for registro in registros.values():
                for nome in registro:
                    if nome not in colunas:
                        colunas.append(nome)

            grande = len(registros) > 100_000
            nome_arq = f"reidentificacao_{dominio}.csv" + (".gz" if grande else "")
            caminho = destino / nome_arq
            abrir = (
                (lambda p: gzip.open(p, "wt", encoding="utf-8", newline=""))
                if grande
                else (lambda p: open(p, "w", encoding="utf-8", newline=""))
            )
            with abrir(caminho) as saida:
                escritor = csv.DictWriter(saida, fieldnames=colunas)
                escritor.writeheader()
                for pseudo, registro in sorted(registros.items()):
                    escritor.writerow({"pseudonimo": pseudo, **registro})
            try:
                os.chmod(caminho, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
            gerados.append(caminho)

        aviso = destino / "LEIA-ME.txt"
        aviso.write_text(
            "ESTA PASTA NÃO PODE SER PUBLICADA, ENVIADA POR E-MAIL OU SINCRONIZADA\n"
            "EM NUVEM COMPARTILHADA.\n\n"
            "chave.key                      chave de 256 bits da pseudonimização\n"
            "reidentificacao_aluno.csv      pseudônimo -> CPF e nome do aluno\n"
            "reidentificacao_professor.csv  pseudônimo -> id/nome do docente\n"
            "reidentificacao_submissao.csv.gz  pseudônimo -> id real da submissão\n\n"
            "Juntando qualquer um destes arquivos ao dataset público, a anonimização\n"
            "deixa de existir. O .gitignore da raiz já bloqueia a pasta inteira;\n"
            "confira com `git check-ignore -v segredo/chave.key` antes de publicar.\n",
            encoding="utf-8",
        )
        gerados.append(aviso)
        return gerados
