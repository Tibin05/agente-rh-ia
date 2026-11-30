"""RAG (Retrieval-Augmented Generation) sobre as políticas de RH.

O problema: o LLM não conhece as regras da TechNova. A solução do RAG é buscar
os trechos relevantes dos documentos e entregá-los ao modelo junto com a pergunta.

Pipeline:
    INDEXAÇÃO (uma vez, ou quando os documentos mudam)
        documentos .md -> chunks (pedaços) -> embeddings (vetores) -> Chroma
    BUSCA (a cada pergunta)
        pergunta -> embedding -> Chroma acha os chunks mais parecidos -> trechos + fonte

Um embedding é uma lista de números (aqui, 768) que representa o SIGNIFICADO de um texto.
Textos com significado parecido têm vetores próximos, mesmo usando palavras diferentes:
"posso vender minhas férias?" fica perto de "abono pecuniário".
"""

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import chromadb
from google.genai import types

from llm import criar_cliente

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DOCUMENTOS = RAIZ / "docs" / "politicas"
PASTA_BANCO = RAIZ / "chroma_db"  # gerado localmente, está no .gitignore

MODELO_EMBEDDING = "gemini-embedding-001"
DIMENSOES = 768  # o modelo aceita até 3072; 768 é mais leve e suficiente aqui
NOME_COLECAO = "politicas_rh"
TAMANHO_MAXIMO_CHUNK = 1200  # caracteres
LOTE_EMBEDDINGS = 50  # quantos textos mandar por chamada à API


@dataclass
class Chunk:
    id: str
    texto: str
    documento: str  # título do documento, ex.: "Política de Férias"
    secao: str  # título da seção, ex.: "Abono pecuniário (vender férias)"
    arquivo: str


# ---------------------------------------------------------------------------
# 1. Chunking: dividir os documentos em pedaços
# ---------------------------------------------------------------------------


def dividir_em_chunks(arquivo: Path) -> list[Chunk]:
    """Divide um Markdown em chunks, um por seção (##).

    Dividir por seção, e não a cada N caracteres, mantém cada regra inteira num
    pedaço só. Cada chunk também recebe o título do documento e da seção no
    início do texto, o que ajuda a busca: o trecho "até 10 dias" sozinho não diz
    nada, mas "Política de Férias > Abono pecuniário: até 10 dias" diz.
    """
    conteudo = arquivo.read_text(encoding="utf-8")
    titulo = re.search(r"^# (.+)$", conteudo, re.MULTILINE)
    documento = titulo.group(1).strip() if titulo else arquivo.stem

    chunks = []
    # Cada parte começa com "## Título da seção"; a parte antes da primeira seção é a introdução
    for parte in re.split(r"^(?=## )", conteudo, flags=re.MULTILINE)[1:]:
        linhas = parte.strip().splitlines()
        secao = linhas[0].removeprefix("## ").strip()
        corpo = "\n".join(linhas[1:]).strip()

        for i, pedaco in enumerate(_quebrar_texto_longo(corpo)):
            chunks.append(
                Chunk(
                    id=f"{arquivo.stem}::{_slug(secao)}::{i}",
                    texto=f"{documento} > {secao}\n\n{pedaco}",
                    documento=documento,
                    secao=secao,
                    arquivo=arquivo.name,
                )
            )
    return chunks


def _quebrar_texto_longo(texto: str) -> list[str]:
    """Se uma seção passar do limite, quebra por parágrafos (sem cortar frases no meio)."""
    if len(texto) <= TAMANHO_MAXIMO_CHUNK:
        return [texto]
    pedacos, atual = [], ""
    for paragrafo in texto.split("\n\n"):
        if atual and len(atual) + len(paragrafo) > TAMANHO_MAXIMO_CHUNK:
            pedacos.append(atual.strip())
            atual = ""
        atual += paragrafo + "\n\n"
    if atual.strip():
        pedacos.append(atual.strip())
    return pedacos


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")


