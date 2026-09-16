"""Pipeline: exportação bruta do Moodle -> dataset público pseudonimizado.

Entrada (fica fora do Git, contém dado pessoal):
    relatorio_com_notas.tsv   nome_do_curso, id_da_atividade_vpl, nome_da_atividade,
                              id_do_usuario, matricula (CPF), nome_do_aluno,
                              id_da_submissao, data_do_envio, nota
    mdl_vpl_submissions.tsv   opcional; só é usado para descobrir quem avaliou
    entrada/docentes.csv      opcional; mapeia curso -> docente responsável

Saída (versionável):
    dados_publicos/submissoes/submissoes_<ano>.csv.gz   uma linha por submissão
    dados_publicos/dim_*.csv                            dimensões agregadas
    dados_publicos/esquema.json, RESUMO.md
    segredo/revisao_texto.txt   relatorio de revisao (NAO publicavel)

O arquivo é lido em duas passadas. A primeira monta o cadastro de nomes (que a
higienização de texto precisa ter completo antes de limpar qualquer enunciado) e
a ordem cronológica das tentativas de cada aluno em cada questão. A segunda
escreve as linhas. Duas passadas custam alguns segundos a mais e evitam manter
1,4 milhão de registros em memória.
"""

from __future__ import annotations

import calendar
import csv
import gzip
import json
import sys
from array import array
from bisect import bisect_left
from collections import defaultdict
from pathlib import Path

from . import config, cursos
from .chaves import Pseudonimizador, carregar_ou_criar_chave
from .texto import Higienizador

csv.field_size_limit(10_000_000)

COLUNAS_SUBMISSAO = [
    "id_submissao",
    "id_aluno",
    "id_atividade",
    "id_turma",
    "id_avaliador",
    "data_envio",
    "ano",
    "nota",
    "nota_normalizada",
    "tentativa",
]


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def _epoch(data: str) -> int:
    """'2026-08-24 15:22:44' -> segundos desde a época (UTC). 0 se inválido."""
    try:
        return calendar.timegm(
            (int(data[0:4]), int(data[5:7]), int(data[8:10]),
             int(data[11:13]), int(data[14:16]), int(data[17:19]), 0, 0, 0)
        )
    except (ValueError, IndexError):
        return 0


def _formatar_data(data: str) -> str:
    """Aplica config.PRECISAO_DATA e devolve ISO 8601."""
    if not data or len(data) < 10:
        return ""
    if config.PRECISAO_DATA == "dia":
        return data[:10]
    if config.PRECISAO_DATA == "hora":
        return f"{data[:10]}T{data[11:13]}:00:00Z"
    return f"{data[:10]}T{data[11:19]}Z"


def _nota(valor: str) -> float | None:
    if not valor or valor.strip().upper() == "NULL":
        return None
    try:
        return float(valor)
    except ValueError:
        return None


def _abrir_tsv(caminho: Path):
    # newline='' deixa o módulo csv lidar com o CRLF do dump do Moodle.
    return open(caminho, "r", encoding="utf-8", newline="")


# --------------------------------------------------------------------------
# Insumos opcionais
# --------------------------------------------------------------------------
def _carregar_docentes(caminho: Path) -> dict[str, str]:
    """Lê entrada/docentes.csv (colunas: curso, professor) -> {curso: nome}."""
    if not caminho.exists():
        return {}
    mapa: dict[str, str] = {}
    with open(caminho, "r", encoding="utf-8", newline="") as f:
        for linha in csv.DictReader(f):
            curso = (linha.get("curso") or "").strip()
            professor = (linha.get("professor") or "").strip()
            if curso and professor:
                mapa[curso] = professor
    return mapa


def _carregar_avaliadores(caminho: Path) -> dict[str, str]:
    """{id_submissao: id_moodle_do_avaliador} apenas para correções manuais.

    A esmagadora maioria das submissões é corrigida pelo próprio VPL e tem
    grader = 0; guardar só os avaliadores reais mantém o dicionário pequeno.
    """
    if not caminho.exists():
        return {}
    mapa: dict[str, str] = {}
    with _abrir_tsv(caminho) as f:
        for linha in csv.DictReader(f, delimiter="\t"):
            grader = (linha.get("grader") or "").strip()
            if grader and grader not in {"0", "NULL"}:
                mapa[linha["id"].strip()] = grader
    return mapa


