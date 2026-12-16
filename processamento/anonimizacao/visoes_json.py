"""As mesmas submissões em JSON, na organização do script original (script_original.py).

Para cada ano (ano da data do envio):

    json/<ano>/jsonl/submissoes_<ano>.jsonl.gz        um envio por linha
    json/<ano>/achatados/turma_<ano>_<turma>.json.gz  lista dos envios da turma
    json/<ano>/agregados/turma_<ano>_<turma>.json.gz  questão -> estudante -> tentativas

É a organização que o script original gerava a partir do relatório bruto, com
três diferenças: a matrícula (que era o CPF) virou o `id_aluno` anônimo; o
arquivo é nomeado pela turma já anonimizada (o nome livre do curso chegou a
carregar nome de docente); e o antigo marcador `link_submissao` virou
`link_codigo`, o caminho real da pasta do código no repositório.

Tudo é gravado compactado (.gz): descompactado são cerca de 1 GB, com arquivos
de mais de 100 MB, acima do limite do GitHub.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from . import bruto, config
from .notas import normalizar


def _registro(e, turma: dict, questao: dict, manual: bool) -> dict:
    n = bruto.nota(e.nota)
    ano = e.data[:4]
    normalizada = normalizar(n, questao["nota_max"])
    return {
        "id_submissao": e.event_id,
        "id_aluno": e.subject_id,
        "turma": turma["id"] or None,
        "curso": None if turma["agregada"] else (turma["nome_limpo"] or None),
        "id_atividade": int(e.atividade),
        "nome_atividade": questao["titulo_limpo"],
        "data_envio": f"{e.data.replace(' ', 'T')}{config.FUSO[:3]}:{config.FUSO[3:]}",
        "tentativa": e.attempt,
        "nota": n,
        "nota_normalizada": normalizada,
        "nota_manual": manual,
        "link_codigo": f"dataset/CodeStates/{ano}/{e.event_id}",
    }


def _nome_turma(turma: dict) -> str:
    return turma["id"] or "SEM-TURMA"


def escrever_json(envios, turmas: dict, questoes: dict, manuais: set[str],
                  destino: Path = config.DIR_JSON) -> dict:
    """Grava as três visões. Devolve {ano: {"envios": n, "turmas": n}}."""
    grupos: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for i, e in enumerate(envios):
        grupos[e.data[:4]][_nome_turma(turmas[e.curso])].append(i)

    resumo = {}
    for ano, por_turma in sorted(grupos.items()):
        base = destino / ano
        for sub in ("jsonl", "achatados", "agregados"):
            (base / sub).mkdir(parents=True, exist_ok=True)

        do_ano = sorted(i for indices in por_turma.values() for i in indices)
        with bruto.gz_texto(base / "jsonl" / f"submissoes_{ano}.jsonl.gz") as log:
            for i in do_ano:
                e = envios[i]
                reg = _registro(e, turmas[e.curso], questoes[e.atividade], e.id_moodle in manuais)
                log.write(json.dumps(reg, ensure_ascii=False) + "\n")
        n_ano = len(do_ano)

        for nome, indices in sorted(por_turma.items()):
            achatados = []
            arvore: dict[str, dict[str, list[dict]]] = {}
            for i in indices:
                e = envios[i]
                q = questoes[e.atividade]
                reg = _registro(e, turmas[e.curso], q, e.id_moodle in manuais)
                achatados.append(reg)
                chave_questao = f"{e.atividade} - {q['titulo_limpo']}"
                arvore.setdefault(chave_questao, {}).setdefault(str(e.subject_id), []).append({
                    k: reg[k] for k in ("id_submissao", "tentativa", "data_envio", "nota",
                                        "nota_normalizada", "nota_manual", "link_codigo")
                })
            arquivo = f"turma_{ano}_{nome}.json.gz"
            with bruto.gz_texto(base / "achatados" / arquivo) as f:
                json.dump(achatados, f, ensure_ascii=False, indent=1)
            with bruto.gz_texto(base / "agregados" / arquivo) as f:
                json.dump(arvore, f, ensure_ascii=False, indent=1)
        resumo[ano] = {"envios": n_ano, "turmas": len(por_turma)}
    return resumo
