"""Agente ReAct implementado do zero.

ReAct = Reason + Act (Yao et al., 2022). O modelo alterna entre:
    Pensamento  -> raciocina sobre o que falta
    Ação        -> pede para usar uma ferramenta
    Observação  -> recebe o resultado (quem escreve é o NOSSO código, não o modelo)
até escrever a "Resposta final".

Aqui não usamos o function calling do Gemini. O modelo só produz texto, e este
arquivo faz todo o trabalho de agente:
    1. mandar o histórico ao modelo e parar a geração antes de "Observação:"
    2. ler (parsear) o texto para achar a Ação ou a Resposta final
    3. executar a ferramenta e devolver o resultado como "Observação"
    4. repetir, com um limite de passos para não entrar em loop infinito
"""

import inspect
import json
import re
from dataclasses import dataclass, field
from typing import Callable

from google import genai
from google.genai import types

ROTULO_OBSERVACAO = "Observação:"


@dataclass
class Resultado:
    """O que o agente devolve. Os passos servem para depurar e, na etapa 6, para avaliar."""

    resposta: str
    passos: int
    ferramentas_usadas: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Funções auxiliares (puras, fáceis de testar sem chamar o LLM)
# ---------------------------------------------------------------------------


def funcao_original(funcao: Callable) -> Callable:
    """Remove o decorator mostrar_chamada da etapa 2. Aqui o próprio loop mostra as chamadas."""
    return getattr(funcao, "__wrapped__", funcao)


def descrever_ferramentas(ferramentas: list[Callable]) -> str:
    """Gera a descrição das ferramentas para o prompt, a partir da assinatura e da docstring."""
    blocos = []
    for funcao in ferramentas:
        f = funcao_original(funcao)
        assinatura = str(inspect.signature(f)).replace(" -> dict", "")
        doc = inspect.getdoc(f) or ""
        doc_indentado = "\n".join(("  " + linha) if linha else "" for linha in doc.splitlines())
        blocos.append(f"- {f.__name__}{assinatura}\n{doc_indentado}")
    return "\n".join(blocos)


def interpretar(texto: str) -> tuple[dict | None, str | None]:
    """Lê a saída do modelo e retorna (acao, resposta_final). No máximo um dos dois vem preenchido.

    Se o modelo escreveu uma Ação, ela tem prioridade: a resposta final só vale
    quando não há mais nada para executar.
    """
    posicao_acao = texto.find("Ação:")
    if posicao_acao != -1:
        inicio_json = texto.find("{", posicao_acao)
        if inicio_json != -1:
            try:
                # raw_decode lê um JSON e ignora o que vier depois (ex.: ``` de bloco de código)
                acao, _ = json.JSONDecoder().raw_decode(texto[inicio_json:])
                if isinstance(acao, dict) and "ferramenta" in acao:
                    # Tolerância: às vezes o modelo escreve {"ferramenta": "x", "pergunta": "..."}
                    # sem o campo "argumentos". Nesse caso, os outros campos viram os argumentos.
                    if "argumentos" not in acao:
                        extras = {k: v for k, v in acao.items() if k != "ferramenta"}
                        acao = {"ferramenta": acao["ferramenta"], "argumentos": extras}
                    return acao, None
            except json.JSONDecodeError:
                pass
        return {"invalida": True}, None

    encontrado = re.search(r"Resposta final:\s*(.*)", texto, re.DOTALL)
    if encontrado:
        return None, encontrado.group(1).strip()
    return None, None


def extrair_pensamento(texto: str) -> str:
    """Pega só o trecho do Pensamento, para mostrar no terminal."""
    encontrado = re.search(r"Pensamento:\s*(.*?)(?=Ação:|Resposta final:|$)", texto, re.DOTALL)
    return encontrado.group(1).strip() if encontrado else texto.strip()


def mensagem(papel: str, texto: str) -> types.Content:
    return types.Content(role=papel, parts=[types.Part(text=texto)])


# ---------------------------------------------------------------------------
# O agente
# ---------------------------------------------------------------------------


