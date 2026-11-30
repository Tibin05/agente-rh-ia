# Agente de RH com IA

Assistente de RH para uma empresa fictícia (TechNova) que responde dúvidas de colaboradores
sobre férias, benefícios e políticas internas. Ele usa um LLM (Google Gemini), um loop de
raciocínio **ReAct**, ferramentas que chamam **APIs REST** e busca em documentos com **RAG**.

> Projeto em construção. Cada etapa é adicionada em um commit separado.

## Etapas

- [x] 1. Conversa com o Gemini usando prompt estruturado
- [x] 2. Ferramentas (APIs REST) com function calling
- [x] 3. Loop ReAct implementado do zero
- [x] 4. RAG com as políticas de RH (embeddings + busca vetorial)
- [x] 5. Versão com LangChain para comparação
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
python src/passo4_rag.py           # etapa 4: agente ReAct + RAG nas políticas de RH
python src/passo4_rag.py --busca   # etapa 4: só a busca vetorial, com a similaridade
python src/passo5_langchain.py      # etapa 5: o mesmo agente, com LangChain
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

## Etapa 4: RAG nas políticas de RH

O agente passa a consultar as políticas da empresa (fictícias) em [docs/politicas/](docs/politicas/):
férias, benefícios, home office, reembolso, jornada e licenças.

```
INDEXAÇÃO   documentos .md → chunks por seção → embeddings (gemini-embedding-001, 768 dim) → Chroma
BUSCA       pergunta → embedding → 3 trechos mais próximos (cosseno) → filtro de relevância → agente
```

```
Você: Posso vender minhas férias? Quantos dias eu teria para vender?
  🔧 Ação: buscar_politicas({'pergunta': 'posso vender férias e qual o limite de dias'})
  👁️  Observação: {"trechos": [{"fonte": "Política de Férias > Abono pecuniário (vender férias)", "similaridade": 0.767, ...
  🔧 Ação: consultar_saldo_ferias({})
  👁️  Observação: {..., "prazo_para_pedir_abono": "2026-02-27", "abono_ainda_pode_ser_pedido": false}
Assistente: Você pode vender até 10 dias das suas férias, conforme a política da empresa. No entanto,
o seu prazo para solicitar o abono pecuniário encerrou em 27/02/2026, portanto não é mais possível
vender o saldo atual (Fonte: Política de Férias).
```

A busca é **semântica**, não por palavra-chave: *"Posso trabalhar de Portugal?"* encontra a
seção sobre trabalhar de "outro país", e *"folga quando meu filho nascer"* encontra
"licença-paternidade".

**Decisões de projeto**

- **Chunks por seção do Markdown**, não por número fixo de caracteres, para cada regra ficar
  inteira num pedaço. Cada chunk recebe o título do documento e da seção no início
  (*"Política de Férias > Abono pecuniário"*), o que dá contexto ao embedding.
- **`task_type` diferente para documento e pergunta** (`RETRIEVAL_DOCUMENT` × `RETRIEVAL_QUERY`),
  como recomenda a documentação do Gemini.
- **Corte de relevância calibrado com dados.** A busca vetorial sempre devolve os trechos
  *mais parecidos*, mesmo quando nenhum é relevante. Perguntas com resposta nas políticas
  tiveram similaridade de 0,70 a 0,79 no 1º resultado; perguntas sem resposta
  (*"tem estacionamento?"*, *"qual a capital da França?"*) ficaram entre 0,50 e 0,63.
  O corte começou em 0,60, mas um teste com estacionamento passou trechos irrelevantes
  (0,604), então subiu para **0,65**. Se nenhum trecho passar, a ferramenta avisa o modelo
  para não inventar. O modo `--busca` mostra o que é aproveitado e o que é descartado.
- **Reindexação automática.** O índice guarda um hash dos documentos. Se um `.md` mudar,
  ele é refeito na próxima execução; se não mudou, nenhuma chamada de embedding é gasta.
