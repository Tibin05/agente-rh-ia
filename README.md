# Agente de RH com IA

Assistente de RH para uma empresa fictícia (TechNova) que responde dúvidas de colaboradores
sobre férias, benefícios e políticas internas. Ele usa um LLM (Google Gemini), um loop de
raciocínio **ReAct**, ferramentas que chamam **APIs REST** e busca em documentos com **RAG**.

> Projeto em construção. Cada etapa é adicionada em um commit separado.

## Etapas

- [x] 1. Conversa com o Gemini usando prompt estruturado
- [x] 2. Ferramentas (APIs REST) com function calling
- [x] 3. Loop ReAct implementado do zero
- [ ] 4. RAG com as políticas de RH (embeddings + busca vetorial)
- [ ] 5. Versão com LangChain para comparação
- [ ] 6. Avaliação automática (casos de teste)

## Como rodar

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

copy .env.example .env          # depois cole sua chave do Gemini no .env
python src/passo1_chat.py          # etapa 1: só conversa
python src/passo2_ferramentas.py   # etapa 2: conversa + ferramentas (matrículas 1001, 1002, 1003)
python src/passo3_react.py         # etapa 3: agente ReAct mostrando o raciocínio
```

A chave do Gemini é gratuita e pode ser criada no [Google AI Studio](https://aistudio.google.com/apikey).

## Etapa 2: ferramentas (function calling)

O assistente deixa de só conversar e passa a **agir**. Cada ferramenta é uma função Python.
O SDK lê o nome, os parâmetros e a docstring dela e envia ao Gemini como descrição. O modelo
não executa nada: ele **pede** a chamada, o código executa e o resultado volta para o modelo
escrever a resposta.

```
Colaborador: "Gastei 85 euros num táxi. Quanto dá em reais?"
  🔧 converter_moeda(valor=85, moeda_origem='EUR', moeda_destino='BRL')
     ↳ {'valor_convertido': '514.79 BRL', 'cotacao': 6.0563, 'data_cotacao': '2026-11-30', ...}
Assistente: 85,00 EUR equivalem a R$ 514,79, pela cotação do Banco Central Europeu de 30/11/2026...
```

| Ferramenta | Fonte | Para quê |
|---|---|---|
| `consultar_saldo_ferias` | Sistema de RH simulado ([src/dados_rh.py](src/dados_rh.py)) | Saldo, período aquisitivo e férias agendadas |
| `buscar_endereco_por_cep` | API REST [ViaCEP](https://viacep.com.br) | Atualização de endereço no cadastro |
| `converter_moeda` | API REST [Frankfurter](https://frankfurter.dev) (cotações do BCE) | Reembolso de despesas em moeda estrangeira |

**Decisões de projeto**

- **O modelo não escolhe de quem são os dados.** `consultar_saldo_ferias` não recebe matrícula
  como parâmetro: ela usa a matrícula de quem fez login. Mesmo que alguém peça "as férias da
  matrícula 1003", o modelo não tem como consultar outra pessoa. A proteção está no código,
  não só no prompt.
- **Erros viram respostas, não exceções.** CEP inválido, moeda inexistente ou API fora do ar
  retornam `{"erro": "..."}`. O modelo lê isso e explica o problema ao colaborador.
- **Timeout e novas tentativas.** As chamadas HTTP têm timeout de 10 s, e o cliente do Gemini
  tenta de novo em caso de 429/503 (sobrecarga ou limite de uso).
- **Chamadas visíveis.** Cada uso de ferramenta aparece no terminal (🔧), o que facilita
  depurar e mostrar o raciocínio do agente.

Nesta etapa quem faz o vai-e-volta entre o modelo e as ferramentas é o SDK do Gemini
(*automatic function calling*). Na etapa 3 esse loop será escrito do zero, no padrão ReAct.

## Etapa 3: agente ReAct feito do zero

ReAct (*Reason + Act*, [Yao et al., 2022](https://arxiv.org/abs/2210.03629)) faz o modelo
alternar entre **pensar** e **agir**. Nesta etapa o Gemini **não** recebe as ferramentas pelo
function calling: ele só escreve texto, e o loop em [src/react.py](src/react.py) faz o trabalho
de agente.

```
Você: Gastei 120 dólares e 50 euros numa viagem a trabalho. Quanto dá no total em reais?
  💭 [1] preciso converter 120 USD para BRL e depois 50 EUR para BRL, somando os valores.
  🔧 Ação: converter_moeda({'valor': 120, 'moeda_origem': 'USD'})
  👁️  Observação: {"valor_convertido": "667.12 BRL", "data_cotacao": "2026-11-30", ...}
  💭 [2] agora preciso converter 50 EUR para BRL.
  🔧 Ação: converter_moeda({'valor': 50, 'moeda_origem': 'EUR'})
  👁️  Observação: {"valor_convertido": "302.81 BRL", "data_cotacao": "2026-11-30", ...}
  💭 [3] já tenho o que preciso para responder.
Assistente: US$ 120,00 equivalem a R$ 667,12 e 50,00 EUR a R$ 302,81, num total de R$ 969,93...
   (3 passo(s), ferramentas: converter_moeda, converter_moeda)
```

**Como o loop funciona**

1. Envia ao modelo o histórico e o "caderno" da pergunta atual.
2. Usa `stop_sequences=["Observação:"]` para o modelo **parar antes de inventar** o resultado
   da ferramenta.
3. Faz o parse do texto: encontra `Ação: {json}` ou `Resposta final:`.
4. Executa a ferramenta e devolve o resultado como `Observação:`. Erros (ferramenta
   inexistente, argumento errado, JSON inválido) também viram Observação, e o modelo
   tenta corrigir.
5. Repete até a resposta final, com limite de 6 passos contra loops infinitos.

**Decisões de projeto**

- **Descrição das ferramentas gerada do código.** O prompt é montado a partir da assinatura e
  da docstring de cada função (`inspect`), então código e prompt nunca ficam desatualizados
  um em relação ao outro.
- **Memória enxuta.** Entre perguntas, guarda só a pergunta e a resposta final, sem os passos
  intermediários. Economiza tokens.
- **`temperature=0`**, para o formato do texto ser o mais previsível possível.
- **Funções puras e testáveis.** `interpretar()` e `descrever_ferramentas()` não chamam o LLM
  e podem ser testadas sozinhas.

**Etapa 2 × etapa 3:** a etapa 2 é o que se usa em produção (function calling nativo é mais
robusto). A etapa 3 mostra o que acontece por baixo, inclusive o que frameworks como o
LangChain automatizam.
