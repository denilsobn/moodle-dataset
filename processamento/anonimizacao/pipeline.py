"""Gera as tabelas do dataset no formato ProgSnap2 a partir da exportação do Moodle.

Entrada (fora do Git, contém dado pessoal):
    relatorio_com_notas.tsv   curso, questão, usuário, CPF, nome, submissão, data, nota
    mdl_vpl_submissions.tsv   só a coluna `grader` (quem deu a nota)

Saída (dataset/):
    DatasetMetadata.csv             propriedades do dataset (exigido pelo ProgSnap2)
    MainTable.csv.gz                uma linha por submissão (evento Submit)
    LinkTables/Subject.csv          uma linha por pessoa
    LinkTables/Problem.csv          uma linha por questão do VPL
    LinkTables/CourseSection.csv    uma linha por turma

e, na raiz do repositório, as mesmas submissões em JSON (ver visoes_json.py):
    json/<ano>/{jsonl,achatados,agregados}/

O que não sai em nenhuma forma: nome, CPF, id de usuário e id de submissão do
Moodle, identidade de quem corrigiu.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import bruto, config, cursos
from .texto import Higienizador
from .visoes_json import escrever_json
from .notas import carregar_configuracoes, normalizar

COLUNAS_MAIN = [
    "EventID", "Order", "SubjectID", "ToolInstances", "EventType", "CodeStateID",
    "ServerTimestamp", "ServerTimezone", "CourseSectionID", "ProblemID", "Attempt",
    "Score", "X-Grade", "X-ManualGrade",
]


def _real(valor: float) -> str:
    """Real do ProgSnap2 sem zeros à toa: 1, 0.5, 0.3333."""
    return f"{round(valor, 4):g}"


def _csv(caminho: Path, colunas: list[str], linhas) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(colunas)
        escritor.writerows(linhas)


def resolver_turmas(envios, higienizador: Higienizador) -> dict[str, dict]:
    """curso bruto -> dados públicos da turma, com a chave CourseSectionID.

    O nome é limpo antes de virar chave: a chave de um espaço sem oferta formal
    é derivada do próprio nome e republicaria um nome de pessoa que a limpeza
    tivesse tirado do rótulo. Turmas com menos de K_MINIMO_TURMA pessoas são
    agregadas em uma só (OUTRAS).
    """
    turmas: dict[str, dict] = {}
    for e in envios:
        t = turmas.get(e.curso)
        if t is None:
            t = turmas[e.curso] = {**cursos.analisar(e.curso), "pessoas": set()}
        t["pessoas"].add(e.subject_id)

    usados: set[str] = set()
    for curso in sorted(turmas):
        t = turmas[curso]
        t["nome_limpo"] = higienizador.limpar(
            t["nome_disciplina"], origem=f"curso {curso}"
        )
        t["agregada"] = False
        if t["tipo_curso"] == "desconhecido":
            t["id"] = ""          # curso removido do Moodle: turma desconhecida
            continue
        if len(t["pessoas"]) < config.K_MINIMO_TURMA:
            t["id"] = config.TURMA_AGREGADA
            t["agregada"] = True
            continue
        chave = cursos.montar_id(t, t["nome_limpo"])
        if chave in usados:
            k = 2
            while f"{chave}-{k}" in usados:
                k += 1
            chave = f"{chave}-{k}"
        usados.add(chave)
        t["id"] = chave
    return turmas


def gerar_tabelas(
    destino: Path = config.DIR_DATASET,
    relatorio: Path = config.ARQ_RELATORIO,
    moodle: Path = config.ARQ_SUBMISSOES_MOODLE,
    limite: int | None = None,
    destino_json: Path = config.DIR_JSON,
    atividades: Path = config.ARQ_ATIVIDADES_MOODLE,
) -> dict:
    if not relatorio.exists():
        raise SystemExit(f"Arquivo bruto não encontrado: {relatorio}")

    configuracoes = carregar_configuracoes(atividades)
    maximas = {k: v if v > 0 else None for k, v in configuracoes.items()}

    print(f"[1/5] Leitura de {relatorio.name}")
    envios = bruto.carregar_relatorio(relatorio, limite)
    manuais, avaliadores = bruto.carregar_avaliacoes(moodle)
    print(f"  {len(envios):,} submissões | {len(manuais):,} corrigidas à mão")

    higienizador = Higienizador()
    higienizador.carregar_redacoes_manuais(config.DIR_ENTRADA / "redacoes_manuais.txt")

    print("[2/5] Turmas e questões")
    turmas = resolver_turmas(envios, higienizador)
    questoes: dict[str, dict] = {}
    for e in envios:
        q = questoes.setdefault(e.atividade, {
            "titulo": e.titulo, "nota_max": maximas.get(e.atividade),
            "nota_max_observada": None,
        })
        n = bruto.nota(e.nota)
        if n is not None and (q["nota_max_observada"] is None or n > q["nota_max_observada"]):
            q["nota_max_observada"] = n
    for id_q, q in questoes.items():
        q['fonte_maxima'] = ('atividade-ausente' if id_q not in configuracoes else
                             'sem-avaliacao' if configuracoes[id_q] == 0 else
                             'escala-nao-numerica' if configuracoes[id_q] < 0 else 'configurada')
        q["titulo_limpo"] = higienizador.limpar(q["titulo"], origem=f"questão {id_q}")
    print(f"  {len(questoes):,} questões | "
          f"{sum(1 for t in turmas.values() if t['agregada'])} turmas agregadas em "
          f"{config.TURMA_AGREGADA}")

    print("[3/5] MainTable.csv.gz")
    destino.mkdir(parents=True, exist_ok=True)
    est: Counter = Counter()
    por_ano: dict[str, dict] = defaultdict(lambda: {"submissoes": 0, "pessoas": set(), "questoes": set()})
    usuarios_do_subject: dict[int, set[str]] = defaultdict(set)
    with bruto.gz_texto(destino / "MainTable.csv.gz") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(COLUNAS_MAIN)
        for e in envios:
            ano = e.data[:4]
            n = bruto.nota(e.nota)
            q = questoes[e.atividade]
            normalizada = normalizar(n, q["nota_max"])
            score = _real(normalizada) if normalizada is not None else ""
            if n is not None:
                if q["nota_max"] is None:
                    est["notas_sem_divisor"] += 1
                elif normalizada is None:
                    est["notas_fora_da_escala"] += 1
            manual = e.id_moodle in manuais
            turma = turmas[e.curso]
            escritor.writerow([
                e.event_id, e.event_id, e.subject_id, config.FERRAMENTA, "Submit",
                f"{ano}/{e.event_id}", e.data.replace(" ", "T"), config.FUSO,
                turma["id"], e.atividade, e.attempt, score,
                "" if n is None else f"{n:g}", "true" if manual else "false",
            ])
            usuarios_do_subject[e.subject_id].add(e.usuario_moodle)
            a = por_ano[ano]
            a["submissoes"] += 1
            a["pessoas"].add(e.subject_id)
            a["questoes"].add(e.atividade)
            est["submissoes"] += 1
            if n is None:
                est["nao_avaliadas"] += 1
            elif manual:
                est["nota_manual"] += 1
            else:
                est["nota_automatica"] += 1
            if turma["agregada"]:
                est["submissoes_em_turma_agregada"] += 1
            if turma["id"] == "":
                est["submissoes_sem_turma"] += 1

    print("[4/5] LinkTables e DatasetMetadata")
    avaliador = {s: bool(u & avaliadores) for s, u in usuarios_do_subject.items()}
    _csv(destino / "LinkTables" / "Subject.csv", ["SubjectID", "X-IsGrader"],
         ([s, "true" if avaliador[s] else "false"] for s in sorted(avaliador)))
    _csv(destino / "LinkTables" / "Problem.csv",
         ["ProblemID", "X-Title", "X-MaxGrade", "X-ObservedMaxGrade", "X-MaxGradeSource",
          "X-ConfiguredGrade"],
         ([id_q, q["titulo_limpo"],
           "" if q['nota_max'] is None else f"{q['nota_max']:g}",
           "" if q['nota_max_observada'] is None else f"{q['nota_max_observada']:g}",
           q['fonte_maxima'],
           '' if id_q not in configuracoes else f'{configuracoes[id_q]:g}']
          for id_q, q in sorted(questoes.items(), key=lambda x: int(x[0]))))
    linhas_turma = {}
    for t in turmas.values():
        if t["id"] == "":
            continue
        if t["agregada"]:
            linhas_turma[t["id"]] = [t["id"], "", "", "", ""]
        else:
            linhas_turma[t["id"]] = [t["id"], t["codigo_disciplina"], t["nome_limpo"],
                                     t["turma"], t["semestre"]]
    _csv(destino / "LinkTables" / "CourseSection.csv",
         ["CourseSectionID", "X-CourseCode", "X-CourseName", "X-Section", "X-Term"],
         [linhas_turma[k] for k in sorted(linhas_turma)])
    _csv(destino / "DatasetMetadata.csv", ["Property", "Value"], [
        ["Version", config.VERSAO_PROGSNAP2],
        ["IsEventOrderingConsistent", "true"],
        ["EventOrderScope", "Global"],
        ["EventOrderScopeColumns", ""],
        ["CodeStateRepresentation", "Directory"],
        ["X-ScoreNormalization", "configurada"],
    ])

    print("[5/5] JSON (json/<ano>/)")
    resumo_json = escrever_json(envios, turmas, questoes, manuais, destino_json)

    config.DIR_REVISAO.mkdir(parents=True, exist_ok=True)
    (config.DIR_REVISAO / "revisao_texto.txt").write_text(higienizador.relatorio(), encoding="utf-8")

    estatisticas = {
        **dict(est),
        "pessoas": len(avaliador),
        "pessoas_que_corrigiram": sum(avaliador.values()),
        "submissoes_de_quem_corrigiu": sum(
            1 for e in envios if avaliador[e.subject_id]),
        "questoes": len(questoes),
        "normalizacao": "configurada",
        "questoes_sem_divisor": sum(q['nota_max'] is None for q in questoes.values()),
        "questoes_por_origem_maxima": dict(Counter(q['fonte_maxima'] for q in questoes.values())),
        "questoes_por_divisor": dict(Counter(
            'indisponivel' if q['nota_max'] is None else f"{q['nota_max']:g}"
            for q in questoes.values())),
        "turmas": sum(1 for t in turmas.values() if t["id"] and not t["agregada"]),
        "turmas_agregadas": sum(1 for t in turmas.values() if t["agregada"]),
        "trechos_removidos_do_texto": sum(higienizador.removidos.values()),
        "json": resumo_json,
        "anos": {ano: {"submissoes": a["submissoes"], "pessoas": len(a["pessoas"]),
                       "questoes": len(a["questoes"])}
                 for ano, a in sorted(por_ano.items())},
    }
    (config.DIR_PROCESSAMENTO / "estatisticas_tabelas.json").write_text(
        json.dumps(estatisticas, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return estatisticas


if __name__ == "__main__":  # pragma: no cover
    sys.exit(gerar_tabelas() and 0)
