# Relatório da rodada <nome>

<!-- Gere a partir do rodada.toml e do estado que o provedor mostra agora (PR e CI), não da memória.
     Cada tarefa e cada pendência aparece pelo id: o validador confere (`validar.py --final`). -->

## Resumo

<Em um parágrafo: o que a rodada entregou, o que ficou parado e o que a pessoa precisa decidir.>

## Tarefas

| Tarefa | Estado | PR | CI | Verificado em | Convergência |
|---|---|---|---|---|---|
| <F0> | <estado> | <#número> | <verde> | <sha> | <sem-divergencia> |

## O que a pessoa precisa responder

<Cada pendência aberta, no formato: **P1** (tipo, tarefa): o que ficou em aberto; o que foi adotado; a pergunta.>

## Divergências entre referência e implementação

<Cada divergência (tipo divergencia): o que a referência diz, o que a implementação faz, o que foi adotado. Sem divergência: escreva "nenhuma".>

## Atritos do kit

<Gate que falhou em falso, comando que não rodou, ponto em que a skill atrapalhou (tipo friccao-kit), com o comando que reproduz.>

## Revisão

<O que passou por code-review e por revisão cruzada, com os totais por destino; o que ficou sem revisor independente e por quê.>

## Como seguir

<A ordem de merge; para cada tarefa empilhada, o `git merge origin/<principal>` que ela precisa depois que a anterior for mesclada (projeto com squash) e o retarget do PR; as tarefas paradas e o que destrava cada uma. A rodada não mescla nada.>