def carregar_chunks() -> list[Chunk]:
    return [c for arquivo in sorted(PASTA_DOCUMENTOS.glob("*.md")) for c in dividir_em_chunks(arquivo)]


# ---------------------------------------------------------------------------
# 2. Embeddings: transformar texto em vetores
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _cliente():
    return criar_cliente()


def gerar_embeddings(textos: list[str], tipo: str) -> list[list[float]]:
    """tipo = "RETRIEVAL_DOCUMENT" para os chunks ou "RETRIEVAL_QUERY" para a pergunta.

    O modelo gera vetores um pouco diferentes para cada caso, o que melhora a busca:
    uma pergunta curta e um parágrafo de regra ficam mais bem alinhados.
    """
    vetores = []
    for inicio in range(0, len(textos), LOTE_EMBEDDINGS):
        resposta = _cliente().models.embed_content(
            model=MODELO_EMBEDDING,
            contents=textos[inicio : inicio + LOTE_EMBEDDINGS],
            config=types.EmbedContentConfig(task_type=tipo, output_dimensionality=DIMENSOES),
        )
        vetores += [e.values for e in resposta.embeddings]
    return vetores


# ---------------------------------------------------------------------------
# 3. Banco vetorial (Chroma)
# ---------------------------------------------------------------------------


def _assinatura(chunks: list[Chunk]) -> str:
    """Hash do conteúdo + modelo. Se um documento mudar, a assinatura muda e o índice é refeito."""
    base = MODELO_EMBEDDING + str(DIMENSOES) + "".join(c.id + c.texto for c in chunks)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


@lru_cache(maxsize=1)
def obter_colecao(mostrar_progresso: bool = False):
    """Abre a coleção do Chroma, (re)indexando os documentos só quando eles mudaram."""
    banco = chromadb.PersistentClient(path=str(PASTA_BANCO))
    chunks = carregar_chunks()
    assinatura = _assinatura(chunks)

    try:
        colecao = banco.get_collection(NOME_COLECAO)
        if colecao.metadata.get("assinatura") == assinatura:
            return colecao  # índice em dia: não gasta nenhuma chamada de embedding
        banco.delete_collection(NOME_COLECAO)
    except Exception:
        pass  # coleção ainda não existe

    if mostrar_progresso:
        print(f"Indexando {len(chunks)} trechos de {len(set(c.arquivo for c in chunks))} documentos...")

    colecao = banco.create_collection(
        NOME_COLECAO,
        # "cosine" = similaridade de cosseno, a medida padrão para embeddings de texto
        metadata={"hnsw:space": "cosine", "assinatura": assinatura},
        embedding_function=None,  # os embeddings vêm do Gemini, não do modelo padrão do Chroma
    )
    colecao.add(
        ids=[c.id for c in chunks],
        documents=[c.texto for c in chunks],
        embeddings=gerar_embeddings([c.texto for c in chunks], "RETRIEVAL_DOCUMENT"),
        metadatas=[{"documento": c.documento, "secao": c.secao, "arquivo": c.arquivo} for c in chunks],
    )
    return colecao


def buscar(pergunta: str, k: int = 3) -> list[dict]:
    """Retorna os k trechos mais parecidos com a pergunta, do mais para o menos relevante."""
    colecao = obter_colecao()
    vetor = gerar_embeddings([pergunta], "RETRIEVAL_QUERY")[0]
    resultado = colecao.query(query_embeddings=[vetor], n_results=k)

    trechos = []
    for texto, meta, distancia in zip(
        resultado["documents"][0], resultado["metadatas"][0], resultado["distances"][0]
    ):
        trechos.append(
            {
                "fonte": f"{meta['documento']} > {meta['secao']}",
                "arquivo": meta["arquivo"],
                # distância de cosseno vai de 0 (idêntico) a 2; similaridade = 1 - distância
                "similaridade": round(1 - distancia, 3),
                "texto": texto.split("\n\n", 1)[-1],  # sem o cabeçalho, que já está em "fonte"
            }
        )
    return trechos
