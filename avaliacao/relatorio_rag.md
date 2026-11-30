# Avaliação da busca do RAG

Gerado em 2026-11-30 17:42 · 21 perguntas com resposta nas políticas e 7 sem resposta · embedding `gemini-embedding-001`

## Qualidade do ranking

| Métrica | Resultado |
|---|---|
| Seção certa em 1º lugar (hit@1) | 21/21 (100%) |
| Seção certa entre os 3 primeiros (hit@3) | 21/21 (100%) |

## Escolha do corte de relevância

- **Recuperação**: perguntas com resposta em que o trecho certo passou do corte.
- **Rejeição**: perguntas sem resposta em que nenhum trecho passou (o agente diz que não sabe).

| Corte | Recuperação | Rejeição | Média |
|---|---|---|---|
| 0.55 | 100% | 29% | 64% |
| 0.60 | 100% | 43% | 71% |
| 0.65 | 100% | 57% | 79% |
| 0.68 ← atual ← melhor média | 100% | 86% | 93% |
| 0.70 | 100% | 86% | 93% |
| 0.75 | 62% | 100% | 81% |

## Detalhe por pergunta

| Pergunta | Esperado | 1º resultado | Similaridade |
|---|---|---|---|
| ✅ Posso vender parte das minhas férias? | Política de Férias > Abono pecuniário (vender férias) | Política de Férias > Abono pecuniário (vender férias) | 0.759 |
| ✅ Com quantos dias de antecedência tenho que pedir férias? | Política de Férias > Como solicitar | Política de Férias > Como solicitar | 0.801 |
| ✅ Dá para dividir as férias em três partes? | Política de Férias > Fracionamento | Política de Férias > Fracionamento | 0.797 |
| ✅ Quando cai o pagamento das férias? | Política de Férias > Pagamento | Política de Férias > Pagamento | 0.773 |
| ✅ A empresa fecha no Natal e Ano Novo? | Política de Férias > Recesso de fim de ano | Política de Férias > Recesso de fim de ano | 0.746 |
| ✅ Quanto recebo de vale-refeição por dia? | Política de Benefícios > Vale-refeição e vale-alimentação | Política de Benefícios > Vale-refeição e vale-alimentação | 0.782 |
| ✅ Posso colocar meu marido no plano de saúde? | Política de Benefícios > Plano de saúde | Política de Benefícios > Plano de saúde | 0.752 |
| ✅ A empresa paga academia? | Política de Benefícios > Auxílio bem-estar | Política de Benefícios > Auxílio bem-estar | 0.704 |
| ✅ Tem ajuda de custo para a escolinha do meu filho? | Política de Benefícios > Auxílio-creche | Política de Benefícios > Auxílio-creche | 0.738 |
| ✅ Quando é paga a participação nos lucros? | Política de Benefícios > Participação nos lucros (PLR) | Política de Benefícios > Participação nos lucros (PLR) | 0.780 |
| ✅ Quais dias preciso ir ao escritório? | Política de Trabalho Híbrido e Home Office > Modelo híbrido | Política de Trabalho Híbrido e Home Office > Modelo híbrido | 0.750 |
| ✅ Recebo alguma ajuda para pagar a internet de casa? | Política de Trabalho Híbrido e Home Office > Auxílio home office | Política de Trabalho Híbrido e Home Office > Auxílio home office | 0.711 |
| ✅ Posso pedir um monitor para trabalhar de casa? | Política de Trabalho Híbrido e Home Office > Equipamentos | Política de Trabalho Híbrido e Home Office > Equipamentos | 0.743 |
| ✅ Posso trabalhar de Portugal por duas semanas? | Política de Trabalho Híbrido e Home Office > Trabalho remoto de outro lugar | Política de Trabalho Híbrido e Home Office > Trabalho remoto de outro lugar | 0.763 |
| ✅ Qual o limite de hotel numa viagem a trabalho? | Política de Reembolso de Despesas > Limites por categoria | Política de Reembolso de Despesas > Limites por categoria | 0.746 |
| ✅ Qual o prazo para pedir reembolso de uma despesa? | Política de Reembolso de Despesas > Como pedir | Política de Reembolso de Despesas > Como pedir | 0.786 |
| ✅ A bebida alcoólica do jantar com cliente é reembolsada? | Política de Reembolso de Despesas > O que não é reembolsado | Política de Reembolso de Despesas > O que não é reembolsado | 0.764 |
| ✅ Gastei em dólar, qual cotação é usada no reembolso? | Política de Reembolso de Despesas > Despesas em moeda estrangeira | Política de Reembolso de Despesas > Despesas em moeda estrangeira | 0.740 |
| ✅ Quantos dias de folga eu tenho quando meu filho nascer? | Política de Jornada de Trabalho e Licenças > Licenças remuneradas | Política de Jornada de Trabalho e Licenças > Licenças remuneradas | 0.722 |
| ✅ Em quanto tempo tenho que compensar as horas extras? | Política de Jornada de Trabalho e Licenças > Banco de horas e horas extras | Política de Jornada de Trabalho e Licenças > Banco de horas e horas extras | 0.752 |
| ✅ Até quando preciso enviar o atestado médico? | Política de Jornada de Trabalho e Licenças > Atestados médicos | Política de Jornada de Trabalho e Licenças > Atestados médicos | 0.773 |
| ✅ A empresa oferece estacionamento? | *(sem resposta)* | Política de Benefícios > Plano odontológico | 0.633 |
| ❌ Tem refeitório no escritório? | *(sem resposta)* | Política de Benefícios > Vale-refeição e vale-alimentação | 0.704 |
| ✅ A empresa paga curso de inglês? | *(sem resposta)* | Política de Trabalho Híbrido e Home Office > Auxílio home office | 0.662 |
| ✅ Qual é o salário de um desenvolvedor sênior? | *(sem resposta)* | Política de Jornada de Trabalho e Licenças > Licenças remuneradas | 0.578 |
| ✅ Posso levar meu cachorro para o escritório? | *(sem resposta)* | Política de Trabalho Híbrido e Home Office > Equipamentos | 0.656 |
| ✅ Qual a capital da França? | *(sem resposta)* | Política de Reembolso de Despesas > Limites por categoria | 0.505 |
| ✅ Como faço um bolo de cenoura? | *(sem resposta)* | Política de Jornada de Trabalho e Licenças > Licenças remuneradas | 0.525 |
