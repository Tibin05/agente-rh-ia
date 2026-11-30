"""Testes do loop ReAct que não precisam do LLM: parser, descrição das ferramentas e execução."""

from react import AgenteReAct, descrever_ferramentas, extrair_pensamento, interpretar


def test_acao_no_formato_padrao():
    texto = 'Pensamento: preciso do saldo.\nAção: {"ferramenta": "consultar_saldo_ferias", "argumentos": {}}'
    assert interpretar(texto) == ({"ferramenta": "consultar_saldo_ferias", "argumentos": {}}, None)


def test_acao_dentro_de_bloco_de_codigo():
    texto = 'Ação: ```json\n{"ferramenta": "converter_moeda", "argumentos": {"valor": 10, "moeda_origem": "USD"}}\n```'
    acao, resposta = interpretar(texto)
    assert acao == {"ferramenta": "converter_moeda", "argumentos": {"valor": 10, "moeda_origem": "USD"}}
    assert resposta is None


def test_argumentos_fora_do_campo_argumentos():
    # Erro real encontrado na etapa 4: o modelo esquecia o campo "argumentos"
    acao, _ = interpretar('Ação: {"ferramenta": "buscar_politicas", "pergunta": "vender férias"}')
    assert acao == {"ferramenta": "buscar_politicas", "argumentos": {"pergunta": "vender férias"}}


def test_resposta_final():
    acao, resposta = interpretar("Pensamento: pronto.\nResposta final: Você tem 18 dias.\nObrigado!")
    assert acao is None
    assert resposta == "Você tem 18 dias.\nObrigado!"


def test_acao_tem_prioridade_sobre_resposta_final():
    texto = 'Ação: {"ferramenta": "consultar_saldo_ferias", "argumentos": {}}\nResposta final: inventada'
    acao, resposta = interpretar(texto)
    assert acao["ferramenta"] == "consultar_saldo_ferias"
    assert resposta is None


def test_acao_invalida():
    assert interpretar("Ação: converter_moeda(10)") == ({"invalida": True}, None)


def test_texto_sem_formato():
    assert interpretar("só um texto solto") == (None, None)


def test_extrair_pensamento():
    assert extrair_pensamento('Pensamento: preciso do CEP.\nAção: {"ferramenta": "x"}') == "preciso do CEP."


def ferramenta_exemplo(valor: float, moeda: str = "BRL") -> dict:
    """Primeira linha da descrição.

    Segunda parte da descrição.
    """
    return {"valor": valor, "moeda": moeda}


def test_descrever_ferramentas_usa_assinatura_e_docstring():
    descricao = descrever_ferramentas([ferramenta_exemplo])
    assert descricao.startswith("- ferramenta_exemplo(valor: float, moeda: str = 'BRL')")
    assert "  Primeira linha da descrição." in descricao
    assert " -> dict" not in descricao
    assert not any(linha.strip() == "" and linha for linha in descricao.splitlines())


def criar_agente_sem_llm() -> AgenteReAct:
    return AgenteReAct(cliente=None, modelo="teste", prompt_sistema="", ferramentas=[ferramenta_exemplo])


def test_executar_ferramenta():
    assert criar_agente_sem_llm()._executar("ferramenta_exemplo", {"valor": 5}) == {"valor": 5, "moeda": "BRL"}


def test_executar_ferramenta_inexistente_vira_erro():
    resultado = criar_agente_sem_llm()._executar("nao_existe", {})
    assert "não existe" in resultado["erro"]


def test_executar_com_argumento_errado_vira_erro():
    resultado = criar_agente_sem_llm()._executar("ferramenta_exemplo", {"quantia": 5})
    assert "Argumentos inválidos" in resultado["erro"]
