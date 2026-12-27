# Etapa 19 — auditoria da candidata 2.0.0rc1

**Recomendação de 27/12/2026** — iniciar um piloto assistido por projeto, com
o generalista por padrão e os especialistas sob demanda. A comparação com o
[diagnóstico da v1](auditoria-ureview.md) mostra avanço na verificação de
correções e na medição. A seleção automática teve pouco ganho em relação ao
custo nos casos reservados. A integração continua sendo decisão da equipe.

O [pacote e a Action](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/ec5cc92a38db49bb9f5b53538817fe2ed4c6ec45/gates)
são os mesmos referenciados pelo workflow reutilizável desta candidata.
As etapas 14 a 19 não publicam tags nem migram consumidores.

## Maturidade reavaliada

As notas de 0 a 10 são estimativas qualitativas, com pesos iguais. A meta vem
do planejamento. As notas da candidata consideram o alcance dos testes e
ainda podem mudar com feedback de projetos reais.

| Dimensão | Inicial | v1.0.0 | Candidata | Meta v2 | Evidência e limite |
|---|---:|---:|---:|---:|---|
| Qualidade determinística e prevenção | 9 | 9 | 9 | 9,5 | Gates e testes em mais de um consumidor. A prova de correção cobre funções isoladas. |
| Modularidade e governança | 8 | 9 | 9 | 9,5 | Perfis, seleção e limites configuráveis por projeto. A adoção em organizações diferentes segue sem medição. |
| Estratégia de agentes | 7 | 8 | 9 | 9,5 | Nove especialistas, seleção por risco e contexto entre arquivos. Houve omissões de roteamento. |
| Validação independente e observabilidade | 4 | 8 | 8,5 | 9 | Reprodução em três commits e resumo por perfil. Falta validação cruzada real com Claude Code. |
| Avaliação quantitativa e aprendizado contínuo | 3 | 6 | 7,5 | 8 | Três partições reproduzíveis e consumo por modo. Poucos exemplos em alguns domínios e sem série de votos reais. |
| **Média simples** | **6,2** | **8,0** | **8,6** | **9,1** | A diferença para a meta depende principalmente de evidência operacional. |

## Comparação com o uReview

