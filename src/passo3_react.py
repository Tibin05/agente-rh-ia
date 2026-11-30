"""Etapa 3: o mesmo assistente, agora com o loop ReAct escrito do zero.

Na etapa 2, o SDK do Gemini fazia o vai-e-volta com as ferramentas por baixo dos
panos. Aqui o modelo só escreve texto (Pensamento / Ação / Resposta final) e o
nosso código, em react.py, faz o resto. Você vê cada passo do raciocínio.

Como rodar (na pasta do projeto):
    python src/passo3_react.py

Perguntas boas para ver vários passos:
    "Gastei 120 dólares e 50 euros numa viagem. Quanto dá no total em reais?"
    "Tenho férias suficientes para tirar 20 dias?"
"""

import sys
from datetime import date

from google.genai import errors

from ferramentas import criar_ferramentas
from llm import MODELO, criar_cliente
from passo2_ferramentas import fazer_login
from prompts import montar_prompt_react
from react import AgenteReAct, descrever_ferramentas


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # emojis no terminal do Windows

    cliente = criar_cliente()
    matricula, colaborador = fazer_login()
    ferramentas = criar_ferramentas(matricula)

    agente = AgenteReAct(
        cliente=cliente,
        modelo=MODELO,
        prompt_sistema=montar_prompt_react(
            colaborador["nome"], descrever_ferramentas(ferramentas), date.today().isoformat()
        ),
        ferramentas=ferramentas,
    )

    print(f"\nOlá, {colaborador['nome']}! Agente ReAct de RH (modelo: {MODELO}).")
    print("💭 = pensamento   🔧 = ação   👁️  = observação. Digite 'sair' para encerrar.\n")

    while True:
        pergunta = input("Você: ").strip()
        if pergunta.lower() in {"sair", "exit", "quit"}:
            break
        if not pergunta:
            continue
        try:
            resultado = agente.perguntar(pergunta)
        except errors.APIError as e:
            print(f"\n⚠️  O Gemini não respondeu (erro {e.code}). Tente de novo em instantes.\n")
            continue
        ferramentas_usadas = ", ".join(resultado.ferramentas_usadas) or "nenhuma"
        print(f"\nAssistente: {resultado.resposta}")
        print(f"   ({resultado.passos} passo(s), ferramentas: {ferramentas_usadas})\n")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):  # Ctrl+C ou fim da entrada: sai sem mostrar erro
        print("\nAté logo!")
