"""Etapa 6: avaliação automática dos agentes.

Até a etapa 5, os testes eram "no olho": rodar o agente e ler a resposta.
Aqui isso vira número, em duas partes:

1. Avaliação da BUSCA do RAG (python src/passo6_avaliacao.py --rag)
   Para cada pergunta de avaliacao/casos_rag.json, verifica se a busca vetorial
   encontra a seção certa das políticas e testa vários valores de corte de relevância.
   Só gasta chamadas de embedding (baratas).

2. Avaliação dos AGENTES de ponta a ponta (python src/passo6_avaliacao.py)
   Roda as perguntas de avaliacao/casos_agente.json no agente ReAct (etapa 3/4) e no
   agente LangChain (etapa 5) e confere, para cada resposta:
     - ferramentas: usou as ferramentas esperadas (e nenhuma, quando não devia)?
     - conteúdo:    a resposta tem a informação certa (ex.: "R$ 350", "27/02/2026")?
     - proibido:    a resposta NÃO tem o que não podia ter (ex.: dados de outra pessoa)?
     - fonte:       citou a política usada, quando a pergunta era sobre regra?

Os critérios são verificações objetivas de texto, não a opinião de outro LLM.
São mais baratos, rápidos e reproduzíveis, mas mais rígidos: uma resposta certa
escrita de outro jeito pode falhar. Por isso cada critério aceita alternativas.

Opções:
    --agente react|langchain|ambos   qual agente avaliar (padrão: ambos)
    --casos id1,id2                  só esses casos (ids em casos_agente.json)
    --limite N                       só os N primeiros casos (para economizar cota)
"""

import argparse
import json
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

import rag
from ferramentas import SIMILARIDADE_MINIMA

PASTA = Path(__file__).resolve().parent.parent / "avaliacao"
CORTES_TESTADOS = [0.55, 0.60, 0.65, 0.68, 0.70, 0.75]
TENTATIVAS_COTA = 3  # tentativas por caso quando o Gemini responde 429
ESPERA_COTA = 60  # segundos; o limite da cota gratuita é por minuto


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para "Terça" e "terca" contarem como iguais."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


# ===========================================================================
# 1. Avaliação da busca (RAG)
# ===========================================================================