Segundo o [relato de engenharia da Uber](https://www.uber.com/us/en/blog/ureview/),
o uReview cobria mais de 90% de cerca de 65 mil mudanças semanais em seis
monorepositórios, com mediana de quatro minutos. Cerca de 75% dos comentários
avaliados foram considerados úteis e aproximadamente 65% foram tratados na
mesma mudança. Os indicadores têm denominadores diferentes dos resultados do kit.

| Aspecto | uReview descrito no artigo | Kit nesta candidata |
|---|---|---|
| Geração e filtragem | Assistentes modulares e limiares por assistente, linguagem e categoria calibrados com feedback | Generalista, nove especialistas opcionais, filtro exato, deduplicação semântica opcional e Judge seletivo |
| Contexto | Contexto adaptado ao tipo de análise | Especificação, diff, sinais dos gates e trechos limitados localizados pelo CodeGraph |
| Correção | Cinco novas avaliações do commit final e comparação semântica | Mesmo teste em três revisões do código. Sem prova suficiente o resultado permanece inconclusivo, salvo evidência de persistência |
| Aprendizado | Casos anotados e feedback em produção | Casos sintéticos, referências locais e registro de votos por projeto. Utilidade em produção ainda desconhecida |

O [benchmark desta entrega](benchmark-v2.md) não prevê o percentual de comentários
que serão úteis para uma consultoria. Na reserva de 27 casos, o generalista
confirmou 16 de 23 defeitos previstos. A escolha manual confirmou 18 e a
automática 17. As chamadas foram respectivamente 77, 148 e 143. A automática
gastou 66 chamadas adicionais para uma confirmação a mais. O gabarito limitado
a um defeito por caso também penalizou alertas plausíveis. Não ajustamos a
pontuação depois de ver a reserva. Preços em dólares permanecem indisponíveis
sem identificação confiável do modelo e respectivas tarifas.

## Compatibilidade e reversão

Em cada cópia descartável da tabela, instalamos o pacote anterior,
a candidata e novamente a versão anterior. Mantivemos o commit, a base e a
configuração de testes de cada cópia. Os gates foram executados sem enviar
código dos consumidores aos provedores de IA.

| Projeto e revisão | Escopo | Resultado |
|---|---|---|
| [back-reputacional](https://github.com/LucioFlavioRosa/back-reputacional/commit/c04ab87c8db61185395aa270424178350fe3e6c9) | Python, suíte `tests/test_dominio_dos_riscos.py` e contrato temporário de arquitetura | 1.0.0 → candidata → 1.0.0. Saída 0 nas três execuções. O diff não ofereceu linhas com informação de cobertura. |
| [front-reputacional](https://github.com/LucioFlavioRosa/front-reputacional/commit/e0a2bd81ba7850c37fcf20da1b1a5593920e1ce1) | Node 22, TypeScript, Vitest com LCOV e regra temporária de arquitetura | 1.0.0 → candidata → 1.0.0. Saída 0 nas três execuções e 100% das linhas medidas do diff. |

Nos dois projetos os JSONs de cada sequência coincidiram após remover
`kit_version`. As configurações temporárias aparecem como alterações locais
nessas cópias. Isso valida a execução dos gates nesses recortes. Não é um
ensaio de publicação de parecer em árvore limpa.

Em um terceiro backend Python, fizemos um teste adicional de contexto sem alterar
a configuração do consumidor. A prévia local do último merge isolou o efeito da
especificação. Em risco crítico, com os nove perfis permitidos e sem
especificação, apenas o generalista ficou ativo. Com as linhas novas das regras
de negócio da própria mudança, a seleção também ativou integridade, testes e
performance. Em ambos os casos o índice local acrescentou seis trechos de
testes, totalizando 2.085 bytes. A prévia usou uma política em memória e não
chamou modelos. Nenhum workflow de consumidor foi alterado.

## Evidências e falhas simuladas

- O pacote foi instalado fora do checkout. Os nove pontos de entrada foram
  exercitados. A suíte do kit inclui casos de bloqueio, dispensa, erro de
  configuração e relatórios incompletos. Para repetir, use o
  [workflow de testes](../.github/workflows/kit-ci.yml) com Python 3.12,
  Node 22 e as imagens de regressão disponíveis.
- As 42 simulações com os dois autores cobriram ativação, prévia, dispensa,
  seleção manual e automática e os modos de deduplicação. As avaliações das
  etapas 12 e 13 reproduziram as referências anteriores. As novas capturas
  usaram Codex real em exemplos sintéticos. Claude Code foi simulado.
- Em um projeto Python sintético, o CodeGraph 1.6.7 forneceu um teste, um
  contrato e um chamador, em 449 bytes. Os [testes de contexto](../gates/tests/test_graph_context.py)
  cobrem ausência e índice desatualizado. Sem índice utilizável, o fluxo segue com o diff.
- Com Docker real, o [teste de correção](../gates/tests/test_fixes.py) passou
  na base, reproduziu a falha original e passou no commit corrigido. A sequência
  foi repetida três vezes por commit. A falta da imagem ou um teste instável
  não produz comprovação. A prévia distinguiu o voto da evidência do teste.
- A [publicação do resumo](../gates/tests/test_pr_summary.py) foi validada com
  respostas simuladas do GitHub e do Azure DevOps, incluindo criação, atualização
  sem duplicar, alteração concorrente do PR e falhas de validação. Nenhum resumo
  de teste foi publicado. O piloto histórico de comentários por linha não cobre
  este novo formato.

## Como adotar e reverter

1. Guarde o SHA da integração e o wheel anterior. Em uma branch de teste,
   instale o wheel construído do commit acima e execute `python -m pip check`.
   Guarde o JSON atual fora do repositório e rode os gates na mesma base.
2. Confira diferenças nos gates, cobertura, duração e custos. Comece com a
   [prévia local](fluxo-v2.md) e revisão humana. Só habilite trechos adicionais
   nos diretórios permitidos. A IA segue consultiva.
3. Para reverter, restaure o SHA ou a tag original no workflow e reinstale o
   wheel anterior em ambiente limpo. Repita a mesma comparação. Se necessário,
   remova as opções exclusivas da candidata e restaure a versão da skill.
   [Procedimento completo](adocao.md#piloto-e-reversão).

Para avaliar uso real, registre por projeto e por mês PRs elegíveis, revisões
concluídas e incompletas, comentários publicados, quantidade de respostas,
utilidade entre respostas, duplicatas, falsos positivos, correções reproduzidas,
mediana de duração e chamadas sem preço. Revise uma amostra de PRs sem alertas
para investigar omissões. O [histórico](historico.md) cobre os dados locais
disponíveis. Um comentário sem voto continua sem avaliação. Permanecem pendentes
o uso real de Claude Code, a publicação do novo resumo nas plataformas,
a integração em ambientes privados e uma série representativa de feedback.