# --------------------------------------------------------------------------
# Passada 1 — cadastro, ordem cronológica e agregados
# --------------------------------------------------------------------------
class Varredura:
    def __init__(self) -> None:
        self.alunos: dict[str, dict[str, str]] = {}          # cpf -> {nome, id_moodle}
        self.atividades: dict[str, dict] = {}                # id_atv -> info
        self.ordem: dict[tuple[str, str], array] = defaultdict(lambda: array("q"))
        self.turmas: dict[str, dict] = {}
        self.total = 0
        self.sem_data = 0

    def processar(self, linha: dict[str, str]) -> None:
        self.total += 1
        cpf = (linha.get("matricula") or "").strip()
        id_atv = (linha.get("id_da_atividade_vpl") or "").strip()
        curso = (linha.get("nome_do_curso") or "").strip()
        data = (linha.get("data_do_envio") or "").strip()
        nota = _nota(linha.get("nota", ""))

        if cpf:
            cadastro = self.alunos.setdefault(cpf, {"nome": "", "id_moodle": ""})
            cadastro["nome"] = cadastro["nome"] or (linha.get("nome_do_aluno") or "").strip()
            cadastro["id_moodle"] = cadastro["id_moodle"] or (linha.get("id_do_usuario") or "").strip()

        # As turmas são indexadas pela string crua do curso. A chave pública
        # (`id_turma`) só é montada depois da higienização, em `resolver_ids`.
        turma = self.turmas.get(curso)
        if turma is None:
            info_turma = cursos.analisar(curso)
            turma = self.turmas[curso] = {
                **info_turma,
                "nome_disciplina_bruto": info_turma["nome_disciplina"],
                "id_turma": "",
                "curso_bruto": curso,
                "alunos": set(),
                "atividades": set(),
                "n_submissoes": 0,
                "primeira": "",
                "ultima": "",
            }
        turma["alunos"].add(cpf)
        turma["atividades"].add(id_atv)
        turma["n_submissoes"] += 1
        if data:
            if not turma["primeira"] or data < turma["primeira"]:
                turma["primeira"] = data
            if data > turma["ultima"]:
                turma["ultima"] = data

        atividade = self.atividades.get(id_atv)
        if atividade is None:
            atividade = self.atividades[id_atv] = {
                "descricao_bruta": (linha.get("nome_da_atividade") or "").strip(),
                "curso_bruto": curso,
                "id_turma": "",
                "alunos": set(),
                "n_submissoes": 0,
                "n_avaliadas": 0,
                "soma_nota": 0.0,
                "nota_maxima": 0.0,
            }
        atividade["alunos"].add(cpf)
        atividade["n_submissoes"] += 1
        if nota is not None:
            atividade["n_avaliadas"] += 1
            atividade["soma_nota"] += nota
            atividade["nota_maxima"] = max(atividade["nota_maxima"], nota)

        if not data:
            self.sem_data += 1
            return
        # epoch<<32 | id : chave de ordenação única e crescente no tempo.
        try:
            id_sub = int((linha.get("id_da_submissao") or "0").strip())
        except ValueError:
            id_sub = 0
        self.ordem[(cpf, id_atv)].append((_epoch(data) << 32) | (id_sub & 0xFFFFFFFF))

    def finalizar(self) -> None:
        for chaves in self.ordem.values():
            chaves_ordenadas = sorted(chaves)
            del chaves[:]
            chaves.extend(chaves_ordenadas)

    def resolver_ids_de_turma(self, higienizador: Higienizador) -> None:
        """Higieniza o nome de cada curso e só então monta a chave da turma.

        A ordem importa: a chave de um curso sem oferta formal é um slug do
        próprio nome, então montá-la antes da limpeza publicaria no
        identificador o nome que a limpeza acabou de tirar do rótulo.
        """
        usados: set[str] = set()
        for curso_bruto in sorted(self.turmas):
            turma = self.turmas[curso_bruto]
            turma["nome_disciplina"] = higienizador.limpar(
                turma["nome_disciplina_bruto"],
                origem=f"curso {curso_bruto}",
                rigoroso=True,
            )
            id_turma = cursos.montar_id(turma, turma["nome_disciplina"])
            if id_turma in usados:
                sufixo = 2
                while f"{id_turma}-{sufixo}" in usados:
                    sufixo += 1
                id_turma = f"{id_turma}-{sufixo}"
            usados.add(id_turma)
            turma["id_turma"] = id_turma

        for atividade in self.atividades.values():
            atividade["id_turma"] = self.turmas[atividade["curso_bruto"]]["id_turma"]