class AgenteReAct:
    def __init__(
        self,
        cliente: genai.Client,
        modelo: str,
        prompt_sistema: str,
        ferramentas: list[Callable],
        max_passos: int = 6,
        mostrar_raciocinio: bool = True,
    ):
        self.cliente = cliente
        self.modelo = modelo
        self.ferramentas = {funcao_original(f).__name__: funcao_original(f) for f in ferramentas}
        self.max_passos = max_passos
        self.mostrar = mostrar_raciocinio
        self.config = types.GenerateContentConfig(
            system_instruction=prompt_sistema,
            temperature=0.0,
            # O modelo para de gerar quando ia escrever "Observação:". Sem isso,
            # ele costuma INVENTAR o resultado da ferramenta e seguir em frente.
            stop_sequences=[ROTULO_OBSERVACAO],
        )
        # Memória entre perguntas: só pergunta e resposta final, sem os passos
        # intermediários. Economiza tokens e a resposta final já resume o que importa.
        self.historico: list[types.Content] = []

    def perguntar(self, pergunta: str) -> Resultado:
        rascunho = [mensagem("user", pergunta)]  # o "caderno" desta pergunta
        usadas: list[str] = []

        for passo in range(1, self.max_passos + 1):
            resposta_modelo = self.cliente.models.generate_content(
                model=self.modelo, contents=self.historico + rascunho, config=self.config
            )
            texto = (resposta_modelo.text or "").strip()
            rascunho.append(mensagem("model", texto))
            acao, resposta_final = interpretar(texto)

            if texto:
                self._log(f"\n  💭 [{passo}] {extrair_pensamento(texto)}")
            else:
                # Acontece de vez em quando: o Gemini devolve finish_reason=MALFORMED_RESPONSE
                # sem texto. Avisamos o modelo e ele continua no passo seguinte.
                self._log(f"\n  ⚠️  [{passo}] O modelo devolveu uma resposta vazia; pedindo para continuar.")

            if resposta_final is not None:
                self.historico += [mensagem("user", pergunta), mensagem("model", resposta_final)]
                return Resultado(resposta_final, passo, usadas)

            if not texto:
                observacao = {"erro": "Resposta vazia. Continue com 'Pensamento:' e depois 'Ação:' ou 'Resposta final:'."}
            elif acao is None or acao.get("invalida"):
                observacao = {
                    "erro": "Formato não reconhecido. Escreva 'Ação: {\"ferramenta\": ..., "
                    "\"argumentos\": {...}}' ou 'Resposta final: ...'."
                }
            else:
                nome = acao["ferramenta"]
                usadas.append(nome)
                self._log(f"  🔧 Ação: {nome}({acao.get('argumentos', {})})")
                observacao = self._executar(nome, acao.get("argumentos") or {})

            texto_obs = json.dumps(observacao, ensure_ascii=False)
            # No terminal mostra um resumo (trechos do RAG são longos); o modelo recebe tudo
            resumo = texto_obs if len(texto_obs) <= 300 else texto_obs[:300] + " (...)"
            self._log(f"  👁️  Observação: {resumo}")
            rascunho.append(mensagem("user", f"{ROTULO_OBSERVACAO} {texto_obs}"))

        desistencia = (
            "Desculpe, não consegui concluir a sua solicitação. "
            "Tente reformular a pergunta ou fale com o RH em rh@technova.exemplo."
        )
        return Resultado(desistencia, self.max_passos, usadas)

    def _executar(self, nome: str, argumentos: dict) -> dict:
        """Executa a ferramenta. Qualquer problema vira uma Observação de erro, nunca uma exceção."""
        funcao = self.ferramentas.get(nome)
        if funcao is None:
            return {"erro": f"Ferramenta '{nome}' não existe. Opções: {', '.join(self.ferramentas)}."}
        try:
            return funcao(**argumentos)
        except TypeError as e:  # argumento faltando, sobrando ou com nome errado
            return {"erro": f"Argumentos inválidos para {nome}: {e}"}
        except Exception as e:
            return {"erro": f"Falha ao executar {nome}: {type(e).__name__}"}

    def _log(self, texto: str) -> None:
        if self.mostrar:
            print(texto)
