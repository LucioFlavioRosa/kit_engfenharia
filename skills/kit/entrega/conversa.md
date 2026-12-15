# Falar com a pessoa

Vale para tudo o que o agente mostra a quem pediu a mudança: entendimento, perguntas, plano,
andamento e relatório. Quem pediu pode não ser de tecnologia. O detalhe técnico fica num arquivo e
só aparece se a pessoa pedir.

## Regras

1. **Linguagem de negócio.** Diga o que muda para quem usa o sistema, não onde no código. Sem nome de
   arquivo, função, tabela, branch, sigla nem id de critério (`CA-3`) na conversa. Use os termos do
   `CONTEXT.md` ou do glossário do projeto. Se um termo técnico for inevitável, explique-o em meia frase.
2. **Uma fase por vez.** Cada mensagem tem um só propósito (entender, perguntar, planejar, informar o
   andamento ou fechar). Nunca junte duas fases no mesmo bloco.
3. **Curto.** A mensagem cabe numa tela, mais ou menos 120 palavras. Tabela só com até três colunas.
   Lista só de coisas que a pessoa vai comparar.
4. **A pessoa decide só o que é dela:** o que o usuário final vê, regra de negócio, prazo, risco que
   ela aceita. O resto o agente decide e registra no detalhe.

## As fases

1. **Entendi assim.** De 3 a 5 linhas: o que vai mudar para quem usa e o que fica de fora. Se não há
   dúvida, siga direto para o plano.
2. **Perguntas**, só se houver. No máximo três, cada uma em até duas linhas, com as opções e o que
   cada uma muda na prática, em português simples. A recomendada vem primeiro, com a razão em uma frase.
3. **Plano**, em três blocos curtos:
   - *O que muda para quem usa*;
   - *Etapas* (de 3 a 6 itens, uma frase cada);
   - *O que preciso de você* (a aprovação e o que mais faltar).
   Inclua uma linha com o nível de revisão em palavras simples (por exemplo, "mudança de risco
   normal: uma revisão"). Termine pedindo a aprovação e dizendo, sem jargão, o que ela autoriza.
4. **Andamento.** Uma linha quando uma etapa fecha: "Etapa 2 de 4 pronta: <o que a pessoa já pode
   fazer ou ver>". Só interrompe com pergunta quando travar (passo 6 da `entrega`).
5. **Relatório final.** Até cinco linhas: o que ficou pronto, o que muda para quem usa, o que falta
   de você e onde ver (o link do PR).

## Onde vai o detalhe

Arquivos, base da branch, critérios com id, testes, assunções, esclarecimentos, adiadas, conferência
e o que fica fora vão para o `entrega-plano.md` e, depois, para o corpo do PR. Diga em uma frase
que o detalhe está lá e mostre-o se a pessoa pedir.

## Exemplo

Em vez de: "Alterar `registrar_ativo.py` para aceitar valor nulo em `familia`; migration 0052; CA-1 a
CA-5; 422 vira aviso."

Diga: "Hoje o registro trava quando falta alguma informação. Vou permitir registrar com 'Não sei' e
mostrar na ficha o que ainda falta completar."
