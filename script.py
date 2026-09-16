import csv
import json
import os
import re
from datetime import datetime

# ==========================================
# CONFIGURAÇÕES
# ==========================================
ARQUIVO_ENTRADA = 'relatorio_com_notas.tsv'
PASTA_BASE = 'dados_vpl_estruturados'

# Dicionários principais armazenados em memória
dados_achatados_por_curso = {}
dados_agregados_por_curso = {}
jsonl_por_ano = {} # File handlers abertos para escrever linha a linha

print("Iniciando o processamento de milhões de linhas... Isso pode levar alguns minutos.")

# Função para converter a data para o formato universal (ISO 8601)
def formatar_data_iso(data_str):
    if not data_str or data_str == 'NULL':
        return None
    try:
        # Pega "2026-08-24 15:22:44" e transforma em "2026-08-24T15:22:44Z"
        dt = datetime.strptime(data_str.strip(), "%Y-%m-%d %H:%M:%S")
        return dt.isoformat() + "Z"
    except ValueError:
        return data_str

# Função para limpar nomes de arquivos e pastas (remover hifens e barras extras)
def limpar_nome(nome):
    nome_limpo = re.sub(r'[\\/*?:"<>|]', "", nome)
    return nome_limpo.replace(" - ", "_").replace(" ", "_").strip()

# ==========================================
# LEITURA E PROCESSAMENTO
# ==========================================
with open(ARQUIVO_ENTRADA, 'r', encoding='utf-8') as f_in:
    leitor = csv.DictReader(f_in, delimiter='\t')

    for i, linha in enumerate(leitor):
        # 1. Extração e Padronização
        curso_bruto = linha.get('nome_do_curso', 'CURSO_DESCONHECIDO')
        curso_limpo = limpar_nome(curso_bruto)
        
        data_bruta = linha.get('data_do_envio', '')
        data_iso = formatar_data_iso(data_bruta)
        
        # Pega o ano a partir da data (os 4 primeiros caracteres)
        ano = data_bruta[:4] if data_bruta else "Sem_Data"

        # 2. Criação da Estrutura de Pastas Externa (Se não existir)
        pasta_ano = os.path.join(PASTA_BASE, ano)
        pasta_achatados = os.path.join(pasta_ano, 'achatados')
        pasta_agregados = os.path.join(pasta_ano, 'agregados')
        pasta_jsonl = os.path.join(pasta_ano, 'jsonl')
        
        for p in [pasta_achatados, pasta_agregados, pasta_jsonl]:
            os.makedirs(p, exist_ok=True)

        # 3. Montagem do Objeto Achatado Limpo (LGPD + Sem ID submissão)
        obj_achatado = {
            "curso": curso_bruto,
            "id_atividade": linha.get('id_da_atividade_vpl', ''),
            "nome_atividade": linha.get('nome_da_atividade', ''),
            "matricula": linha.get('matricula', ''),
            "data_envio": data_iso,
            "nota": float(linha['nota']) if linha.get('nota') and linha['nota'] != 'NULL' else None,
            "link_submissao": f"[LINK_ATIVIDADE_{linha.get('id_da_atividade_vpl', '')}_ALUNO_{linha.get('matricula', '')}]"
        }

        # --- A. Gravação Imediata no JSONL ---
        # Abre o arquivo JSONL do ano correspondente apenas uma vez e deixa aberto
        if ano not in jsonl_por_ano:
            caminho_jsonl = os.path.join(pasta_jsonl, f"log_submissoes_{ano}.jsonl")
            jsonl_por_ano[ano] = open(caminho_jsonl, 'w', encoding='utf-8')
        
        jsonl_por_ano[ano].write(json.dumps(obj_achatado, ensure_ascii=False) + '\n')

        # --- B. Agrupamento para os Achatados por Curso ---
        chave_curso = f"{ano}_{curso_limpo}"
        if chave_curso not in dados_achatados_por_curso:
            dados_achatados_por_curso[chave_curso] = {"pasta": pasta_achatados, "dados": []}
        dados_achatados_por_curso[chave_curso]["dados"].append(obj_achatado)

        # --- C. Agrupamento para os Agregados (Árvore/Aninhado) ---
        id_atv = f"{linha.get('id_da_atividade_vpl')} - {linha.get('nome_da_atividade')}"
        aluno_id = linha.get('matricula', 'sem_matricula')

        if chave_curso not in dados_agregados_por_curso:
            dados_agregados_por_curso[chave_curso] = {"pasta": pasta_agregados, "dados": {}}
        
        arvore_curso = dados_agregados_por_curso[chave_curso]["dados"]
        
        if id_atv not in arvore_curso:
            arvore_curso[id_atv] = {}
            
        if aluno_id not in arvore_curso[id_atv]:
            arvore_curso[id_atv][aluno_id] = []
            
        arvore_curso[id_atv][aluno_id].append({
            "data": data_iso,
            "nota": obj_achatado["nota"],
            "link": obj_achatado["link_submissao"]
        })

        # Feedback visual no terminal
        if (i + 1) % 100000 == 0:
            print(f"{i + 1} linhas organizadas...")

# Fechar todos os arquivos JSONL que ficaram abertos
for f in jsonl_por_ano.values():
    f.close()

print("\nGerando os arquivos finais .json nas respectivas pastas...")

# ==========================================
# EXPORTAÇÃO DOS ARQUIVOS JSON FINAIS
# ==========================================

# Exportar Achatados
for chave, info in dados_achatados_por_curso.items():
    caminho = os.path.join(info["pasta"], f"curso_{chave}.json")
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump(info["dados"], f, ensure_ascii=False, indent=2)

# Exportar Agregados (Árvore aninhada)
for chave, info in dados_agregados_por_curso.items():
    caminho = os.path.join(info["pasta"], f"curso_{chave}.json")
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump(info["dados"], f, ensure_ascii=False, indent=2)

print("Tudo estruturado e finalizado com sucesso! Pode checar a pasta 'dados_vpl_estruturados'.")