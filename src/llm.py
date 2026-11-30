"""Conexão com o LLM (Google Gemini).

Centraliza a criação do cliente para que o resto do projeto
não precise saber qual provedor de LLM está sendo usado.
"""

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

# Lê o arquivo .env e coloca GEMINI_API_KEY e GEMINI_MODEL nas variáveis de ambiente
load_dotenv()

MODELO = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def criar_cliente() -> genai.Client:
    """Cria o cliente do Gemini. Ele lê a chave da variável GEMINI_API_KEY."""
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError(
            "GEMINI_API_KEY não encontrada. Copie .env.example para .env e cole sua chave."
        )
    # Se o Gemini estiver sobrecarregado (erro 503) ou com limite de uso (429),
    # o SDK espera um pouco e tenta de novo, em vez de quebrar na primeira falha.
    tentativas = types.HttpRetryOptions(attempts=4, initial_delay=2, http_status_codes=[429, 500, 503])
    return genai.Client(http_options=types.HttpOptions(retry_options=tentativas))
