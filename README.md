# Agente de RH com IA

Assistente de RH para uma empresa fictícia (TechNova) que responde dúvidas de colaboradores
sobre férias, benefícios e políticas internas. Ele usa um LLM (Google Gemini), um loop de
raciocínio **ReAct**, ferramentas que chamam **APIs REST** e busca em documentos com **RAG**.

> Projeto em construção. Cada etapa é adicionada em um commit separado.

## Etapas

- [x] 1. Conversa com o Gemini usando prompt estruturado
- [ ] 2. Ferramentas (APIs REST)
- [ ] 3. Loop ReAct implementado do zero
- [ ] 4. RAG com as políticas de RH (embeddings + busca vetorial)
- [ ] 5. Versão com LangChain para comparação
- [ ] 6. Avaliação automática (casos de teste)

## Como rodar

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

copy .env.example .env          # depois cole sua chave do Gemini no .env
python src/passo1_chat.py
```

A chave do Gemini é gratuita e pode ser criada no [Google AI Studio](https://aistudio.google.com/apikey).
