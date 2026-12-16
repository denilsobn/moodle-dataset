"""Testes da geração do dataset anônimo.

    cd processamento
    python -m unittest discover -s testes

Validam as regras implementadas: nenhum
identificador do Moodle sai no dataset, turmas pequenas são agregadas, e nome,
CPF, e-mail e matrícula são removidos do texto livre e do código-fonte.
Os nomes de participantes e CPFs usados aqui são fictícios.
"""

from __future__ import annotations

import sys
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from anonimizacao import bruto, config, cursos  # noqa: E402
from anonimizacao.arquivos import (  # noqa: E402
    RE_CAMINHO_PUBLICO, HigienizadorCodigo, abrir_zstd_leitura,
    abrir_zstd_escrita, processar_ano,
)
from anonimizacao.bruto import ler_tsv  # noqa: E402
from anonimizacao.pipeline import resolver_turmas  # noqa: E402
from anonimizacao.texto import MARCA, Higienizador  # noqa: E402
from anonimizacao.verificar import cpf_valido  # noqa: E402

COLUNAS_RELATORIO = [
    "nome_do_curso", "id_da_atividade_vpl", "nome_da_atividade", "id_do_usuario",
    "matricula", "nome_do_aluno", "id_da_submissao", "data_do_envio", "nota",
]
T = "\t"


def relatorio_ficticio(linhas: list[str]) -> Path:
    """Grava um relatorio_com_notas.tsv de mentira; campos separados por `T`."""
    arquivo = tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False, encoding="utf-8")
    arquivo.write(T.join(COLUNAS_RELATORIO) + "\n" + "".join(l + "\n" for l in linhas))
    arquivo.close()
    return Path(arquivo.name)


class TesteIdentificadores(unittest.TestCase):
    """Os ids publicados são inteiros sequenciais, sem relação com os do Moodle."""

    def setUp(self) -> None:
        curso = "QXD0001 - FUNDAMENTOS DE PROGRAMACAO - 01A - 2024.1"
        self.caminho = relatorio_ficticio([
            T.join([curso, "10", "Soma", "900", "52998224725", "TEOBALDO QUIRINO", "5003",
                    "2024-03-02 10:00:00", "10"]),
            T.join([curso, "10", "Soma", "901", "39053344705", "JOSEFINA ARACELI", "5001",
                    "2024-03-01 09:00:00", "0"]),
            T.join([curso, "10", "Soma", "900", "52998224725", "TEOBALDO QUIRINO", "5002",
                    "2024-03-01 09:30:00", "NULL"]),
        ])
        self.envios = bruto.carregar_relatorio(self.caminho)

    def tearDown(self) -> None:
        self.caminho.unlink()

    def teste_eventid_segue_a_ordem_cronologica(self):
        self.assertEqual([e.event_id for e in self.envios], [1, 2, 3])
        self.assertEqual([e.id_moodle for e in self.envios], ["5001", "5002", "5003"])

    def teste_subjectid_pela_primeira_submissao(self):
        por_cpf = {e.cpf: e.subject_id for e in self.envios}
        self.assertEqual(por_cpf["39053344705"], 1)
        self.assertEqual(por_cpf["52998224725"], 2)

    def teste_attempt_por_pessoa_e_questao(self):
        teobaldo = [e.attempt for e in self.envios if e.cpf == "52998224725"]
        self.assertEqual(teobaldo, [1, 2])

    def teste_numeracao_nao_depende_do_moodle(self):
        """Mesmo dado com outros ids do Moodle gera exatamente os mesmos números."""
        texto = (self.caminho.read_text(encoding="utf-8")
                 .replace(f"{T}900{T}", f"{T}7{T}").replace(f"{T}901{T}", f"{T}8{T}"))
        outro = relatorio_ficticio(texto.splitlines()[1:])
        try:
            outros = bruto.carregar_relatorio(outro)
        finally:
            outro.unlink()
        self.assertEqual([(e.event_id, e.subject_id, e.attempt) for e in outros],
                         [(e.event_id, e.subject_id, e.attempt) for e in self.envios])


