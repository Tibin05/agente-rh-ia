"""O mesmo agente de RH, agora construído com LangChain.

Compare com react.py: lá, o loop Pensamento -> Ação -> Observação, o parser,
o tratamento de erros e a memória foram escritos à mão (cerca de 200 linhas).
Aqui, o create_agent do LangChain faz tudo isso:
    - envia as ferramentas ao modelo (function calling nativo do Gemini)
    - executa as ferramentas que o modelo pedir e devolve o resultado
    - repete até o modelo responder sem pedir ferramentas
    - guarda o histórico da conversa (checkpointer)

As ferramentas e os prompts são os MESMOS das etapas anteriores. Só a
"orquestração" muda, o que torna a comparação justa.
"""

import os

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver

from ferramentas import criar_ferramentas
from llm import MODELO
from prompts import montar_prompt_com_ferramentas
from react import Resultado, funcao_original


class AgenteLangChain:
    def __init__(self, matricula: str, nome_colaborador: str, mostrar_raciocinio: bool = True):
        self.mostrar = mostrar_raciocinio

        modelo = ChatGoogleGenerativeAI(
            model=MODELO,
            api_key=os.environ["GEMINI_API_KEY"],  # carregada do .env pelo llm.py
            retries=4,  # novas tentativas em 429/503, como no llm.py
        )

        # funcao_original tira o decorator que imprime as chamadas (etapa 2):
        # aqui quem mostra os passos é o stream do LangChain, logo abaixo.
        ferramentas = [funcao_original(f) for f in criar_ferramentas(matricula)]

        self.agente = create_agent(
            model=modelo,
            tools=ferramentas,  # funções Python comuns: o LangChain lê a docstring e os tipos
            system_prompt=montar_prompt_com_ferramentas(nome_colaborador),
            checkpointer=InMemorySaver(),  # memória da conversa, separada por thread_id
        )
        self.config = {"configurable": {"thread_id": f"sessao-{matricula}"}}

    def perguntar(self, pergunta: str) -> Resultado:
        entrada = {"messages": [{"role": "user", "content": pergunta}]}
        passos, usadas, resposta = 0, [], ""

        # stream_mode="updates" devolve cada etapa do grafo assim que ela termina:
        # o nó "model" (o LLM decidiu algo) e o nó "tools" (uma ferramenta rodou).
        for atualizacao in self.agente.stream(entrada, self.config, stream_mode="updates"):
            for no, dados in atualizacao.items():
                for mensagem in (dados or {}).get("messages", []):
                    if isinstance(mensagem, AIMessage):
                        passos += 1
                        for chamada in mensagem.tool_calls:
                            usadas.append(chamada["name"])
                            self._log(f"  🔧 [{passos}] {chamada['name']}({chamada['args']})")
                        if not mensagem.tool_calls:
                            resposta = mensagem.text
                    elif isinstance(mensagem, ToolMessage):
                        conteudo = str(mensagem.content)
                        resumo = conteudo if len(conteudo) <= 300 else conteudo[:300] + " (...)"
                        self._log(f"  👁️  {resumo}")

        return Resultado(resposta.strip(), passos, usadas)

    def _log(self, texto: str) -> None:
        if self.mostrar:
            print(texto)
