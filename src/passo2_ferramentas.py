"""Etapa 2: o assistente passa a usar ferramentas (function calling).

Diferença para a etapa 1: agora o modelo pode decidir chamar funções Python,
como consultar o saldo de férias ou buscar um CEP numa API REST. O fluxo é:

    1. Você pergunta "quantos dias de férias eu tenho?"
    2. O Gemini responde com um PEDIDO: "chame consultar_saldo_ferias()"
    3. O SDK executa a função e devolve o resultado ao Gemini
    4. O Gemini usa o resultado para escrever a resposta final

Nesta etapa, quem faz esse vai-e-volta é o próprio SDK do Gemini
(automatic function calling). Na etapa 3 vamos escrever esse loop na mão (ReAct).

Como rodar (na pasta do projeto):
    python src/passo2_ferramentas.py

Matrículas de teste: 1001 (Ana), 1002 (Bruno), 1003 (Carla).
"""

import sys

from google.genai import errors, types

import dados_rh
from ferramentas import criar_ferramentas
from llm import MODELO, criar_cliente
from prompts import montar_prompt_com_ferramentas


def fazer_login() -> tuple[str, dict]:
    """Simula o login. Num sistema real, a matrícula viria do SSO da empresa."""
    while True:
        matricula = input("Matrícula (teste com 1001, 1002 ou 1003) ou 'sair': ").strip()
        if matricula.lower() in {"sair", "exit", "quit"}:
            print("Até logo!")
            raise SystemExit(0)
        colaborador = dados_rh.buscar_colaborador(matricula)
        if colaborador:
            return matricula, colaborador
        print("Matrícula não encontrada. Tente de novo.\n")


def main() -> None:
    # O terminal do Windows usa cp1252 por padrão, que não tem emojis como 🔧.
    # Forçar UTF-8 evita o UnicodeEncodeError.
    sys.stdout.reconfigure(encoding="utf-8")

    cliente = criar_cliente()
    matricula, colaborador = fazer_login()

    chat = cliente.chats.create(
        model=MODELO,
        config=types.GenerateContentConfig(
            system_instruction=montar_prompt_com_ferramentas(colaborador["nome"]),
            tools=criar_ferramentas(matricula),  # funções Python viram ferramentas
            temperature=0.2,
        ),
    )

    print(f"\nOlá, {colaborador['nome']}! Assistente de RH (modelo: {MODELO}).")
    print("As linhas com 🔧 mostram as ferramentas que o agente decidiu usar.")
    print("Digite 'sair' para encerrar.\n")

    while True:
        pergunta = input("Você: ").strip()
        if pergunta.lower() in {"sair", "exit", "quit"}:
            break
        if not pergunta:
            continue
        try:
            resposta = chat.send_message(pergunta)
        except errors.APIError as e:
            # 503 = Gemini sobrecarregado; 429 = cota gratuita esgotada.
            # O chat continua aberto: dá para tentar a mesma pergunta de novo.
            print(f"\n⚠️  O Gemini não respondeu (erro {e.code}). Tente de novo em instantes.")
            print("    Se continuar, troque GEMINI_MODEL no .env (ex.: gemini-3.1-flash-lite).\n")
            continue
        print(f"\nAssistente: {resposta.text}\n")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):  # Ctrl+C ou fim da entrada: sai sem mostrar erro
        print("\nAté logo!")