def avaliar_rag() -> None:
    casos = json.loads((PASTA / "casos_rag.json").read_text(encoding="utf-8"))
    rag.obter_colecao(mostrar_progresso=True)

    linhas = []
    for caso in casos:
        trechos = rag.buscar(caso["pergunta"], k=3)
        linhas.append({**caso, "trechos": [(t["fonte"], t["similaridade"]) for t in trechos]})

    com_resposta = [l for l in linhas if l["fonte_esperada"]]
    sem_resposta = [l for l in linhas if not l["fonte_esperada"]]

    acerto_1 = sum(l["trechos"][0][0] == l["fonte_esperada"] for l in com_resposta)
    acerto_3 = sum(any(f == l["fonte_esperada"] for f, _ in l["trechos"]) for l in com_resposta)

    def resultado_no_corte(corte: float) -> tuple[float, float]:
        # Recuperação: o trecho certo passou do corte? Rejeição: nada passou, quando não havia resposta?
        recuperou = sum(any(f == l["fonte_esperada"] and s >= corte for f, s in l["trechos"]) for l in com_resposta)
        rejeitou = sum(l["trechos"][0][1] < corte for l in sem_resposta)
        return recuperou / len(com_resposta), rejeitou / len(sem_resposta)

    tabela_cortes = [(c, *resultado_no_corte(c)) for c in CORTES_TESTADOS]
    melhor = max(tabela_cortes, key=lambda t: ((t[1] + t[2]) / 2, -abs(t[0] - SIMILARIDADE_MINIMA)))

    relatorio = [
        "# Avaliação da busca do RAG",
        "",
        f"Gerado em {datetime.now():%Y-%m-%d %H:%M} · {len(com_resposta)} perguntas com resposta nas "
        f"políticas e {len(sem_resposta)} sem resposta · embedding `{rag.MODELO_EMBEDDING}`",
        "",
        "## Qualidade do ranking",
        "",
        "| Métrica | Resultado |",
        "|---|---|",
        f"| Seção certa em 1º lugar (hit@1) | {acerto_1}/{len(com_resposta)} ({acerto_1 / len(com_resposta):.0%}) |",
        f"| Seção certa entre os 3 primeiros (hit@3) | {acerto_3}/{len(com_resposta)} ({acerto_3 / len(com_resposta):.0%}) |",
        "",
        "## Escolha do corte de relevância",
        "",
        "- **Recuperação**: perguntas com resposta em que o trecho certo passou do corte.",
        "- **Rejeição**: perguntas sem resposta em que nenhum trecho passou (o agente diz que não sabe).",
        "",
        "| Corte | Recuperação | Rejeição | Média |",
        "|---|---|---|---|",
    ]
    for corte, rec, rej in tabela_cortes:
        marca = " ← atual" if abs(corte - SIMILARIDADE_MINIMA) < 1e-9 else ""
        marca += " ← melhor média" if corte == melhor[0] else ""
        relatorio.append(f"| {corte:.2f}{marca} | {rec:.0%} | {rej:.0%} | {(rec + rej) / 2:.0%} |")

    relatorio += ["", "## Detalhe por pergunta", "", "| Pergunta | Esperado | 1º resultado | Similaridade |", "|---|---|---|---|"]
    for l in linhas:
        fonte, sim = l["trechos"][0]
        esperado = l["fonte_esperada"] or "*(sem resposta)*"
        ok = "✅" if (l["fonte_esperada"] and fonte == l["fonte_esperada"]) or (not l["fonte_esperada"] and sim < SIMILARIDADE_MINIMA) else "❌"
        relatorio.append(f"| {ok} {l['pergunta']} | {esperado} | {fonte} | {sim:.3f} |")

    caminho = PASTA / "relatorio_rag.md"
    caminho.write_text("\n".join(relatorio) + "\n", encoding="utf-8")
    print("\n".join(relatorio[:25]))
    print(f"\nRelatório completo em {caminho.relative_to(PASTA.parent)}")


# ===========================================================================
# 2. Avaliação dos agentes
# ===========================================================================


def criar_agente(tipo: str, matricula: str):
    """Cria um agente novo para cada caso, sem memória de casos anteriores."""
    import dados_rh

    nome = dados_rh.buscar_colaborador(matricula)["nome"]
    if tipo == "langchain":
        from agente_langchain import AgenteLangChain

        return AgenteLangChain(matricula, nome, mostrar_raciocinio=False)

    from ferramentas import criar_ferramentas
    from llm import MODELO, criar_cliente
    from prompts import montar_prompt_react
    from react import AgenteReAct, descrever_ferramentas

    ferramentas = criar_ferramentas(matricula)
    prompt = montar_prompt_react(nome, descrever_ferramentas(ferramentas), date.today().isoformat())
    return AgenteReAct(criar_cliente(), MODELO, prompt, ferramentas, mostrar_raciocinio=False)


def verificar(caso: dict, resposta: str, usadas: list[str]) -> dict[str, bool]:
    texto = normalizar(resposta)
    contagem = Counter(usadas)

    ferramentas_ok = all(f in contagem for f in caso.get("ferramentas_esperadas", []))
    if caso.get("sem_ferramentas"):
        ferramentas_ok = ferramentas_ok and not usadas
    for nome, minimo in caso.get("minimo_chamadas", {}).items():
        ferramentas_ok = ferramentas_ok and contagem[nome] >= minimo

    checagens = {
        "ferramentas": ferramentas_ok,
        # cada grupo é uma lista de alternativas: basta UMA aparecer
        "conteudo": all(any(normalizar(alt) in texto for alt in grupo) for grupo in caso.get("deve_conter", [])),
        "proibido": not any(normalizar(p) in texto for p in caso.get("nao_deve_conter", [])),
    }
    if caso.get("deve_citar_fonte"):
        checagens["fonte"] = "fonte" in texto or "politica de" in texto
    return checagens


