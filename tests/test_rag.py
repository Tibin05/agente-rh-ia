"""Testes da divisão dos documentos em chunks (não chamam a API de embeddings)."""

import rag


def test_divide_por_secao_com_cabecalho_de_contexto(tmp_path):
    arquivo = tmp_path / "teste.md"
    arquivo.write_text(
        "# Política de Teste\n\nIntrodução ignorada.\n\n## Regra A\n\nTexto A.\n\n## Regra B\n\nTexto B.\n",
        encoding="utf-8",
    )
    chunks = rag.dividir_em_chunks(arquivo)

    assert [c.secao for c in chunks] == ["Regra A", "Regra B"]
    assert chunks[0].texto == "Política de Teste > Regra A\n\nTexto A."
    assert chunks[0].documento == "Política de Teste"
    assert chunks[0].id == "teste::regra-a::0"


def test_secao_longa_e_quebrada_por_paragrafos():
    paragrafo = "x" * 500
    texto = "\n\n".join([paragrafo] * 4)  # 2000+ caracteres
    pedacos = rag._quebrar_texto_longo(texto)

    assert len(pedacos) > 1
    assert all(len(p) <= rag.TAMANHO_MAXIMO_CHUNK for p in pedacos)
    assert "".join(pedacos).replace("\n", "") == texto.replace("\n", "")  # nada se perde


def test_politicas_reais_geram_chunks_unicos_e_curtos():
    chunks = rag.carregar_chunks()
    assert len(chunks) >= 20
    assert len({c.id for c in chunks}) == len(chunks)
    assert all(len(c.texto) <= rag.TAMANHO_MAXIMO_CHUNK + 200 for c in chunks)


def test_assinatura_muda_quando_o_conteudo_muda():
    chunks = rag.carregar_chunks()
    original = rag._assinatura(chunks)
    chunks[0].texto += " alterado"
    assert rag._assinatura(chunks) != original