class TesteJson(unittest.TestCase):
    """As três visões em JSON do script original, agora sem CPF nem nome."""

    def teste_visoes_sem_dado_pessoal(self):
        import gzip
        import json

        from anonimizacao.visoes_json import escrever_json

        curso = "QXD0010 - ESTRUTURA DE DADOS - 01A - 2024.1"
        linhas = [T.join([curso, "7", "Pilha", str(i), f"5299822472{i}", f"TEOBALDO QUIRINO {i}",
                          str(100 + i), f"2024-03-01 09:00:0{i}", "10"]) for i in range(5)]
        caminho = relatorio_ficticio(linhas)
        try:
            envios = bruto.carregar_relatorio(caminho)
        finally:
            caminho.unlink()
        turmas = resolver_turmas(envios, Higienizador())
        questoes = {"7": {"titulo_limpo": "Pilha", "nota_max": 10.0}}
        with tempfile.TemporaryDirectory() as pasta:
            escrever_json(envios, turmas, questoes, {"100"}, Path(pasta))
            base = Path(pasta) / "2024"
            nome = "turma_2024_QXD0010-01A-2024.1.json.gz"
            with gzip.open(base / "jsonl" / "submissoes_2024.jsonl.gz", "rt", encoding="utf-8") as f:
                registros = [json.loads(l) for l in f]
            with gzip.open(base / "achatados" / nome, "rt", encoding="utf-8") as f:
                achatados = json.load(f)
            with gzip.open(base / "agregados" / nome, "rt", encoding="utf-8") as f:
                arvore = json.load(f)
            texto = (base / "jsonl" / "submissoes_2024.jsonl.gz").read_bytes()
        self.assertEqual(len(registros), 5)
        self.assertEqual(achatados, registros)
        self.assertEqual(registros[0]["id_aluno"], 1)
        self.assertTrue(registros[0]["nota_manual"])
        self.assertEqual(registros[0]["link_codigo"], "dataset/CodeStates/2024/1")
        self.assertEqual(registros[0]["data_envio"], "2024-03-01T09:00:00-03:00")
        self.assertEqual(sorted(arvore["7 - Pilha"]), ["1", "2", "3", "4", "5"])
        conteudo = json.dumps(registros, ensure_ascii=False)
        self.assertNotIn("TEOBALDO", conteudo)
        self.assertNotIn("5299822472", conteudo)
        self.assertEqual(texto[4:8], b"\x00\x00\x00\x00")   # gzip sem data: saída reproduzível


class TesteTurmas(unittest.TestCase):
    def teste_turma_pequena_e_agregada(self):
        grande = "QXD0010 - ESTRUTURA DE DADOS - 01A - 2024.1"
        pequena = "QXD0170 - OPTATIVA - 01A - 2025.2"
        linhas = [T.join([grande, "1", "Q", str(i), str(i), f"PESSOA {i}", str(i),
                          f"2024-03-01 09:00:{i:02d}", "1"]) for i in range(10, 16)]
        linhas.append(T.join([pequena, "2", "Q", "99", "99", "PESSOA X", "99",
                              "2025-09-01 09:00:00", "1"]))
        caminho = relatorio_ficticio(linhas)
        try:
            turmas = resolver_turmas(bruto.carregar_relatorio(caminho), Higienizador())
        finally:
            caminho.unlink()
        self.assertEqual(turmas[grande]["id"], "QXD0010-01A-2024.1")
        self.assertEqual(turmas[pequena]["id"], config.TURMA_AGREGADA)


class TesteCursos(unittest.TestCase):
    def teste_oferta_completa(self):
        r = cursos.analisar("QXD0010 - ESTRUTURA DE DADOS - 04A - 2026.2")
        self.assertEqual(r["codigo_disciplina"], "QXD0010")
        self.assertEqual(r["nome_disciplina"], "ESTRUTURA DE DADOS")
        self.assertEqual(r["turma"], "04A")
        self.assertEqual(r["semestre"], "2026.2")
        self.assertEqual(r["ano_letivo"], "2026")
        self.assertEqual(cursos.montar_id(r, r["nome_disciplina"]), "QXD0010-04A-2026.2")

    def teste_oferta_sem_codigo(self):
        r = cursos.analisar("ESTRUTURA DE DADOS - 01A - 2023.1")
        self.assertEqual(r["codigo_disciplina"], "")
        self.assertEqual(r["turma"], "01A")
        self.assertEqual(r["tipo_curso"], "oferta")

    def teste_turma_com_parenteses(self):
        r = cursos.analisar("QXD0007 - PROGRAMAÇÃO ORIENTADA A OBJETOS - 01A (SI) - 2025.2")
        self.assertEqual(r["turma"], "01A(SI)")
        self.assertEqual(r["nome_disciplina"], "PROGRAMAÇÃO ORIENTADA A OBJETOS")

    def teste_espaco_livre(self):
        r = cursos.analisar("FUP is FUN")
        self.assertEqual(r["tipo_curso"], "espaco_livre")
        self.assertEqual(cursos.montar_id(r, r["nome_disciplina"]), "LIVRE-FUP-IS-FUN")

    def teste_curso_nulo(self):
        r = cursos.analisar("NULL")
        self.assertEqual(cursos.montar_id(r, ""), "SEM-CURSO")
        self.assertEqual(cursos.analisar("")["tipo_curso"], "desconhecido")

    def teste_id_nao_republica_nome_removido(self):
        """Regressão: a chave da turma saía do nome cru e recolocava o docente.

        `Lógica-Fortaleza <docente>` gerava `LIVRE-LOGICA-FORTALEZA-<NOME>-<SOBRENOME>`
        mesmo com o nome já removido do rótulo exibido.
        """
        r = cursos.analisar("Lógica-Fortaleza Davi Pinheiro")
        id_turma = cursos.montar_id(r, "Lógica-Fortaleza [NOME REMOVIDO]")
        self.assertEqual(id_turma, "LIVRE-LOGICA-FORTALEZA")
        self.assertNotIn("DAVI", id_turma)
        self.assertNotIn("PINHEIRO", id_turma)


