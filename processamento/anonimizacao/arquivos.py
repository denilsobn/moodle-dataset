"""Anonimiza o código e gera um pacote tar.zst por ano.

O conteúdo de linhas de autoria em comentários, matrículas, CPFs e e-mails
é substituído por marcadores. Arquivos binários não são publicados.
As regras não procuram nomes por palavras ou por partes de nomes.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import shutil
import subprocess
import tarfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path

from . import bruto, config
from .texto import MARCA, RE_CPF_FORMATADO


RE_PASTA_BRUTA = re.compile(r"^(\d+)_(\d+)_(\d+)$")
RE_CAMINHO_PUBLICO = re.compile(r"^\d{4}(?:/\d+(?:/.+)?)?$")

LINGUAGENS = {
    ".c": "C", ".h": "C/C++", ".cpp": "C++", ".cc": "C++", ".cxx": "C++",
    ".hpp": "C++", ".py": "Python", ".java": "Java", ".sql": "SQL",
    ".pro": "Prolog", ".pl": "Prolog", ".hs": "Haskell", ".asm": "Assembly",
    ".s": "Assembly", ".js": "JavaScript", ".ts": "TypeScript", ".v": "Verilog",
    ".vhd": "VHDL", ".vhdl": "VHDL", ".go": "Go", ".rs": "Rust", ".kt": "Kotlin",
    ".cs": "C#", ".php": "PHP", ".rb": "Ruby", ".lua": "Lua", ".m": "Octave",
    ".r": "R", ".sh": "Shell", ".scm": "Scheme", ".lisp": "Lisp", ".pas": "Pascal",
    ".f90": "Fortran", ".txt": "Texto", ".md": "Texto", ".bf": "Brainfuck",
}
EXTENSOES_TEXTO_LIVRE = {".txt", ".md", ""}

MARCA_EMAIL = "[EMAIL REMOVIDO]"
MARCA_CPF = "[CPF REMOVIDO]"
MARCA_MATRICULA = "[MATRICULA REMOVIDA]"

# E-mail com domínio de verdade (TLD de 2+ letras): `a@b.T` do numpy não casa.
RE_EMAIL_CODIGO = re.compile(
    r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])"
)
RE_ONZE = re.compile(r"(?<![0-9A-Za-z])\d{11}(?![0-9A-Za-z])")

# Marcador de comentário no começo da linha. Sem ele, "nome:" é código comum.
_COMENTARIO = r"(?://+|#+|/\*+|\*+[ \t]|--+|;+|%+|')"
_CHAVE_AUTORIA = (
    r"(?:autho?rs?|autor(?:a|es|as)?|alun[oa]s?|nomes?(?:[ \t]+completo)?|estudantes?"
    r"|discentes?|integrantes?|equipe|dupla|grupo|membros?"
    r"|(?:feito|desenvolvido|criado|escrito|elaborado|implementado|resolvido)[ \t]+por"
    r"|(?:created|written|made)[ \t]+by|programad(?:or|ora))"
)
_VALOR = r"(?P<valor>[^\r\n]*?)(?P<pos>[ \t]*(?:\*+/)?[ \t]*)(?=\r?$)"
# Javadoc: "@author Fulano" dispensa o dois-pontos.
RE_AUTORIA_JAVADOC = re.compile(
    r"(?im)^(?P<pre>[ \t]*(?:/\*+|\*+|//+|#+)?[ \t]*@(?:author|autor)\b[ \t:\-]*)" + _VALOR
)
# Só ":" e "-" como separador: "=" pegaria atribuição, e `*nome = x;` é C válido.
RE_AUTORIA_COMENTARIO = re.compile(
    rf"(?im)^(?P<pre>[ \t]*{_COMENTARIO}[ \t*!]*{_CHAVE_AUTORIA}[ \t]*[:\-–][ \t]*)" + _VALOR
)
RE_AUTORIA_TEXTO = re.compile(
    rf"(?im)^(?P<pre>[ \t]*(?:{_COMENTARIO})?[ \t*!]*{_CHAVE_AUTORIA}[ \t]*[:\-–][ \t]*)" + _VALOR
)
RE_MATRICULA_CHAVE = re.compile(
    r"(?i)(?P<pre>\bmatr(?:[ií]cula|\.)[ \t]*(?:n[º°o]\.?)?[ \t]*[:=\-–]?[ \t]*)(?P<num>\d{6,8})(?!\d)"
)
RE_SEIS_DIGITOS = re.compile(r"(?<![\w.])\d{6}(?![\w.])")


# Higienização de um arquivo
class HigienizadorCodigo:
    def __init__(self, cpfs: set[str]):
        self.cpfs = set(cpfs)
        # (regra, trecho original) -> ocorrências; vai para revisao_local/, nunca a público
        self.revisao: Counter = Counter()

    # ----------------------------------------------------------------------
    def texto(self, texto: str, extensao: str = "") -> tuple[str, int]:
        """Devolve (texto higienizado, número de trechos removidos)."""
        n = 0

        def contar(regra):
            def trocar(m):
                nonlocal n
                n += 1
                self.revisao[(regra, m.group())] += 1
                return {"email": MARCA_EMAIL, "cpf": MARCA_CPF}[regra]
            return trocar

        if "@" in texto:
            texto = RE_EMAIL_CODIGO.sub(contar("email"), texto)
        texto = RE_CPF_FORMATADO.sub(contar("cpf"), texto)
        if self.cpfs:
            texto = RE_ONZE.sub(
                lambda m: contar("cpf")(m) if m.group() in self.cpfs else m.group(), texto
            )

        def autoria(m):
            nonlocal n
            valor = m.group("valor")
            if valor.strip() == MARCA:
                return m.group()
            if MARCA not in valor and not re.search(r"[A-Za-zÀ-ÿ]", valor):
                return m.group()
            # "// nome - idade", "# aluno: struct": uma palavra só, minúscula, é
            # descrição de campo. Nome de gente tem maiúscula ou mais de uma palavra.
            if MARCA not in valor and re.fullmatch(r"[a-zà-ÿ_]+[;,.]?", valor.strip()):
                return m.group()
            self.revisao[("autoria", valor.strip())] += 1
            n += 1
            return m.group("pre") + MARCA + m.group("pos")

        texto = RE_AUTORIA_JAVADOC.sub(autoria, texto)
        regra_autoria = RE_AUTORIA_TEXTO if extensao in EXTENSOES_TEXTO_LIVRE else RE_AUTORIA_COMENTARIO
        texto = regra_autoria.sub(autoria, texto)

        def matricula(m):
            nonlocal n
            n += 1
            self.revisao[("matricula", "<número>")] += 1
            return m.group("pre") + MARCA_MATRICULA

        texto = RE_MATRICULA_CHAVE.sub(matricula, texto)
        if MARCA in texto:
            linhas = texto.split("\n")
            for i, linha in enumerate(linhas):
                if MARCA in linha and RE_SEIS_DIGITOS.search(linha):
                    linhas[i], k = RE_SEIS_DIGITOS.subn(MARCA_MATRICULA, linha)
                    n += k
                    self.revisao[("matricula", "<número junto de nome>")] += k
            texto = "\n".join(linhas)
        return texto, n

    # ----------------------------------------------------------------------
    def arquivo(self, dados: bytes, nome: str) -> tuple[bytes | None, int]:
        """(bytes publicáveis, trechos removidos); None se o arquivo não pode sair."""
        extensao = Path(nome).suffix.lower()
        if extensao in config.EXTENSOES_BINARIAS or b"\x00" in dados[:8192]:
            return None, 0
        try:
            texto, codificacao = dados.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            # latin-1 decodifica qualquer byte e volta exatamente aos mesmos bytes.
            texto, codificacao = dados.decode("latin-1"), "latin-1"
        limpo, n = self.texto(texto, extensao)
        if not n:
            return dados, 0
        return limpo.encode(codificacao, errors="replace"), n

    def nome_de_arquivo(self, nome: str) -> str:
        limpo, n = self.texto(nome, extensao="__nome__")
        if not n:
            return nome
        for marca, troca in ((MARCA, "NOME-REMOVIDO"), (MARCA_EMAIL, "EMAIL-REMOVIDO"),
                             (MARCA_CPF, "CPF-REMOVIDO"), (MARCA_MATRICULA, "MATRICULA-REMOVIDA")):
            limpo = limpo.replace(marca, troca)
        return re.sub(r"[\\/:*?\"<>|]", "_", limpo)


# zstd: Python 3.14 (compression.zstd), pacote zstandard ou o executável
def _executavel_zstd() -> str:
    candidatos = [shutil.which("zstd"), r"C:\msys64\ucrt64\bin\zstd.exe", r"C:\msys64\usr\bin\zstd.exe"]
    for c in candidatos:
        if c and Path(c).exists():
            return c
    raise SystemExit(
        "Não achei suporte a zstd. Use Python 3.14+, `pip install zstandard` ou "
        "instale o executável zstd (https://github.com/facebook/zstd/releases)."
    )


@contextmanager
def abrir_zstd_leitura(caminho: Path):
    try:
        from compression import zstd  # type: ignore[import-not-found]
    except ImportError:
        zstd = None
    if zstd is not None:
        with zstd.open(caminho, "rb") as f:
            yield f
        return
    try:
        import zstandard  # type: ignore[import-not-found]
    except ImportError:
        zstandard = None
    if zstandard is not None:
        with open(caminho, "rb") as bruto, zstandard.ZstdDecompressor().stream_reader(bruto) as f:
            yield f
        return

    proc = subprocess.Popen([_executavel_zstd(), "-dcq", str(caminho)], stdout=subprocess.PIPE)
    try:
        yield proc.stdout
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    # O tar para no marcador de fim, antes do fim do fluxo: drenar o resto evita
    # que o zstd morra com "broken pipe" e saia com erro.
    while proc.stdout.read(1 << 20):
        pass
    proc.stdout.close()
    if proc.wait() != 0:
        raise RuntimeError(f"zstd falhou ao ler {caminho}")


@contextmanager
def abrir_zstd_escrita(caminho: Path, nivel: int):
    try:
        from compression import zstd  # type: ignore[import-not-found]
    except ImportError:
        zstd = None
    if zstd is not None:
        with zstd.open(caminho, "wb", level=nivel) as f:
            yield f
        return
    try:
        import zstandard  # type: ignore[import-not-found]
    except ImportError:
        zstandard = None
    if zstandard is not None:
        compressor = zstandard.ZstdCompressor(level=nivel, threads=-1)
        with open(caminho, "wb") as bruto, compressor.stream_writer(bruto) as f:
            yield f
        return

    proc = subprocess.Popen(
        [_executavel_zstd(), "-q", "-f", "-T0", f"-{nivel}", "-o", str(caminho), "-"],
        stdin=subprocess.PIPE,
    )
    try:
        yield proc.stdin
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"zstd falhou ao escrever {caminho}")


# Execução


def _info(nome: str, tipo: bytes, mtime: int, tamanho: int = 0) -> tarfile.TarInfo:
    """Cabeçalho novo e limpo: sem o usuário/máquina de quem exportou o dump."""
    info = tarfile.TarInfo(nome)
    info.type = tipo
    info.mode = 0o755 if tipo == tarfile.DIRTYPE else 0o644
    info.mtime = mtime
    info.size = tamanho
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


class SaidaAnual:
    """Escreve um pacote por ano, instalado somente quando concluido."""

    def __init__(self, destino: Path, ano: str, nivel: int, mtime_raiz: int):
        self.caminho = destino / f"{ano}.tar.zst"
        self.parcial = self.caminho.with_name(self.caminho.name + ".parcial")
        self._contexto = abrir_zstd_escrita(self.parcial, nivel)
        bruto_saida = self._contexto.__enter__()
        self.tar = tarfile.open(fileobj=bruto_saida, mode="w|", format=tarfile.PAX_FORMAT)
        self.addfile(_info(ano, tarfile.DIRTYPE, mtime_raiz))

    def addfile(self, info: tarfile.TarInfo, conteudo=None) -> None:
        self.tar.addfile(info, conteudo)
        self.tar.members.clear()

    def fechar(self) -> Path:
        self.tar.close()
        self._contexto.__exit__(None, None, None)
        self.parcial.replace(self.caminho)
        return self.caminho

    def abortar(self, exc: BaseException) -> None:
        self._contexto.__exit__(type(exc), exc, exc.__traceback__)


def processar_ano(
    ano: str,
    origem: Path,
    destino: Path,
    indice: dict[str, tuple[str, str, int, int]],
    higienizador: HigienizadorCodigo,
    nivel: int = config.NIVEL_ZSTD,
) -> dict:
    """Regrava um ano. `indice`: id da submissão no Moodle -> (questão, usuário, EventID, mtime)."""
    destino.mkdir(parents=True, exist_ok=True)

    est: Counter = Counter()
    linguagens: Counter = Counter()
    pastas: dict[str, tuple[str, int] | None] = {}
    com_arquivo: set[str] = set()
    nomes_usados: dict[str, set[str]] = {}

    def resolver(pasta: str):
        if pasta in pastas:
            return pastas[pasta]
        m = RE_PASTA_BRUTA.match(pasta)
        registro = indice.get(m.group(3)) if m else None
        if not m:
            est["pasta_nome_invalido"] += 1
            resolvido = None
        elif registro is None:
            est["pasta_sem_submissao_no_relatorio"] += 1
            resolvido = None
        elif (registro[0], registro[1]) != (m.group(1), m.group(2)):
            est["pasta_divergente_do_relatorio"] += 1
            resolvido = None
        else:
            resolvido = (f"{ano}/{registro[2]}", registro[3])
            est["pastas"] += 1
        pastas[pasta] = resolvido
        return resolvido

    mtime_raiz = min((r[3] for r in indice.values()), default=0)
    saida = SaidaAnual(destino, ano, nivel, mtime_raiz)
    try:
        with abrir_zstd_leitura(origem) as entrada, tarfile.open(fileobj=entrada, mode="r|") as tar_entrada:
            for membro in tar_entrada:
                tar_entrada.members.clear()
                partes = membro.name.strip("/").split("/")
                if partes[0] != ano:
                    est["fora_da_pasta_do_ano"] += 1
                    continue
                if len(partes) == 1:
                    continue      # a pasta do ano abre o pacote
                resolvido = resolver(partes[1])
                if resolvido is None:
                    continue
                code_state, mtime = resolvido
                if membro.isdir():
                    caminho = "/".join([code_state] + [higienizador.nome_de_arquivo(p) for p in partes[2:]])
                    saida.addfile(_info(caminho, tarfile.DIRTYPE, mtime))
                    continue
                if not membro.isfile():
                    est["ignorado_nao_regular"] += 1
                    continue

                com_arquivo.add(partes[1])
                est["arquivos"] += 1
                dados = tar_entrada.extractfile(membro).read()
                relativo = "/".join(higienizador.nome_de_arquivo(p) for p in partes[2:])
                if relativo != "/".join(partes[2:]):
                    est["nomes_de_arquivo_alterados"] += 1
                usados = nomes_usados.setdefault(code_state, set())
                base, k = relativo, 2
                while relativo in usados:
                    relativo = f"{Path(base).stem}_{k}{Path(base).suffix}"
                    k += 1
                usados.add(relativo)

                publicado, n = higienizador.arquivo(dados, partes[-1])
                if publicado is None:
                    est["omitidos_binarios"] += 1
                    continue
                extensao = Path(partes[-1]).suffix.lower()
                linguagens[LINGUAGENS.get(extensao, extensao.lstrip(".") or "(sem extensão)")] += 1
                if n:
                    est["arquivos_alterados"] += 1
                    est["trechos_removidos"] += n
                est["arquivos_publicados"] += 1
                est["bytes_publicados"] += len(publicado)
                saida.addfile(_info(f"{code_state}/{relativo}", tarfile.REGTYPE, mtime, len(publicado)),
                              io.BytesIO(publicado))
                if est["arquivos"] % 100_000 == 0:
                    print(f"  [{ano}] {est['arquivos']:>9,} arquivos")
    except BaseException as exc:
        saida.abortar(exc)
        raise
    pacote = saida.fechar()

    est["submissoes_sem_arquivo"] = sum(
        1 for pasta, r in pastas.items() if r is not None and pasta not in com_arquivo)
    ids_com_pasta = {p.rsplit("_", 1)[-1] for p, r in pastas.items() if r is not None}
    est["submissoes_do_ano_sem_pasta"] = sum(1 for s in indice if s not in ids_com_pasta)
    est["bytes_zst"] = pacote.stat().st_size
    return {**dict(est), "linguagens": dict(linguagens.most_common())}


def _escrever_revisao(ano: str, higienizador: HigienizadorCodigo) -> Path:
    config.DIR_REVISAO.mkdir(parents=True, exist_ok=True)
    caminho = config.DIR_REVISAO / f"revisao_codigo_{ano}.txt"
    por_regra: dict[str, Counter] = {}
    for (regra, trecho), n in higienizador.revisao.items():
        por_regra.setdefault(regra, Counter())[trecho] += n
    linhas = [f"# Trechos removidos do código-fonte de {ano} (NÃO PUBLICAR: contém os originais)", "",
              "Revise as ocorrências e os padrões de autoria e identificação antes da publicação.", ""]
    for regra, contagem in sorted(por_regra.items()):
        linhas.append(f"## {regra}: {sum(contagem.values())} ocorrências, {len(contagem)} trechos distintos")
        linhas += [f"  {n:>6}  {trecho[:120]!r}" for trecho, n in contagem.most_common(300)]
        linhas.append("")
    caminho.write_text("\n".join(linhas), encoding="utf-8")
    return caminho


def gerar_codigo(
    anos: list[str] | None = None,
    origem: Path = config.DIR_CODIGO_BRUTO,
    destino: Path = config.DIR_CODESTATES,
    relatorio: Path = config.ARQ_RELATORIO,
    nivel: int = config.NIVEL_ZSTD,
) -> dict:
    disponiveis = sorted(p.name.split(".")[0] for p in origem.glob("*.tar.zst"))
    anos = sorted(anos) if anos else disponiveis
    faltando = set(anos) - set(disponiveis)
    if faltando:
        raise SystemExit(f"Sem arquivo em {origem} para: {', '.join(sorted(faltando))}")

    # Os EventIDs dependem da ordem de TODAS as submissões, então o relatório é
    # lido inteiro mesmo quando só um ano vai ser processado.
    print(f"[1/2] Leitura de {relatorio.name}")
    envios = bruto.carregar_relatorio(relatorio)
    cpfs = {e.cpf for e in envios} - {""}
    print(f"  {len(envios):,} submissões")

    caminho_est = config.DIR_PROCESSAMENTO / "estatisticas_codigo.json"
    print("[2/2] Arquivos")
    for ano in anos:
        indice = {
            e.id_moodle: (e.atividade, e.usuario_moodle, e.event_id,
                          bruto.epoch_local(e.data) - config.FUSO_SEGUNDOS)
            for e in envios if e.data[:4] == ano
        }
        higienizador = HigienizadorCodigo(cpfs)
        est = processar_ano(ano, origem / f"{ano}.tar.zst", destino, indice, higienizador, nivel)
        revisao = _escrever_revisao(ano, higienizador)
        # Relê do disco a cada ano: dá para rodar anos diferentes em paralelo
        # (`--anos 2023` num terminal, `--anos 2025` em outro) sem um apagar o outro.
        estatisticas = json.loads(caminho_est.read_text(encoding="utf-8")) if caminho_est.exists() else {}
        estatisticas[ano] = est
        caminho_est.write_text(json.dumps(estatisticas, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                               encoding="utf-8")
        print(f"  [{ano}] {est.get('pastas', 0):,} pastas, {est.get('arquivos_publicados', 0):,} arquivos "
              f"publicados, {est.get('arquivos_alterados', 0):,} com dados pessoais removidos, "
              f"{est.get('omitidos_binarios', 0):,} binários omitidos -> {revisao.name}")
        problemas = {k: v for k, v in est.items()
                     if k.startswith(("pasta_", "fora_", "submissoes_do_ano_sem")) and v}
        if problemas:
            print(f"  [{ano}] ATENÇÃO: {problemas}")
    return {}


# Auditoria do que vai ser publicado
def verificar_codigo(
    destino: Path = config.DIR_CODESTATES,
    anos: list[str] | None = None,
    relatorio: Path = config.ARQ_RELATORIO,
) -> int:
    """Reabre cada pacote <ano>.tar.zst e procura o que não pode estar lá.

    Confere autoria, CPF, e-mail e se as pastas são exatamente os
    CodeStateIDs daquele ano na MainTable: nem pasta sobrando, nem faltando.
    """
    arquivos = sorted(
        p for p in destino.glob("*.tar.zst") if not anos or p.name[:4] in anos
    )
    if not arquivos:
        print(f"Nada para auditar em {destino}.")
        return 1

    cpfs: set[str] = set()
    if relatorio.exists():
        print(f"  lendo CPFs de {relatorio.name} (leva alguns segundos)...", flush=True)
        for l in bruto.ler_tsv(relatorio):
            cpfs.add(l["matricula"].strip())
    else:
        print(f"  AVISO: {relatorio.name} ausente; busca por CPF do cadastro pulada.")

    fiscal = HigienizadorCodigo(cpfs)
    esperados: dict[str, set[str]] = defaultdict(set)
    main = config.DIR_DATASET / "MainTable.csv.gz"
    with gzip.open(main, "rt", encoding="utf-8", newline="") as f:
        for l in csv.DictReader(f):
            esperados[l["CodeStateID"][:4]].add(l["CodeStateID"])

    erros: list[str] = []
    vistos_por_ano: dict[str, set[str]] = defaultdict(set)
    for caminho in arquivos:
        ano = caminho.name[:4]
        n_arquivos = 0
        vistos = vistos_por_ano[ano]
        with abrir_zstd_leitura(caminho) as f, tarfile.open(fileobj=f, mode="r|") as tar:
            for membro in tar:
                tar.members.clear()
                nome = membro.name.strip("/")
                partes = nome.split("/")
                local = f"{caminho.name}:{nome[:90]}"
                if partes[0] != ano or not RE_CAMINHO_PUBLICO.match(nome):
                    erros.append(f"{local}: caminho fora do padrão <ano>/<EventID>/<arquivo>")
                    continue
                if membro.uname or membro.gname:
                    erros.append(f"{local}: cabeçalho tar com usuário do sistema")
                if len(partes) >= 2:
                    vistos.add(f"{partes[0]}/{partes[1]}")
                if not membro.isfile():
                    continue
                n_arquivos += 1
                dados = tar.extractfile(membro).read()
                if b"\x00" in dados[:8192]:
                    erros.append(f"{local}: arquivo binário publicado")
                    continue
                texto = "/".join(partes[2:]) + "\n" + dados.decode("utf-8", errors="replace")
                if RE_EMAIL_CODIGO.search(texto):
                    erros.append(f"{local}: e-mail")
                if any(d in cpfs for d in RE_ONZE.findall(texto)):
                    erros.append(f"{local}: CPF do cadastro")
                if RE_CPF_FORMATADO.search(texto):
                    erros.append(f"{local}: CPF formatado")
                if fiscal.texto(texto, Path(nome).suffix.lower())[1]:
                    erros.append(f"{local}: autoria ou identificação sem marcador")
        print(f"  {caminho.name}: {n_arquivos:,} arquivos auditados "
              f"({caminho.stat().st_size / 1e6:.1f} MB)")

    for ano, vistos in sorted(vistos_por_ano.items()):
        faltam = esperados[ano] - vistos
        sobram = vistos - esperados[ano]
        if faltam or sobram:
            erros.append(f"{ano}: {len(faltam)} CodeStates da MainTable sem pasta, "
                         f"{len(sobram)} pastas sem linha na MainTable")
        print(f"  {ano}: {len(vistos):,} CodeStates = linhas do ano na MainTable")

    if erros:
        for e in erros[:40]:
            print(f"  ERRO   {e}")
        if len(erros) > 40:
            print(f"  ERRO   … e mais {len(erros) - 40}")
        print(f"\nREPROVADO: {len(erros)} problema(s) em {destino}.")
        return 1
    print(f"\nAPROVADO: padrões de autoria e identificação verificados; pastas = CodeStateIDs da MainTable.")
    return 0