# --------------------------------------------------------------------------
# Execução
# --------------------------------------------------------------------------
def anonimizar(
    arquivo_bruto: Path = config.ARQ_BRUTO_PADRAO,
    destino: Path = config.DIR_PUBLICO,
    arquivo_moodle: Path = config.ARQ_SUBMISSOES_MOODLE,
    limite: int | None = None,
) -> dict:
    if not arquivo_bruto.exists():
        raise SystemExit(f"Arquivo bruto não encontrado: {arquivo_bruto}")

    print(f"[1/5] Insumos")
    pseudo = Pseudonimizador(carregar_ou_criar_chave())
    higienizador = Higienizador()

    docentes = _carregar_docentes(config.ARQ_DOCENTES)
    print(f"  docentes informados: {len(docentes)}")
    avaliadores = _carregar_avaliadores(arquivo_moodle)
    print(f"  submissões com avaliação manual: {len(avaliadores)}")
    n_manuais = higienizador.carregar_redacoes_manuais(config.DIR_ENTRADA / "redacoes_manuais.txt")
    print(f"  redações manuais configuradas: {n_manuais}")

    # ----------------------------------------------------------------------
    print(f"[2/5] Varredura de {arquivo_bruto.name}")
    varredura = Varredura()
    with _abrir_tsv(arquivo_bruto) as f:
        for i, linha in enumerate(csv.DictReader(f, delimiter="\t")):
            varredura.processar(linha)
            if limite and i + 1 >= limite:
                break
            if (i + 1) % 250_000 == 0:
                print(f"  {i + 1:>9,} linhas lidas")
    varredura.finalizar()
    print(f"  {varredura.total:,} submissões | {len(varredura.alunos):,} alunos | "
          f"{len(varredura.atividades):,} questões | {len(varredura.turmas)} turmas")

    # ----------------------------------------------------------------------
    print("[3/5] Pseudônimos e limpeza de texto")
    for cpf, dados in varredura.alunos.items():
        higienizador.registrar_pessoa(dados["nome"])
    for nome in docentes.values():
        higienizador.registrar_pessoa(nome)

    pseudo_aluno: dict[str, str] = {}
    for cpf, dados in varredura.alunos.items():
        p = pseudo.pseudonimo("aluno", cpf)
        pseudo_aluno[cpf] = p
        pseudo.registrar("aluno", p, cpf=cpf, nome=dados["nome"], id_moodle=dados["id_moodle"])

    # As chaves de turma dependem do texto já limpo: resolvê-las agora.
    varredura.resolver_ids_de_turma(higienizador)
    id_por_curso = {curso: t["id_turma"] for curso, t in varredura.turmas.items()}

    # Docente de cada turma (via entrada/docentes.csv) e avaliadores manuais.
    professor_da_turma: dict[str, str] = {}
    for curso_bruto, nome_docente in docentes.items():
        id_turma = id_por_curso.get(curso_bruto)
        if id_turma is None:
            print(f"  aviso: curso de docentes.csv não existe no dataset: {curso_bruto!r}")
            continue
        p = pseudo.pseudonimo("professor", f"nome:{nome_docente}")
        professor_da_turma[id_turma] = p
        pseudo.registrar("professor", p, nome=nome_docente, curso=curso_bruto)

    pseudo_avaliador: dict[str, str] = {}
    for id_moodle in set(avaliadores.values()):
        p = pseudo.pseudonimo("professor", f"moodle:{id_moodle}")
        pseudo_avaliador[id_moodle] = p
        pseudo.registrar("professor", p, id_moodle=id_moodle)

    for id_atv, atividade in varredura.atividades.items():
        atividade["descricao"] = higienizador.limpar(
            atividade["descricao_bruta"], origem=f"atividade {id_atv}"
        )
    for turma in varredura.turmas.values():
        turma["id_professor"] = professor_da_turma.get(turma["id_turma"], "")
    print(f"  trechos removidos do texto: {sum(higienizador.removidos.values())}")
    print(f"  possíveis nomes a revisar à mão: {len(higienizador.suspeitas)}")

    # ----------------------------------------------------------------------
    print("[4/5] Escrita das submissões")
    destino.mkdir(parents=True, exist_ok=True)
    dir_submissoes = destino / "submissoes"
    dir_submissoes.mkdir(exist_ok=True)

    arquivos: dict[str, object] = {}
    escritores: dict[str, csv.DictWriter] = {}
    por_ano: dict[str, int] = defaultdict(int)
    resumo_aluno: dict[str, dict] = {}
    n_escritas = 0

    with _abrir_tsv(arquivo_bruto) as f:
        for i, linha in enumerate(csv.DictReader(f, delimiter="\t")):
            if limite and i >= limite:
                break
            cpf = (linha.get("matricula") or "").strip()
            id_atv = (linha.get("id_da_atividade_vpl") or "").strip()
            id_sub_bruto = (linha.get("id_da_submissao") or "").strip()
            data = (linha.get("data_do_envio") or "").strip()
            ano = data[:4] if data else "sem_data"

            info_turma = varredura.turmas[(linha.get("nome_do_curso") or "").strip()]
            id_turma = info_turma["id_turma"]
            id_aluno = pseudo_aluno.get(cpf, "")
            id_submissao = pseudo.pseudonimo("submissao", id_sub_bruto)
            if id_submissao:
                pseudo.registrar("submissao", id_submissao, id_original=id_sub_bruto)

            nota = _nota(linha.get("nota", ""))
            nota_max = varredura.atividades[id_atv]["nota_maxima"]
            normalizada = (
                round(min(nota / nota_max, 1.0), 4)
                if nota is not None and nota_max > 0
                else ""
            )

            if data:
                try:
                    id_num = int(id_sub_bruto or 0)
                except ValueError:
                    id_num = 0
                chave = (_epoch(data) << 32) | (id_num & 0xFFFFFFFF)
                tentativa = bisect_left(varredura.ordem[(cpf, id_atv)], chave) + 1
            else:
                tentativa = ""

            id_avaliador = pseudo_avaliador.get(avaliadores.get(id_sub_bruto, ""), "")

            if ano not in escritores:
                caminho = dir_submissoes / f"submissoes_{ano}.csv.gz"
                arquivos[ano] = gzip.open(caminho, "wt", encoding="utf-8", newline="")
                escritores[ano] = csv.DictWriter(arquivos[ano], fieldnames=COLUNAS_SUBMISSAO)
                escritores[ano].writeheader()

            escritores[ano].writerow({
                "id_submissao": id_submissao,
                "id_aluno": id_aluno,
                "id_atividade": id_atv,
                "id_turma": id_turma,
                "id_avaliador": id_avaliador,
                "data_envio": _formatar_data(data),
                "ano": ano,
                "nota": "" if nota is None else f"{nota:g}",
                "nota_normalizada": normalizada,
                "tentativa": tentativa,
            })
            por_ano[ano] += 1
            n_escritas += 1

            r = resumo_aluno.setdefault(
                id_aluno, {"turmas": set(), "atividades": set(), "n": 0,
                           "primeiro": "", "ultimo": ""}
            )
            r["turmas"].add(id_turma)
            r["atividades"].add(id_atv)
            r["n"] += 1
            semestre = info_turma["semestre"]
            if semestre:
                if not r["primeiro"] or semestre < r["primeiro"]:
                    r["primeiro"] = semestre
                if semestre > r["ultimo"]:
                    r["ultimo"] = semestre

            if n_escritas % 250_000 == 0:
                print(f"  {n_escritas:>9,} linhas escritas")

    for arquivo in arquivos.values():
        arquivo.close()
    print(f"  {n_escritas:,} submissões em {len(por_ano)} arquivos por ano")

    # ----------------------------------------------------------------------
    print("[5/5] Dimensões, esquema e relatórios")
    _escrever_dimensoes(destino, varredura, resumo_aluno, pseudo, professor_da_turma,
                        pseudo_avaliador, avaliadores)
    # O relatorio nomeia exatamente os trechos removidos: publica-lo devolveria
    # ao repositorio os nomes que a limpeza acabou de tirar. Vai para segredo/.
    config.DIR_SEGREDO.mkdir(parents=True, exist_ok=True)
    (config.DIR_SEGREDO / "revisao_texto.txt").write_text(
        higienizador.relatorio(), encoding="utf-8"
    )

    estatisticas = {
        "submissoes": n_escritas,
        "alunos": len(varredura.alunos),
        "atividades": len(varredura.atividades),
        "turmas": len(varredura.turmas),
        "professores": len(pseudo.correspondencias.get("professor", {})),
        "anos": dict(sorted(por_ano.items())),
        "sem_data": varredura.sem_data,
        "texto_removido": sum(higienizador.removidos.values()),
        "texto_a_revisar": len(higienizador.suspeitas),
    }
    _escrever_esquema(destino, estatisticas)
    _escrever_resumo(destino, estatisticas, varredura)

    gerados = pseudo.gravar_tabelas()
    print(f"  tabelas de reidentificação em {config.DIR_SEGREDO} ({len(gerados)} arquivos)")
    return estatisticas


