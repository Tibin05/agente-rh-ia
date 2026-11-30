"""Etapa 5: o mesmo agente, construído com LangChain.

Mesmas ferramentas (APIs REST, sistema de RH, RAG) e mesmos prompts das etapas
anteriores. A diferença está no loop do agente: em vez do react.py escrito à mão,
quem orquestra é o create_agent do LangChain (que roda sobre o LangGraph).

Como rodar (na pasta do projeto):
    python src/passo5_langchain.py
"""

import sys

import rag
from agente_langchain import AgenteLangChain
from llm import MODELO
from passo2_ferramentas import fazer_login


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # emojis no terminal do Windows

    rag.obter_colecao(mostrar_progresso=True)  # garante o índice do RAG antes da conversa
    matricula, colaborador = fazer_login()
    agente = AgenteLangChain(matricula, colaborador["nome"])

    print(f"\nOlá, {colaborador['nome']}! Agente de RH com LangChain (modelo: {MODELO}).")
    print("🔧 = ferramenta chamada   👁️  = resultado. Digite 'sair' para encerrar.\n")

    while True:
        pergunta = input("Você: ").strip()
        if pergunta.lower() in {"sair", "exit", "quit"}:
            break
        if not pergunta:
            continue
        try:
            resultado = agente.perguntar(pergunta)
        except Exception as e:  # o LangChain embrulha os erros do Gemini em tipos próprios
            print(f"\n⚠️  O agente não conseguiu responder ({type(e).__name__}). Tente de novo.\n")
            continue
        ferramentas_usadas = ", ".join(resultado.ferramentas_usadas) or "nenhuma"
        print(f"\nAssistente: {resultado.resposta}")
        print(f"   ({resultado.passos} chamada(s) ao modelo, ferramentas: {ferramentas_usadas})\n")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):  # Ctrl+C ou fim da entrada: sai sem mostrar erro
        print("\nAté logo!")