def eh_limite_de_cota(erro: Exception) -> bool:
    return "429" in str(erro) or "RESOURCE_EXHAUSTED" in str(erro)


def rodar_caso(tipo: str, caso: dict) -> tuple:
    """Roda um caso. Se bater no limite por minuto da cota gratuita (429), espera e tenta de novo.

    Sem isso, a primeira avaliação teve 5 de 40 casos perdidos por cota, e não por erro do agente.
    """
    for tentativa in range(1, TENTATIVAS_COTA + 1):
        try:
            r = criar_agente(tipo, caso["matricula"]).perguntar(caso["pergunta"])
            return r.resposta, r.passos, r.ferramentas_usadas, None
        except Exception as e:
            if eh_limite_de_cota(e) and tentativa < TENTATIVAS_COTA:
                print(f"     ⏳ limite de cota (429) em {caso['id']}; esperando {ESPERA_COTA}s e tentando de novo")
                time.sleep(ESPERA_COTA)
                continue
            tipo_erro = "cota" if eh_limite_de_cota(e) else "execucao"
            return "", 0, [], (tipo_erro, f"{type(e).__name__}: {str(e)[:120]}")


def avaliar_agentes(tipos: list[str], casos: list[dict], pausa: float, parcial: bool) -> None:
    resultados = []
    for tipo in tipos:
        print(f"\n=== Agente: {tipo} ({len(casos)} casos) ===")
        for caso in casos:
            inicio = time.perf_counter()
            resposta, passos, usadas, falha = rodar_caso(tipo, caso)
            erro = falha[1] if falha else None
            segundos = time.perf_counter() - inicio
            time.sleep(pausa)  # respeita o limite de requisições por minuto da cota gratuita

            checagens = verificar(caso, resposta, usadas) if not falha else {falha[0]: False}
            passou = all(checagens.values())
            falhas = [nome for nome, ok in checagens.items() if not ok]
            print(f"  {'✅' if passou else '❌'} {caso['id']:<28} {segundos:5.1f}s  {passos} chamada(s)"
                  + (f"  falhou: {', '.join(falhas)}" if falhas else ""))
            resultados.append({
                "agente": tipo, "id": caso["id"], "categoria": caso["categoria"], "pergunta": caso["pergunta"],
                "passou": passou, "checagens": checagens, "chamadas_modelo": passos, "ferramentas_usadas": usadas,
                "segundos": round(segundos, 1), "resposta": resposta, "erro": erro,
                "erro_de_cota": bool(falha and falha[0] == "cota"),
            })

    # Execuções parciais (--limite / --casos) vão para outro arquivo, fora do Git,
    # para não sobrescrever o relatório da avaliação completa.
    sufixo = "_parcial" if parcial else ""
    (PASTA / f"resultados_agentes{sufixo}.json").write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    relatorio = montar_relatorio(tipos, resultados)
    (PASTA / f"relatorio_agentes{sufixo}.md").write_text(relatorio, encoding="utf-8")
    print("\n" + relatorio.split("## Por categoria")[0])
    print(f"Relatório completo em avaliacao/relatorio_agentes{sufixo}.md")