- **Respostas com fonte.** O agente cita o documento e a seção usados.
- **Contas de data no código, não no LLM.** No primeiro teste, o agente não percebeu que o
  prazo para vender férias já tinha passado. Em vez de tentar resolver isso no prompt,
  `consultar_saldo_ferias` passou a devolver `prazo_para_pedir_abono` e
  `abono_ainda_pode_ser_pedido`, calculados em Python.

**Problemas reais encontrados nos testes e como foram tratados**

| Problema | Tratamento |
|---|---|
| O modelo escrevia `{"ferramenta": "buscar_politicas", "pergunta": "..."}`, sem o campo `argumentos` | O parser aceita os dois formatos |
| O Gemini às vezes devolve `finish_reason=MALFORMED_RESPONSE`, sem texto | O loop avisa o modelo e ele continua no passo seguinte |
| A política dizia "até 1/3 das férias", e o modelo calculou 1/3 do *saldo* | O texto da política passou a deixar claro que o cálculo é sobre os 30 dias |

## Etapa 5: o mesmo agente com LangChain

[src/agente_langchain.py](src/agente_langchain.py) refaz o agente com o `create_agent` do
LangChain 1.x (que roda sobre o LangGraph). As **ferramentas e os prompts são os mesmos**;
só a orquestração muda, para a comparação ser justa. Os dois agentes devolvem o mesmo
`Resultado`, o que permite avaliá-los com as mesmas perguntas na etapa 6.

```
Você: Posso vender minhas férias? Quantos dias eu teria para vender?
  🔧 [1] buscar_politicas({'pergunta': 'Posso vender minhas férias e quantos dias posso vender?'})
  🔧 [1] consultar_saldo_ferias({})
  👁️  {"nome": "Ana Souza", ..., "prazo_para_pedir_abono": "2026-02-27", "abono_ainda_pode_ser_pedido": false}
  👁️  {"trechos": [{"fonte": "Política de Férias > Abono pecuniário (vender férias)", ...
Assistente: Pode sim, Ana! É permitido vender até um terço das suas férias (no máximo 10 dias)...
No entanto, o seu prazo para pedir o abono para o período atual já se encerrou em 27/02/2026.
   (2 chamada(s) ao modelo, ferramentas: buscar_politicas, consultar_saldo_ferias)
```

**ReAct feito à mão (etapa 3) × LangChain (etapa 5)**

| | ReAct à mão ([react.py](src/react.py)) | LangChain ([agente_langchain.py](src/agente_langchain.py)) |
|---|---|---|
| Linhas de código (sem comentários) | 120 | 46 |
| Como o modelo pede ferramentas | Texto (`Ação: {json}`) interpretado por um parser próprio | Function calling nativo do Gemini |
| Várias ferramentas no mesmo passo | Não: uma Ação por vez | Sim: chamadas em paralelo |
| Chamadas ao modelo em "posso vender férias?" | 3 a 4 | 2 |
| Raciocínio visível | Sim: o "Pensamento" aparece a cada passo | Só as ferramentas chamadas |
| Erros de formato do modelo | Tratados à mão (parser tolerante, resposta vazia) | Não acontecem: a API devolve estrutura, não texto |
| Memória | Lista de mensagens própria | `InMemorySaver` (checkpointer do LangGraph) |
| Controle e transparência | Total: cada linha do loop é nossa | Menor: a lógica fica dentro do framework |
| Dependências | Só o SDK do Gemini | LangChain, LangGraph e integração com o Gemini |

**Conclusão:** para produção, o LangChain (ou o function calling nativo da etapa 2) é mais
robusto e exige menos código. Escrever o ReAct à mão foi o que mostrou *o que* o framework
automatiza: o loop, o parse das ações, a devolução das observações e o limite de passos.
Isso ajuda a depurar quando algo dá errado dentro do framework.

**Achado durante a etapa:** o LangChain avisa que os modelos Gemini 3.x usam parâmetros de
amostragem fixos e **ignoram `temperature`**. Ou seja, o `temperature=0` das etapas
anteriores provavelmente não tem efeito com esse modelo. A consistência do formato vem do
prompt e do parser tolerante, não da temperatura.
