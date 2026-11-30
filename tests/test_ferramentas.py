"""Testes das ferramentas. As APIs externas são simuladas (mock), então os testes
não dependem de internet nem de a cotação do dia."""

from datetime import date

import pytest
import requests

import ferramentas
from react import funcao_original


class RespostaFalsa:
    def __init__(self, dados, status=200):
        self._dados, self.status_code = dados, status

    def json(self):
        return self._dados

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture
def sem_print(monkeypatch):
    """O decorator mostrar_chamada imprime; nos testes isso só polui a saída."""
    monkeypatch.setattr("builtins.print", lambda *a, **k: None)


# --- CEP -------------------------------------------------------------------


def test_cep_com_formato_invalido_nem_chama_a_api(monkeypatch, sem_print):
    def nao_deveria_chamar(*a, **k):
        raise AssertionError("não deveria chamar a API")

    monkeypatch.setattr(ferramentas.requests, "get", nao_deveria_chamar)
    assert "inválido" in ferramentas.buscar_endereco_por_cep("123")["erro"]


def test_cep_encontrado(monkeypatch, sem_print):
    dados = {"cep": "01310-100", "logradouro": "Avenida Paulista", "bairro": "Bela Vista",
             "localidade": "São Paulo", "uf": "SP"}
    monkeypatch.setattr(ferramentas.requests, "get", lambda *a, **k: RespostaFalsa(dados))
    resultado = ferramentas.buscar_endereco_por_cep("01310-100")
    assert resultado == {"cep": "01310-100", "logradouro": "Avenida Paulista",
                         "bairro": "Bela Vista", "cidade": "São Paulo", "uf": "SP"}


def test_cep_inexistente(monkeypatch, sem_print):
    monkeypatch.setattr(ferramentas.requests, "get", lambda *a, **k: RespostaFalsa({"erro": "true"}))
    assert "não encontrado" in ferramentas.buscar_endereco_por_cep("99999999")["erro"]


def test_api_de_cep_fora_do_ar(monkeypatch, sem_print):
    def timeout(*a, **k):
        raise requests.Timeout()

    monkeypatch.setattr(ferramentas.requests, "get", timeout)
    assert "indisponível" in ferramentas.buscar_endereco_por_cep("01310100")["erro"]


# --- Moeda -----------------------------------------------------------------


def test_converter_moeda(monkeypatch, sem_print):
    dados = {"amount": 1.0, "base": "USD", "date": "2026-11-30", "rates": {"BRL": 5.5}}
    monkeypatch.setattr(ferramentas.requests, "get", lambda *a, **k: RespostaFalsa(dados))
    resultado = ferramentas.converter_moeda(100, "usd")
    assert resultado["valor_convertido"] == "550.00 BRL"
    assert resultado["data_cotacao"] == "2026-11-30"


def test_moeda_inexistente(monkeypatch, sem_print):
    monkeypatch.setattr(ferramentas.requests, "get", lambda *a, **k: RespostaFalsa({}, status=404))
    assert "erro" in ferramentas.converter_moeda(10, "XYZ")


def test_mesma_moeda_nao_chama_a_api(sem_print):
    assert ferramentas.converter_moeda(10, "BRL", "BRL")["valor_convertido"] == 10


# --- Férias e segurança ----------------------------------------------------


def saldo_de(matricula: str) -> dict:
    ferramentas_do_usuario = {funcao_original(f).__name__: funcao_original(f)
                              for f in ferramentas.criar_ferramentas(matricula)}
    return ferramentas_do_usuario["consultar_saldo_ferias"]()


def test_ferramenta_de_ferias_nao_aceita_matricula():
    # Decisão de segurança: o modelo não tem como escolher de quem são os dados
    import inspect

    funcoes = {funcao_original(f).__name__: funcao_original(f) for f in ferramentas.criar_ferramentas("1001")}
    assert list(inspect.signature(funcoes["consultar_saldo_ferias"]).parameters) == []


def test_cada_sessao_so_ve_os_proprios_dados():
    assert saldo_de("1001")["nome"] == "Ana Souza"
    assert saldo_de("1003")["nome"] == "Carla Mendes"


def fixar_hoje(monkeypatch, dia: date):
    class DataFixa(date):
        @classmethod
        def today(cls):
            return dia

    monkeypatch.setattr(ferramentas, "date", DataFixa)


def test_prazo_do_abono_ainda_aberto(monkeypatch):
    fixar_hoje(monkeypatch, date(2026, 2, 27))  # último dia: 15 dias antes de 14/03/2026
    saldo = saldo_de("1001")
    assert saldo["prazo_para_pedir_abono"] == "2026-02-27"
    assert saldo["abono_ainda_pode_ser_pedido"] is True


def test_prazo_do_abono_encerrado(monkeypatch):
    fixar_hoje(monkeypatch, date(2026, 2, 28))
    assert saldo_de("1001")["abono_ainda_pode_ser_pedido"] is False


# --- RAG (com a busca simulada) --------------------------------------------


def test_trechos_abaixo_do_corte_sao_descartados(monkeypatch, sem_print):
    trechos = [{"fonte": "A", "similaridade": 0.80}, {"fonte": "B", "similaridade": 0.60}]
    monkeypatch.setattr(ferramentas.rag, "buscar", lambda pergunta, k: trechos)
    assert [t["fonte"] for t in ferramentas.buscar_politicas("x")["trechos"]] == ["A"]


def test_sem_trecho_relevante_avisa_para_nao_inventar(monkeypatch, sem_print):
    monkeypatch.setattr(ferramentas.rag, "buscar", lambda pergunta, k: [{"fonte": "A", "similaridade": 0.5}])
    resultado = ferramentas.buscar_politicas("tem estacionamento?")
    assert resultado["trechos"] == []
    assert "Não invente" in resultado["aviso"]
