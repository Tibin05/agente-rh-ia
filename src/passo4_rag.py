"""Etapa 4: RAG. O agente passa a consultar as políticas de RH da empresa.

Os documentos ficam em docs/politicas/. Na primeira execução eles são divididos em
trechos, transformados em embeddings e guardados no Chroma (pasta chroma_db/).
Nas próximas, o índice é reaproveitado, a não ser que algum documento tenha mudado.

Como rodar (na pasta do projeto):
    python src/passo4_rag.py           # agente ReAct completo, agora com buscar_politicas
    python src/passo4_rag.py --busca   # só a busca: mostra os trechos encontrados e a
                                       # similaridade, sem o LLM gerar resposta

Perguntas boas para testar:
    "Posso vender minhas férias? Quantos dias eu teria para vender?"
    "Qual o limite para hotel numa viagem a trabalho?"
    "Posso trabalhar de Portugal por duas semanas?"
"""

import sys

from google.genai import errors

import rag
from ferramentas import SIMILARIDADE_MINIMA


def modo_busca() -> None:
    """Mostra o 'R' do RAG isolado: o que a busca vetorial encontra para cada pergunta."""
    print("Modo busca: digite uma pergunta para ver os trechos encontrados. 'sair' encerra.")
    print(f"Trechos com similaridade abaixo de {SIMILARIDADE_MINIMA} são descartados pelo agente.\n")
    while True:
        pergunta = input("Pergunta: ").strip()
        if pergunta.lower() in {"sair", "exit", "quit"}:
            break
        if not pergunta:
            continue
        try:
            trechos = rag.buscar(pergunta, k=3)
        except errors.APIError as e:
            print(f"⚠️  O Gemini não respondeu (erro {e.code}). Tente de novo.\n")
            continue
        for i, t in enumerate(trechos, 1):
            passou = t["similaridade"] >= SIMILARIDADE_MINIMA
            marca = "✅ vai para o agente" if passou else "❌ descartado (pouco relevante)"
            print(f"\n  {i}. [{t['similaridade']:.3f}] {t['fonte']}  {marca}")
            print("     " + t["texto"].replace("\n", "\n     "))
        if all(t["similaridade"] < SIMILARIDADE_MINIMA for t in trechos):
            print("\n  → Nenhum trecho passou do corte: o agente vai dizer que não encontrou e indicar o RH.")
        print()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # emojis no terminal do Windows

    rag.obter_colecao(mostrar_progresso=True)  # indexa agora, se precisar, em vez de no meio da conversa
    print(f"Base de conhecimento pronta: {rag.obter_colecao().count()} trechos indexados.\n")

    if "--busca" in sys.argv:
        modo_busca()
    else:
        # O agente é o mesmo da etapa 3: a ferramenta buscar_politicas já está na lista
        import passo3_react

        passo3_react.main()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):  # Ctrl+C ou fim da entrada: sai sem mostrar erro
        print("\nAté logo!")
