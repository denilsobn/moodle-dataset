"""Higienização dos campos de texto livre que vão para o dataset público.

Os enunciados de questão e os nomes de curso são públicos por decisão de
projeto, mas são texto digitado à mão: já existe no dataset um curso chamado
"Lógica-Fortaleza Davi Romero", que carrega o nome de um docente dentro de um
campo que deveria ser "só a disciplina". Publicar texto livre sem passar por
aqui anula a pseudonimização feita nas colunas de identificador.

A limpeza tem três camadas:

1. Padrões (CPF, e-mail, telefone, matrícula): removidos sempre, sem exceção.
2. Nomes do cadastro: qualquer par de palavras adjacentes que coincida com o
   nome real de um aluno ou docente do próprio dataset é removido. Usar pares
   (e não palavras isoladas) evita destruir enunciados por causa de um "Ana" ou
   "Silva" solto, sem perder a detecção de "DAVI ROMERO" ou "MARIA EDUARDA".
3. Revisão humana: o que parece nome próprio mas não está no cadastro é apenas
   SINALIZADO num relatório, para decisão manual, e pode ser removido de vez
   listando o trecho em `entrada/redacoes_manuais.txt`.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from . import config

MARCA = "[NOME REMOVIDO]"

# --------------------------------------------------------------------------
# Camada 1 — padrões que nunca podem sair
# --------------------------------------------------------------------------
RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
RE_CPF_FORMATADO = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
# Onze dígitos isolados. A fronteira exclui letras de propósito: os pseudônimos
# são hexadecimais (SUB-9CC15214550740F8) e contêm trechos de 11 dígitos que não
# são CPF nenhum. Um CPF de verdade vem cercado por vírgula, espaço ou fim de campo.
RE_ONZE_DIGITOS = re.compile(r"(?<![0-9A-Za-z])(\d{11})(?![0-9A-Za-z])")
RE_TELEFONE = re.compile(r"(?<!\d)(?:\(\d{2}\)\s?)?9?\d{4}[-\s]\d{4}(?!\d)")

PADROES = [
    (RE_EMAIL, "[EMAIL REMOVIDO]"),
    (RE_CPF_FORMATADO, "[CPF REMOVIDO]"),
    (RE_TELEFONE, "[TELEFONE REMOVIDO]"),
]

# --------------------------------------------------------------------------
# Camada 3 — nomes comuns no Brasil, usados APENAS para sinalizar revisão
# --------------------------------------------------------------------------
NOMES_COMUNS = {
    "ana", "maria", "jose", "joao", "antonio", "francisco", "carlos", "paulo",
    "pedro", "lucas", "luiz", "luis", "marcos", "gabriel", "rafael", "daniel",
    "marcelo", "bruno", "eduardo", "felipe", "raimundo", "rodrigo", "manoel",
    "mateus", "matheus", "andre", "fernando", "fabio", "leonardo", "gustavo",
    "roberto", "sergio", "diego", "alexandre", "tiago", "thiago", "vinicius",
    "ricardo", "guilherme", "arthur", "artur", "davi", "david", "samuel",
    "igor", "caio", "victor", "vitor", "renan", "juliana", "adriana",
    "fernanda", "patricia", "aline", "sandra", "camila", "amanda", "bruna",
    "jessica", "leticia", "julia", "luciana", "vanessa", "mariana", "gabriela",
    "raquel", "rafaela", "beatriz", "larissa", "carolina", "isabela", "sofia",
    "livia", "yasmin", "vitoria", "nicolas", "enzo", "heitor", "lorenzo",
    "miguel", "bernardo", "emanuel", "sidarta", "romero", "denilson",
}

SOBRENOMES_COMUNS = {
    "silva", "santos", "oliveira", "souza", "sousa", "lima", "pereira",
    "ferreira", "alves", "rodrigues", "costa", "gomes", "martins", "araujo",
    "melo", "barbosa", "ribeiro", "almeida", "carvalho", "nascimento",
    "cavalcante", "cavalcanti", "fernandes", "moreira", "nunes", "marques",
    "machado", "freitas", "cardoso", "teixeira", "andrade", "vieira", "rocha",
    "dias", "monteiro", "mendes", "correia", "castro", "campos", "duarte",
    "brandao", "antunes", "moura", "pinheiro", "queiroz", "bezerra", "aguiar",
    "sampaio", "viana", "mota", "matos", "chaves", "holanda", "girao",
}

PALAVRAS_LIGACAO = {"de", "da", "do", "das", "dos", "e"}
RE_PALAVRA = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]{2,}")


def permitido_em_texto(trecho: str) -> bool:
    """True se o trecho for um nome que PODE ficar (autor, algoritmo, ferramenta).

    Usada tanto pela limpeza quanto pela auditoria: sem isso, a auditoria
    reprovaria "Ana Fernanda Ascencio" toda vez que existisse uma aluna
    chamada Ana Fernanda no cadastro.
    """
    alvo = sem_acento_minusculo(trecho)
    return any(p in alvo or alvo in p for p in config.PERMITIDOS_EM_TEXTO)


def sem_acento_minusculo(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in normalizado if not unicodedata.combining(c)).lower()


class Higienizador:
    """Aplica as três camadas e acumula o que precisa de olho humano."""

    def __init__(self) -> None:
        self._bigramas: set[tuple[str, str]] = set()
        self._redacoes_manuais: list[str] = []
        self._cache: dict[str, str] = {}
        self.suspeitas: dict[str, set[str]] = {}   # trecho suspeito -> onde apareceu
        self.removidos: dict[str, int] = {}        # trecho removido -> quantas vezes

    # ----------------------------------------------------------------------
    def registrar_pessoa(self, nome_completo: str) -> None:
        """Alimenta o cadastro de nomes reais (aluno ou docente)."""
        tokens = [
            t for t in RE_PALAVRA.findall(sem_acento_minusculo(nome_completo))
            if t not in PALAVRAS_LIGACAO
        ]
        for a, b in zip(tokens, tokens[1:]):
            if len(a) >= 3 and len(b) >= 3:
                self._bigramas.add((a, b))
        self._cache.clear()

    def carregar_redacoes_manuais(self, caminho: Path) -> int:
        """Lê trechos que o mantenedor mandou remover literalmente."""
        if not caminho.exists():
            return 0
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            trecho = linha.strip()
            if trecho and not trecho.startswith("#"):
                self._redacoes_manuais.append(trecho)
        self._redacoes_manuais.sort(key=len, reverse=True)
        self._cache.clear()
        return len(self._redacoes_manuais)

    # ----------------------------------------------------------------------
    def limpar(self, texto: str, origem: str = "", rigoroso: bool = False) -> str:
        """Devolve o texto pronto para publicação.

        `rigoroso` amplia a sinalização (não a remoção) para nomes próprios
        isolados. Vale para campos curtos como nome de curso, onde uma única
        palavra já costuma ser gente — "TESTE Sidarta" —, e não para enunciados,
        onde sinalizar palavra solta geraria ruído demais.
        """
        if not texto:
            return ""
        chave_cache = (texto, rigoroso)
        if chave_cache in self._cache:
            return self._cache[chave_cache]

        limpo = texto
        for trecho in self._redacoes_manuais:
            if trecho.lower() in limpo.lower():
                limpo = re.sub(re.escape(trecho), MARCA, limpo, flags=re.IGNORECASE)
                self.removidos[trecho] = self.removidos.get(trecho, 0) + 1

        for padrao, marca in PADROES:
            limpo, n = padrao.subn(marca, limpo)
            if n:
                self.removidos[marca] = self.removidos.get(marca, 0) + n

        # Onze dígitos seguidos: neste dataset isso é matrícula/CPF.
        limpo, n = RE_ONZE_DIGITOS.subn("[ID REMOVIDO]", limpo)
        if n:
            self.removidos["[ID REMOVIDO]"] = self.removidos.get("[ID REMOVIDO]", 0) + n

        limpo = self._remover_nomes_do_cadastro(limpo)
        self._sinalizar_suspeitas(limpo, origem, rigoroso)

        limpo = re.sub(r"\s{2,}", " ", limpo).strip()
        self._cache[chave_cache] = limpo
        return limpo

    # ----------------------------------------------------------------------
    def _remover_nomes_do_cadastro(self, texto: str) -> str:
        palavras = list(RE_PALAVRA.finditer(texto))
        if len(palavras) < 2:
            return texto

        normalizadas = [sem_acento_minusculo(p.group()) for p in palavras]
        spans: list[tuple[int, int, str]] = []
        i = 0
        while i < len(palavras) - 1:
            a, b = normalizadas[i], normalizadas[i + 1]
            j = i + 1
            # atravessa "de", "da", "dos" entre nome e sobrenome
            if b in PALAVRAS_LIGACAO and i + 2 < len(palavras):
                b, j = normalizadas[i + 2], i + 2

            if (a, b) in self._bigramas:
                fim = j
                # Estende enquanto os pares seguintes também forem do cadastro,
                # pulando "de"/"da"/"dos" como na primeira comparação: sem isso,
                # "MARIA EDUARDA FERREIRA DE OLIVEIRA" perderia só o começo e
                # deixaria "DE OLIVEIRA" publicado.
                while True:
                    proximo = fim + 1
                    if proximo >= len(palavras):
                        break
                    if (normalizadas[proximo] in PALAVRAS_LIGACAO
                            and proximo + 1 < len(palavras)):
                        proximo += 1
                    if (normalizadas[fim], normalizadas[proximo]) not in self._bigramas:
                        break
                    fim = proximo
                inicio_c, fim_c = palavras[i].start(), palavras[fim].end()
                if not self._permitido(texto[inicio_c:fim_c]):
                    spans.append((inicio_c, fim_c, texto[inicio_c:fim_c]))
                    i = fim + 1
                    continue
            i += 1

        for inicio, fim, trecho in reversed(spans):
            texto = texto[:inicio] + MARCA + texto[fim:]
            self.removidos[trecho] = self.removidos.get(trecho, 0) + 1
        return texto

    def _permitido(self, trecho: str) -> bool:
        return permitido_em_texto(trecho)

    def _sinalizar_suspeitas(self, texto: str, origem: str, rigoroso: bool = False) -> None:
        palavras = RE_PALAVRA.findall(texto)
        normalizadas = [sem_acento_minusculo(p) for p in palavras]

        if rigoroso:
            for palavra, normalizada in zip(palavras, normalizadas):
                if normalizada in NOMES_COMUNS and not self._permitido(palavra):
                    self.suspeitas.setdefault(palavra, set()).add(origem[:120])

        for k, (a, b) in enumerate(zip(normalizadas, normalizadas[1:])):
            nome_e_sobrenome = a in NOMES_COMUNS and b in SOBRENOMES_COMUNS
            dois_nomes = a in NOMES_COMUNS and b in NOMES_COMUNS
            if not (nome_e_sobrenome or dois_nomes):
                continue
            trecho = f"{palavras[k]} {palavras[k + 1]}"
            if self._permitido(trecho):
                continue
            self.suspeitas.setdefault(trecho, set()).add(origem[:120])

    # ----------------------------------------------------------------------
    def relatorio(self) -> str:
        linhas = ["# Revisão de texto livre", ""]
        linhas.append(f"Trechos removidos automaticamente: {len(self.removidos)}")
        for trecho, n in sorted(self.removidos.items(), key=lambda x: -x[1])[:60]:
            linhas.append(f"  - {trecho!r}: {n}x")
        linhas.append("")
        linhas.append(f"Possíveis nomes NÃO removidos (revisar à mão): {len(self.suspeitas)}")
        if self.suspeitas:
            linhas.append(
                "Para remover, copie o trecho para entrada/redacoes_manuais.txt "
                "e rode a anonimização de novo."
            )
        for trecho, origens in sorted(self.suspeitas.items()):
            exemplo = next(iter(sorted(origens)))
            linhas.append(f"  - {trecho!r}  (ex.: {exemplo})")
        return "\n".join(linhas) + "\n"
