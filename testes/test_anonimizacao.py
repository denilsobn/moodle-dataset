"""Testes da camada de anonimização.

    python -m unittest discover -s testes

Cobrem as propriedades das quais a garantia de privacidade depende: pseudônimo
estável, pseudônimo que não vaza a entrada, separação entre domínios, e
remoção de nome e CPF do texto livre.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from anonimizacao import cursos  # noqa: E402
from anonimizacao.chaves import Pseudonimizador  # noqa: E402
from anonimizacao.texto import MARCA, Higienizador  # noqa: E402
from anonimizacao.verificar import cpf_valido  # noqa: E402

CHAVE = bytes(range(32))
OUTRA_CHAVE = bytes(range(1, 33))


class TestePseudonimo(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Pseudonimizador(CHAVE)

    def teste_estavel_entre_chamadas(self):
        self.assertEqual(
            self.p.pseudonimo("aluno", "11642070327"),
            self.p.pseudonimo("aluno", "11642070327"),
        )

    def teste_estavel_entre_execucoes(self):
        outro = Pseudonimizador(CHAVE)
        self.assertEqual(
            self.p.pseudonimo("aluno", "11642070327"),
            outro.pseudonimo("aluno", "11642070327"),
        )

    def teste_muda_com_a_chave(self):
        """Sem a chave certa, ninguém reproduz os pseudônimos publicados."""
        outro = Pseudonimizador(OUTRA_CHAVE)
        self.assertNotEqual(
            self.p.pseudonimo("aluno", "11642070327"),
            outro.pseudonimo("aluno", "11642070327"),
        )

    def teste_dominios_nao_colidem(self):
        """O mesmo número como id de aluno e de professor gera chaves distintas."""
        self.assertNotEqual(
            self.p.pseudonimo("aluno", "1276"),
            self.p.pseudonimo("professor", "1276"),
        )

    def teste_nao_vaza_a_entrada(self):
        cpf = "11642070327"
        self.assertNotIn(cpf, self.p.pseudonimo("aluno", cpf))

    def teste_formato(self):
        self.assertRegex(self.p.pseudonimo("aluno", "1"), r"^ALU-[0-9A-F]{12}$")
        self.assertRegex(self.p.pseudonimo("professor", "1"), r"^PRF-[0-9A-F]{12}$")
        self.assertRegex(self.p.pseudonimo("submissao", "1"), r"^SUB-[0-9A-F]{16}$")

    def teste_vazio_continua_vazio(self):
        self.assertEqual(self.p.pseudonimo("aluno", ""), "")
        self.assertEqual(self.p.pseudonimo("aluno", "NULL"), "")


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

        `Lógica-Fortaleza Davi Romero` gerava `LIVRE-LOGICA-FORTALEZA-DAVI-ROMERO`
        mesmo com o nome já removido do rótulo exibido.
        """
        r = cursos.analisar("Lógica-Fortaleza Davi Romero")
        id_turma = cursos.montar_id(r, "Lógica-Fortaleza [NOME REMOVIDO]")
        self.assertEqual(id_turma, "LIVRE-LOGICA-FORTALEZA")
        self.assertNotIn("DAVI", id_turma)
        self.assertNotIn("ROMERO", id_turma)


class TesteHigienizacao(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Higienizador()
        self.h.registrar_pessoa("RAMON GOMES BRANDAO SILVA")
        self.h.registrar_pessoa("MARIA EDUARDA FERREIRA DE OLIVEIRA")

    def teste_remove_nome_do_cadastro(self):
        limpo = self.h.limpar("Correção de RAMON GOMES BRANDAO SILVA na L1")
        self.assertNotIn("RAMON", limpo)
        self.assertIn(MARCA, limpo)
        self.assertIn("na L1", limpo)

    def teste_remove_nome_com_preposicao(self):
        limpo = self.h.limpar("Entrega de MARIA EDUARDA FERREIRA DE OLIVEIRA")
        self.assertNotIn("EDUARDA", limpo)
        self.assertNotIn("OLIVEIRA", limpo)

    def teste_preserva_enunciado_sem_nome(self):
        texto = "L2 - Soma de pares - 10 valores"
        self.assertEqual(self.h.limpar(texto), texto)

    def teste_nome_isolado_nao_destroi_enunciado(self):
        """'Silva' sozinho é palavra comum; só o par completo é removido."""
        texto = "Questão sobre a mata da Silva no Ceará"
        self.assertNotIn(MARCA, self.h.limpar(texto))

    def teste_preserva_autor_permitido(self):
        texto = "Consumo carros - Livro de Ana Fernanda Ascencio"
        self.assertEqual(self.h.limpar(texto), texto)

    def teste_remove_cpf(self):
        self.assertNotIn("11642070327", self.h.limpar("Aluno 11642070327 reenviou"))

    def teste_remove_email(self):
        self.assertNotIn("@", self.h.limpar("duvida: fulano@alu.ufc.br"))

    def teste_sinaliza_nome_fora_do_cadastro(self):
        self.h.limpar("Lógica-Fortaleza Davi Romero", origem="curso X")
        self.assertTrue(any("Davi" in s for s in self.h.suspeitas))

    def teste_redacao_manual(self, ):
        h = Higienizador()
        caminho = Path(__file__).parent / "_redacoes_temp.txt"
        caminho.write_text("Davi Romero\n", encoding="utf-8")
        try:
            h.carregar_redacoes_manuais(caminho)
            self.assertNotIn("Davi", h.limpar("Lógica-Fortaleza Davi Romero"))
        finally:
            caminho.unlink()


class TesteCpf(unittest.TestCase):
    def teste_valido(self):
        self.assertTrue(cpf_valido("11642070327"))

    def teste_invalido(self):
        self.assertFalse(cpf_valido("11111111111"))
        self.assertFalse(cpf_valido("12345678900"))
        self.assertFalse(cpf_valido("123"))


if __name__ == "__main__":
    unittest.main()