# --------------------------------------------------------------------------
# Dimensões
# --------------------------------------------------------------------------
def _csv(caminho: Path, colunas: list[str], linhas) -> None:
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=colunas)
        escritor.writeheader()
        escritor.writerows(linhas)


def _escrever_dimensoes(destino, varredura, resumo_aluno, pseudo, professor_da_turma,
                        pseudo_avaliador, avaliadores) -> None:
    # --- turmas ---
    linhas_turma = []
    for t in sorted(varredura.turmas.values(), key=lambda t: t["id_turma"]):
        linhas_turma.append({
            "id_turma": t["id_turma"],
            "codigo_disciplina": t["codigo_disciplina"],
            "nome_disciplina": t["nome_disciplina"],
            "turma": t["turma"],
            "semestre": t["semestre"],
            "ano_letivo": t["ano_letivo"],
            "tipo_curso": t["tipo_curso"],
            "id_professor": t["id_professor"],
            "n_alunos": len(t["alunos"]),
            "n_atividades": len(t["atividades"]),
            "n_submissoes": t["n_submissoes"],
            "primeira_submissao": t["primeira"][:10],
            "ultima_submissao": t["ultima"][:10],
        })
    _csv(destino / "dim_turma.csv", list(linhas_turma[0]) if linhas_turma else
         ["id_turma"], linhas_turma)

    # --- disciplinas ---
    disciplinas: dict[tuple[str, str], dict] = {}
    for t in varredura.turmas.values():
        chave = (t["codigo_disciplina"], t["nome_disciplina"])
        d = disciplinas.setdefault(chave, {"n_turmas": 0, "n_submissoes": 0,
                                           "alunos": set(), "atividades": set()})
        d["n_turmas"] += 1
        d["n_submissoes"] += t["n_submissoes"]
        d["alunos"] |= t["alunos"]
        d["atividades"] |= t["atividades"]
    _csv(
        destino / "dim_disciplina.csv",
        ["codigo_disciplina", "nome_disciplina", "n_turmas", "n_alunos",
         "n_atividades", "n_submissoes"],
        [
            {"codigo_disciplina": cod, "nome_disciplina": nome,
             "n_turmas": d["n_turmas"], "n_alunos": len(d["alunos"]),
             "n_atividades": len(d["atividades"]), "n_submissoes": d["n_submissoes"]}
            for (cod, nome), d in sorted(disciplinas.items())
        ],
    )

    # --- atividades ---
    _csv(
        destino / "dim_atividade.csv",
        ["id_atividade", "id_turma", "descricao", "n_alunos", "n_submissoes",
         "n_avaliadas", "nota_media", "nota_maxima"],
        [
            {"id_atividade": id_atv,
             "id_turma": a["id_turma"],
             "descricao": a["descricao"],
             "n_alunos": len(a["alunos"]),
             "n_submissoes": a["n_submissoes"],
             "n_avaliadas": a["n_avaliadas"],
             "nota_media": round(a["soma_nota"] / a["n_avaliadas"], 4) if a["n_avaliadas"] else "",
             "nota_maxima": f"{a['nota_maxima']:g}"}
            for id_atv, a in sorted(varredura.atividades.items(), key=lambda x: x[0])
        ],
    )

    # --- alunos (só contagens: nada que descreva a pessoa) ---
    _csv(
        destino / "dim_aluno.csv",
        ["id_aluno", "n_turmas", "n_atividades", "n_submissoes",
         "primeiro_semestre", "ultimo_semestre"],
        [
            {"id_aluno": id_aluno,
             "n_turmas": len(r["turmas"]),
             "n_atividades": len(r["atividades"]),
             "n_submissoes": r["n"],
             "primeiro_semestre": r["primeiro"],
             "ultimo_semestre": r["ultimo"]}
            for id_aluno, r in sorted(resumo_aluno.items()) if id_aluno
        ],
    )

    # --- professores ---
    turmas_por_professor: dict[str, int] = defaultdict(int)
    for p in professor_da_turma.values():
        turmas_por_professor[p] += 1
    avaliacoes_por_professor: dict[str, int] = defaultdict(int)
    for id_moodle in avaliadores.values():
        avaliacoes_por_professor[pseudo_avaliador.get(id_moodle, "")] += 1
    todos = (set(turmas_por_professor) | set(avaliacoes_por_professor)) - {""}
    _csv(
        destino / "dim_professor.csv",
        ["id_professor", "n_turmas", "n_submissoes_avaliadas"],
        [
            {"id_professor": p,
             "n_turmas": turmas_por_professor.get(p, 0),
             "n_submissoes_avaliadas": avaliacoes_por_professor.get(p, 0)}
            for p in sorted(todos) if p
        ],
    )