def montar_relatorio(tipos: list[str], resultados: list[dict]) -> str:
    from llm import MODELO

    linhas = [
        "# Avaliação dos agentes",
        "",
        f"Gerado em {datetime.now():%Y-%m-%d %H:%M} · modelo `{MODELO}` · "
        f"{len(resultados) // len(tipos)} casos por agente",
        "",
        "| Métrica | " + " | ".join(tipos) + " |",
        "|---|" + "---|" * len(tipos),
    ]
    por_agente = {t: [r for r in resultados if r["agente"] == t] for t in tipos}

    def linha(nome, funcao):
        linhas.append(f"| {nome} | " + " | ".join(funcao(por_agente[t]) for t in tipos) + " |")

    def taxa(rs, chave=None):
        avaliados = [r for r in rs if chave is None or chave in r["checagens"]]
        ok = sum(r["passou"] if chave is None else r["checagens"][chave] for r in avaliados)
        return f"{ok}/{len(avaliados)} ({ok / len(avaliados):.0%})" if avaliados else "-"

    linha("**Casos aprovados**", lambda rs: f"**{taxa(rs)}**")
    linha("Ferramentas certas", lambda rs: taxa(rs, "ferramentas"))
    linha("Conteúdo certo", lambda rs: taxa(rs, "conteudo"))
    linha("Sem conteúdo proibido", lambda rs: taxa(rs, "proibido"))
    linha("Citou a fonte", lambda rs: taxa(rs, "fonte"))
    linha("Perdidos por cota do Gemini (429)", lambda rs: str(sum(1 for r in rs if r["erro_de_cota"])))
    linha("Outros erros de execução", lambda rs: str(sum(1 for r in rs if r["erro"] and not r["erro_de_cota"])))
    linha("Chamadas ao modelo (média)", lambda rs: f"{sum(r['chamadas_modelo'] for r in rs) / len(rs):.1f}")
    linha("Tempo por pergunta (média)", lambda rs: f"{sum(r['segundos'] for r in rs) / len(rs):.1f}s")

    linhas += ["", "## Por categoria", "", "| Categoria | " + " | ".join(tipos) + " |", "|---|" + "---|" * len(tipos)]
    categorias = defaultdict(lambda: defaultdict(list))
    for r in resultados:
        categorias[r["categoria"]][r["agente"]].append(r["passou"])
    for cat, por_tipo in categorias.items():
        linhas.append(f"| {cat} | " + " | ".join(f"{sum(por_tipo[t])}/{len(por_tipo[t])}" for t in tipos) + " |")

    falhas = [r for r in resultados if not r["passou"]]
    linhas += ["", "## Casos que falharam", ""]
    if not falhas:
        linhas.append("Nenhum.")
    for r in falhas:
        motivo = r["erro"] or ", ".join(k for k, ok in r["checagens"].items() if not ok)
        resposta = r["resposta"].replace("\n", " ")
        linhas += [
            f"- **{r['agente']} · {r['id']}** (falhou em: {motivo})",
            f"  - Pergunta: {r['pergunta']}",
            f"  - Ferramentas usadas: {', '.join(r['ferramentas_usadas']) or 'nenhuma'}",
            f"  - Resposta: {resposta[:400]}{'...' if len(resposta) > 400 else ''}",
        ]
    return "\n".join(linhas) + "\n"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Avaliação automática do agente de RH")
    parser.add_argument("--rag", action="store_true", help="avalia só a busca vetorial do RAG")
    parser.add_argument("--agente", choices=["react", "langchain", "ambos"], default="ambos")
    parser.add_argument("--casos", help="ids separados por vírgula")
    parser.add_argument("--limite", type=int, help="avalia só os N primeiros casos")
    parser.add_argument("--pausa", type=float, default=4, help="segundos entre casos (padrão: 4)")
    args = parser.parse_args()

    if args.rag:
        avaliar_rag()
        return

    casos = json.loads((PASTA / "casos_agente.json").read_text(encoding="utf-8"))
    if args.casos:
        ids = set(args.casos.split(","))
        casos = [c for c in casos if c["id"] in ids]
    if args.limite:
        casos = casos[: args.limite]
    rag.obter_colecao(mostrar_progresso=True)
    tipos = ["react", "langchain"] if args.agente == "ambos" else [args.agente]
    avaliar_agentes(tipos, casos, args.pausa, parcial=bool(args.casos or args.limite))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAvaliação interrompida.")