class TesteHigienizacao(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Higienizador()



    def teste_nao_compara_palavras_com_nomes(self):
        texto = "Entrega de TEOBALDO QUIRINO VASCONCELOS FARIAS"
        self.assertEqual(self.h.limpar(texto), texto)

    def teste_preserva_enunciado_sem_nome(self):
        texto = "L2 - Soma de pares - 10 valores"
        self.assertEqual(self.h.limpar(texto), texto)

    def teste_nome_isolado_nao_destroi_enunciado(self):
        """'Silva' sozinho é palavra comum; não se aplica comparação de nomes."""
        texto = "Questão sobre a mata da Silva no Ceará"
        self.assertNotIn(MARCA, self.h.limpar(texto))

    def teste_preserva_referencia_bibliografica(self):
        texto = "Consumo carros - Livro de Ana Fernanda Ascencio"
        self.assertEqual(self.h.limpar(texto), texto)

    def teste_remove_cpf(self):
        self.assertNotIn("52998224725", self.h.limpar("Aluno 52998224725 reenviou"))

    def teste_remove_email(self):
        self.assertNotIn("@", self.h.limpar("duvida: fulano@alu.ufc.br"))


    def teste_redacao_manual(self, ):
        h = Higienizador()
        caminho = Path(__file__).parent / "_redacoes_temp.txt"
        caminho.write_text("Davi Pinheiro\n", encoding="utf-8")
        try:
            h.carregar_redacoes_manuais(caminho)
            self.assertNotIn("Davi", h.limpar("Lógica-Fortaleza Davi Pinheiro"))
        finally:
            caminho.unlink()


class TesteCodigoFonte(unittest.TestCase):
    """Higienização dos arquivos enviados pelos alunos (anonimizacao/arquivos.py)."""

    def setUp(self) -> None:
        self.h = HigienizadorCodigo(
            cpfs={"52998224725"},
        )

    def limpar(self, texto: str, extensao: str = ".c") -> str:
        return self.h.texto(texto, extensao)[0]

    def teste_comentario_sem_marcador_de_autoria_preservado(self):
        texto = "// TEOBALDO QUIRINO VASCONCELOS FARIAS\nint x;\n"
        self.assertEqual(self.limpar(texto), texto)

    def teste_javadoc_author(self):
        limpo = self.limpar("/**\n * @author Teobaldo Quirino Vasconcelos Farias\n */\n")
        self.assertNotIn("Teobaldo", limpo)
        self.assertNotIn("Farias", limpo)
        self.assertIn("@author", limpo)

    def teste_autoria_fora_do_cadastro(self):
        """Nome que não está no cadastro sai pela linha de autoria do comentário."""
        limpo = self.limpar("// Aluno: Gumercindo Paiva\nint main() {}\n")
        self.assertNotIn("Gumercindo", limpo)
        self.assertIn("int main() {}", limpo)


    def teste_matricula_com_palavra_chave(self):
        self.assertNotIn("472110", self.limpar("# matrícula: 472110\n", ".py"))

    def teste_cpf_do_cadastro_e_email(self):
        limpo = self.limpar('printf("52998224725 fulano@alu.ufc.br");')
        self.assertNotIn("52998224725", limpo)
        self.assertNotIn("@", limpo)

    def teste_nao_mexe_em_codigo(self):
        """Atribuição e ponteiro com nome de variável `nome` não são autoria."""
        codigo = '*nome = x;\nchar nome[50] = "Nome: ";\nlong big = 10000000000;\nx = a@b.T\n'
        self.assertEqual(self.limpar(codigo), codigo)

    def teste_lista_de_nomes_no_codigo_nao_e_nome(self):
        """Elementos separados por aspas, vírgula ou operador são dados, não uma pessoa."""
        codigo = "nomes = ['Teobaldo', 'Quirino']\nif (teobaldo>quirino) {}\n"
        self.assertEqual(self.limpar(codigo, ".py"), codigo)

    def teste_autoria_de_uma_palavra_minuscula_e_descricao(self):
        codigo = "// nome - idade\n# aluno: struct\n"
        self.assertEqual(self.limpar(codigo), codigo)

    def teste_nome_nao_atravessa_linha(self):
        codigo = "int teobaldo;\nint quirino;\n"
        self.assertEqual(self.limpar(codigo), codigo)

    def teste_arquivo_sem_alteracao_sai_byte_a_byte(self):
        dados = "// soma de dois números\r\nint soma(int a, int b);\r\n".encode("latin-1")
        self.assertEqual(self.h.arquivo(dados, "soma.c"), (dados, 0))

    def teste_latin1_preserva_codificacao(self):
        dados = "// Aluno: José Teobaldo Quirino\nint x;\n".encode("latin-1")
        publicado, n = self.h.arquivo(dados, "q1.c")
        self.assertGreater(n, 0)
        self.assertIn("int x;".encode(), publicado)
        self.assertNotIn(b"Quirino", publicado)

    def teste_binario_nao_sai(self):
        self.assertEqual(self.h.arquivo(b"PK\x03\x04\x00\x00", "entrega.zip"), (None, 0))
        self.assertEqual(self.h.arquivo(b"\x7fELF\x00\x01", "a.out"), (None, 0))

    def teste_nome_de_arquivo(self):
        self.assertEqual(self.h.nome_de_arquivo("52998224725_q1.c"), "CPF-REMOVIDO_q1.c")
        self.assertEqual(self.h.nome_de_arquivo("lista2.py"), "lista2.py")

    def teste_caminho_publico(self):
        self.assertRegex("2024/123456/lista2.py", RE_CAMINHO_PUBLICO)
        self.assertNotRegex("2024/8681_2309_696974/q1.c", RE_CAMINHO_PUBLICO)


class TestePacoteAnual(unittest.TestCase):
    def teste_preserva_codigo_e_submissao_vazia_em_um_pacote(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            origem = base / 'fonte.tar.zst'
            with abrir_zstd_escrita(origem, 1) as stream, tarfile.open(fileobj=stream, mode='w|') as tar:
                for name, data in [('2024/1_10_101/main.c', b'int main() {}\n'),
                                   ('2024/2_10_102/anexo.pdf', b'%PDF-1.0\x00')]:
                    folder = tarfile.TarInfo(name.rsplit('/', 1)[0])
                    folder.type = tarfile.DIRTYPE
                    tar.addfile(folder)
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
            destino = base / 'CodeStates'
            stats = processar_ano('2024', origem, destino,
                                  {'101': ('1', '10', 1, 0), '102': ('2', '10', 2, 0)},
                                  HigienizadorCodigo(set()), nivel=1)
            self.assertEqual([p.name for p in destino.iterdir()], ['2024.tar.zst'])
            self.assertEqual(stats['arquivos_publicados'], 1)
            self.assertEqual(stats['omitidos_binarios'], 1)
            with abrir_zstd_leitura(destino / '2024.tar.zst') as stream, \
                    tarfile.open(fileobj=stream, mode='r|') as tar:
                members = []
                for member in tar:
                    members.append(member.name)
                    if member.isfile():
                        self.assertEqual(tar.extractfile(member).read(), b'int main() {}\n')
            self.assertEqual(members, ['2024', '2024/1', '2024/1/main.c', '2024/2'])


class TesteLeituraTsv(unittest.TestCase):
    def teste_aspas_csv_e_cr_solto(self):
        """O dump usa aspas do CSV, mas traz \\r solto em campo sem aspas."""
        caminho = Path(__file__).parent / "_dump_temp.tsv"
        caminho.write_bytes(
            b"id\tcomments\tgrader\r\n"
            b'1\t"diga ""oi"""\t0\r\n'
            b"2\tlinha1\rlinha2\t71\n"
        )
        try:
            linhas = list(ler_tsv(caminho))
        finally:
            caminho.unlink()
        self.assertEqual(len(linhas), 2)
        self.assertEqual(linhas[0]["comments"], 'diga "oi"')
        self.assertEqual(linhas[1]["comments"], "linha1\rlinha2")
        self.assertEqual(linhas[1]["grader"], "71")


class TesteCpf(unittest.TestCase):
    def teste_valido(self):
        self.assertTrue(cpf_valido("52998224725"))

    def teste_invalido(self):
        self.assertFalse(cpf_valido("11111111111"))
        self.assertFalse(cpf_valido("12345678900"))
        self.assertFalse(cpf_valido("123"))


if __name__ == "__main__":
    unittest.main()