# --------------------------------------------------------------------------
# Documentação gerada
# --------------------------------------------------------------------------
def _escrever_esquema(destino: Path, estatisticas: dict) -> None:
    esquema = {
        "nome": "Submissões VPL/Moodle — dataset pseudonimizado",
        "versao_do_pipeline": 1,
        "precisao_temporal": config.PRECISAO_DATA,
        "estatisticas": estatisticas,
        "tabelas": {
            "submissoes/submissoes_<ano>.csv.gz": {
                "grao": "uma linha por submissão",
                "colunas": {
                    "id_submissao": "pseudônimo (SUB-…) da submissão",
                    "id_aluno": "pseudônimo (ALU-…) estável entre disciplinas e anos",
                    "id_atividade": "id real da questão no VPL (público)",
                    "id_turma": "chave da oferta; junta com dim_turma",
                    "id_avaliador": "pseudônimo (PRF-…) de quem corrigiu à mão; vazio se correção automática",
                    "data_envio": "ISO 8601 UTC",
                    "ano": "ano do envio, igual ao da partição",
                    "nota": "nota bruta atribuída pelo VPL; vazio = não avaliada",
                    "nota_normalizada": "nota / maior nota observada na questão, entre 0 e 1",
                    "tentativa": "ordem cronológica da submissão do aluno naquela questão (1 = primeira)",
                },
            },
            "dim_turma.csv": {"grao": "uma linha por oferta (disciplina + turma + semestre)"},
            "dim_disciplina.csv": {"grao": "uma linha por disciplina"},
            "dim_atividade.csv": {"grao": "uma linha por questão do VPL"},
            "dim_aluno.csv": {"grao": "uma linha por aluno pseudonimizado"},
            "dim_professor.csv": {"grao": "uma linha por docente pseudonimizado"},
        },
        "removido_da_origem": sorted(config.CAMPOS_DESCARTADOS),
        "pseudonimizado": {
            "metodo": "HMAC-SHA256 com chave secreta de 256 bits mantida fora do repositório",
            "dominios": config.PSEUDONIMOS,
        },
    }
    (destino / "esquema.json").write_text(
        json.dumps(esquema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _escrever_resumo(destino: Path, e: dict, varredura) -> None:
    pequenas = [
        (t["id_turma"], len(t["alunos"]))
        for t in varredura.turmas.values()
        if 0 < len(t["alunos"]) < config.K_ANONIMATO_MINIMO
    ]
    linhas = [
        "# Resumo do dataset público",
        "",
        "Gerado por `python -m anonimizacao anonimizar`. Não editar à mão.",
        "",
        "| Métrica | Valor |",
        "| --- | ---: |",
        f"| Submissões | {e['submissoes']:,} |",
        f"| Alunos (pseudonimizados) | {e['alunos']:,} |",
        f"| Docentes (pseudonimizados) | {e['professores']:,} |",
        f"| Questões | {e['atividades']:,} |",
        f"| Turmas | {e['turmas']:,} |",
        f"| Submissões sem data | {e['sem_data']:,} |",
        "",
        "## Submissões por ano",
        "",
        "| Ano | Submissões |",
        "| --- | ---: |",
    ]
    linhas += [f"| {ano} | {n:,} |" for ano, n in e["anos"].items()]
    linhas += [
        "",
        "## Higienização de texto livre",
        "",
        f"- Trechos removidos automaticamente: {e['texto_removido']}",
        f"- Trechos aguardando revisão humana: {e['texto_a_revisar']} "
        f"(ver `segredo/revisao_texto.txt`, fora do repositorio)",
        "",
        "## Turmas com poucos alunos",
        "",
        f"Turmas com menos de {config.K_ANONIMATO_MINIMO} alunos são mais fáceis de "
        "reidentificar por quem conhece a oferta. Avalie se vale publicá-las.",
        "",
    ]
    if pequenas:
        linhas += ["| Turma | Alunos |", "| --- | ---: |"]
        linhas += [f"| {t} | {n} |" for t, n in sorted(pequenas, key=lambda x: x[1])]
    else:
        linhas.append("Nenhuma.")
    (destino / "RESUMO.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover
    sys.exit(anonimizar())
