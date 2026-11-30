"""Etapa 1: conversar com o Gemini usando um prompt estruturado.

Ainda não é um agente: o modelo só responde, sem usar ferramentas.
Serve para testar a chave e ver o efeito do system prompt.

Como rodar (na pasta do projeto):
    python src/passo1_chat.py
"""

from google.genai import types

from llm import MODELO, criar_cliente
from prompts import SYSTEM_PROMPT_RH


def main() -> None:
    cliente = criar_cliente()

    # O chat guarda o histórico, então o modelo lembra das mensagens anteriores
    chat = cliente.chats.create(
        model=MODELO,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT_RH,
            temperature=0.2,  # mais baixo = respostas mais consistentes
        ),
    )

    print(f"Assistente de RH (modelo: {MODELO}). Digite 'sair' para encerrar.\n")
    while True:
        pergunta = input("Você: ").strip()
        if pergunta.lower() in {"sair", "exit", "quit"}:
            break
        if not pergunta:
            continue
        resposta = chat.send_message(pergunta)
        print(f"\nAssistente: {resposta.text}\n")


if __name__ == "__main__":
    main()
