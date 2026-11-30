"""Conexão com o LLM (Google Gemini).

Centraliza a criação do cliente para que o resto do projeto
não precise saber qual provedor de LLM está sendo usado.
"""

import os

from dotenv import load_dotenv
from google import genai

# Lê o arquivo .env e coloca GEMINI_API_KEY e GEMINI_MODEL nas variáveis de ambiente
load_dotenv()

MODELO = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")


def criar_cliente() -> genai.Client:
    """Cria o cliente do Gemini. Ele lê a chave da variável GEMINI_API_KEY."""
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError(
            "GEMINI_API_KEY não encontrada. Copie .env.example para .env e cole sua chave."
        )
    return genai.Client()
