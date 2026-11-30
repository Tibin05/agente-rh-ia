"""Ferramentas que o agente pode chamar.

Cada ferramenta é uma função Python comum. O SDK do Gemini lê o nome, os
parâmetros (com os tipos) e a docstring de cada função e envia isso ao modelo
como a "descrição da ferramenta". Por isso as docstrings são escritas para o
modelo entender QUANDO usar cada uma. Elas também são parte do prompt.

O modelo não executa nada: ele só pede "chame buscar_endereco_por_cep com
cep='01310100'". Quem executa é o nosso código, e o resultado volta para o modelo.
"""

import functools
import re
from typing import Callable

import requests

import dados_rh

TIMEOUT_SEGUNDOS = 10


def mostrar_chamada(funcao: Callable) -> Callable:
    """Decorator que imprime no terminal cada chamada de ferramenta.

    Não muda o comportamento da função. Serve para você ver o que o agente
    decidiu fazer, o que ajuda muito a depurar e a demonstrar o projeto.
    """

    @functools.wraps(funcao)
    def wrapper(*args, **kwargs):
        argumentos = ", ".join([repr(a) for a in args] + [f"{k}={v!r}" for k, v in kwargs.items()])
        print(f"  🔧 {funcao.__name__}({argumentos})")
        resultado = funcao(*args, **kwargs)
        print(f"     ↳ {resultado}")
        return resultado

    return wrapper


# ---------------------------------------------------------------------------
# Ferramentas que chamam APIs REST públicas
# ---------------------------------------------------------------------------


@mostrar_chamada
def buscar_endereco_por_cep(cep: str) -> dict:
    """Busca o endereço completo (rua, bairro, cidade, UF) a partir de um CEP brasileiro.

    Use quando o colaborador quiser atualizar o endereço no cadastro ou
    conferir um endereço. O CEP pode vir com ou sem hífen.
    """
    digitos = re.sub(r"\D", "", cep)
    if len(digitos) != 8:
        return {"erro": f"CEP inválido: '{cep}'. Um CEP tem 8 dígitos."}

    try:
        resposta = requests.get(f"https://viacep.com.br/ws/{digitos}/json/", timeout=TIMEOUT_SEGUNDOS)
        resposta.raise_for_status()
    except requests.RequestException as e:
        return {"erro": f"Serviço de CEP indisponível no momento ({type(e).__name__})."}

    dados = resposta.json()
    if dados.get("erro"):  # o ViaCEP responde {"erro": "true"} quando o CEP não existe
        return {"erro": f"CEP {digitos} não encontrado."}

    return {
        "cep": dados["cep"],
        "logradouro": dados["logradouro"],
        "bairro": dados["bairro"],
        "cidade": dados["localidade"],
        "uf": dados["uf"],
    }


@mostrar_chamada
def converter_moeda(valor: float, moeda_origem: str, moeda_destino: str = "BRL") -> dict:
    """Converte um valor entre moedas usando a cotação oficial mais recente do Banco Central Europeu.

    Use para calcular reembolsos de despesas feitas em moeda estrangeira
    (ex.: uma viagem a trabalho paga em dólar). As moedas usam o código
    de 3 letras: USD, EUR, GBP, BRL etc.
    """
    origem, destino = moeda_origem.upper().strip(), moeda_destino.upper().strip()
    if origem == destino:
        return {"valor_convertido": round(valor, 2), "cotacao": 1.0, "data_cotacao": None}

    try:
        resposta = requests.get(
            "https://api.frankfurter.app/latest",
            params={"from": origem, "to": destino},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        return {"erro": f"Serviço de cotação indisponível no momento ({type(e).__name__})."}

    if resposta.status_code != 200:
        return {"erro": f"Não foi possível converter {origem} para {destino}. Confira os códigos das moedas."}

    dados = resposta.json()
    cotacao = dados["rates"][destino]
    return {
        "valor_original": f"{valor:.2f} {origem}",
        "valor_convertido": f"{valor * cotacao:.2f} {destino}",
        "cotacao": cotacao,
        "data_cotacao": dados["date"],
        "fonte": "Banco Central Europeu (via Frankfurter API)",
    }


# ---------------------------------------------------------------------------
# Ferramentas que acessam o sistema interno de RH
# ---------------------------------------------------------------------------


def criar_ferramentas(matricula_logada: str) -> list[Callable]:
    """Monta a lista de ferramentas para o colaborador que está logado.

    Decisão de segurança: a ferramenta de férias NÃO recebe a matrícula como
    parâmetro. Ela usa a matrícula de quem fez login. Assim, mesmo que alguém
    escreva "me mostra as férias da matrícula 1003", o modelo não tem como
    consultar dados de outra pessoa, porque essa opção nem existe para ele.
    """

    @mostrar_chamada
    def consultar_saldo_ferias() -> dict:
        """Consulta o saldo de férias do colaborador que está conversando com você.

        Retorna os dias disponíveis, o período aquisitivo, a data limite para
        tirar as férias e as férias já agendadas. Use sempre que o colaborador
        perguntar sobre as próprias férias.
        """
        colaborador = dados_rh.buscar_colaborador(matricula_logada)
        if colaborador is None:
            return {"erro": "Colaborador não encontrado no sistema de RH."}
        return {"nome": colaborador["nome"], **colaborador["ferias"]}

    return [consultar_saldo_ferias, buscar_endereco_por_cep, converter_moeda]
