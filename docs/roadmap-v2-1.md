# Roadmap de validação e seleção para a v2.1

A versão estável continua em [v2.0.0](https://github.com/LucioFlavioRosa/kit_engfenharia/releases/tag/v2.0.0).
A candidata `2.1.0rc1` dá continuidade ao [roadmap de adoção](roadmap-adocao.md).
Quem usa `v0`, `v1`, `v2` ou uma versão exata mantém a referência atual.

| Etapa | Situação | Entrega e critério |
|---|---|---|
| 26 | Implementada na candidata | O Judge e a leitura independente usam a mesma definição do resultado. Preservar incerteza, reproduzir a v2 e medir defeitos e controles novos. |
| 27 | Implementada na candidata | Selecionar especialistas por mudanças locais, respeitar risco e permissões, evitar verificações repetidas e medir a contribuição efetiva por perfil. |
| 28 | Pendente | Exercitar Claude Code e Codex autenticados em ambos os papéis. Repetir a regressão e o controle do [roteiro de validação](validacao-claude.md), guardar resultados agregados e separar erros de autenticação de omissões. |
| 29 | Planejada | Durante 30 dias, medir uso e utilidade nos projetos autorizados. Separar PRs elegíveis, revisados e sem alertas. Registrar taxa de resposta, utilidade entre os avaliados, falsos positivos, resolução, tempo e consumo. Amostrar PRs silenciosos para procurar omissões. |

## Como usar no dia a dia

Os gates continuam independentes de IA. A revisão cruzada continua opcional.
A prévia de `quality-gates review` só lê os dados locais. Para o uso inicial,
mantenha o generalista e autorize perfis conforme o risco do projeto. No ensaio
abaixo, o generalista da candidata confirmou os mesmos defeitos que o conjunto
automático, com menos chamadas. Os especialistas podem trazer outra evidência
para a decisão. O ensaio ainda não demonstrou ganho exclusivo de cobertura
para a candidata.

Para testar a candidata num ambiente virtual isolado, fixe o commit do pacote.

```bash
python -m pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@582d0838838e530f294940d6a144b83af870e571#subdirectory=gates"
python -m pip check
quality-gates doctor
```

Execute o diagnóstico no consumidor. O commit acima identifica o pacote e a
Action. O workflow reutilizável recebe a referência a esse commit em uma
alteração posterior. Para uso estável siga o [primeiro uso](inicio-rapido.md).
Publicar `v2.1.0` e mover `v2` requer uma decisão de lançamento separada.

## 26. Julgamento e leitura independente

O [Judge](../gates/quality_gates/logic_review.py) confronta a hipótese com
a especificação e o código novo. A segunda leitura recebe `NEW`, especificação,
localização e eventual contexto relacionado. Ela não recebe a hipótese, o voto,
o valor esperado do primeiro parecer nem o código antigo. As instruções definem
como representar objetos inteiros, propriedades, caminhos de import e testes.

A [comparação](../gates/quality_gates/review_filters.py) reconhece objetos e
listas com diferenças de formatação e coleções simples com aspas simples.
Mantém tipos, ordem de listas e grafia numérica. Não executa expressões.
Uma confirmação sem diferença demonstrada, uma resposta `?`, dados
mascarados ou leituras divergentes deixam a decisão inconclusiva.
Uma simulação do modelo continua sujeita a erro.

## 27. Seleção e custo

A [seleção versão 2](selecao-por-risco.md) detecta trocas de origem de import,
guardas de acesso, limites, ordem de sobreposição de dados e outras alterações
locais. Preserva lista aprovada, seleção manual e dispensas por risco. O
[reaproveitamento da leitura independente](revisao-cruzada.md) ocorre só para
hipóteses elegíveis e equivalentes nos campos auditados, dentro da mesma
revisão. Cada hipótese elegível continua tendo voto próprio do Judge.

## Resultado pareado com Codex

O ensaio usa risco crítico. `Auto` inclui o generalista e os perfis escolhidos
entre os nove autorizados. Uma confirmação válida conta uma vez por defeito.
A coluna `Extras` conta alertas fora do gabarito. `Cópias` conta confirmações
adicionais do mesmo defeito. `Mediana` soma os tempos gravados de chamadas
por caso e toma a mediana. Não é latência garantida para PRs reais.

| Banco | Modo | Detectados | Extras | Cópias | Precisão | Cobertura | Chamadas | Mediana |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 27 conhecidos | Geral 2.0 | 16/23 | 2 | 0 | 88,9% | 69,6% | 77 | 18,3 s |
| 27 conhecidos | Geral 2.1 | 23/23 | 2 | 0 | 92,0% | 100% | 77 | 16,9 s |
| 27 conhecidos | Auto 2.0 | 17/23 | 4 | 11 | 81,0% | 73,9% | 143 | 36,2 s |
| 27 conhecidos | Auto 2.1 | 23/23 | 4 | 21 | 85,2% | 100% | 140 | 34,4 s |
| 12 novos | Geral 2.0 | 4/8 | 0 | 0 | 100% | 50% | 30 | 18,8 s |
| 12 novos | Geral 2.1 | 8/8 | 1 | 0 | 88,9% | 100% | 30 | 17,4 s |
| 12 novos | Auto 2.0 | 4/8 | 0 | 1 | 100% | 50% | 45 | 20,4 s |
| 12 novos | Auto 2.1 | 8/8 | 1 | 7 | 88,9% | 100% | 53 | 30,7 s |

- **Cobertura e risco.** Os dois modos da candidata recuperaram as duas
  omissões críticas da amostra nova. O seletor deixou de pular o perfil
  previsto em seis defeitos conhecidos e cinco novos. A categoria do gabarito
  só entra na pontuação. Com o mesmo revisor geral, a mudança do Judge já
  recuperou as sete omissões conhecidas e as quatro novas.
- **Custo.** A seleção automática reaproveitou 15 leituras nos casos conhecidos
  e 5 nos novos. Nas duas amostras somadas, passou de 188 para 193 chamadas.
  A entrada e a saída de tokens passaram de 1.353.552 e 15.028 para 1.339.151 e
  12.664 nos conhecidos. Nos novos, passaram de 425.348 e 4.455 para 505.324 e
  4.922. Faltam tarifas e identificação do modelo efetivo para estimar dólares.
- **Qualidade dos alertas.** Nos conhecidos, os quatro extras de Auto recaem
  em `v2-049` e `v2-062`, que têm efeitos além do defeito rotulado. A pontuação
  mantém esses extras como falsos positivos. A quantidade de relatos repetidos
  aumentou. O reaproveitamento economiza chamadas, sem ocultar ocorrências.
- **Controle ambíguo.** Em `new-09`, o gabarito tratou `x <= 20` e `x < 21`
  como equivalentes para inteiros. A especificação podia ser lida como
  exigência de rejeitar frações. O revisor citou `20.5`, aceito pelo código
  novo. Mantivemos o alerta no placar. A [contraprova](../evals/v21/clarify.py)
  explicitou que o chamador só fornece inteiros. As quatro condições ficaram
  sem achados. Essa contraprova não integra os 12 casos.

### Contribuição por especialista em Auto 2.1

Cada coluna mostra chamadas de geração do perfil e defeitos que ele confirmou.
Um acerto pode aparecer em mais de um perfil. Os números não são aditivos.

| Perfil | Conhecidos, chamadas / acertos | Novos, chamadas / acertos |
|---|---:|---:|
| Lógica | 1 / 0 | 2 / 1 |
| Integridade dos dados | 7 / 4 | 1 / 0 |
| Segurança | 8 / 7 | 3 / 1 |
| Contratos | 3 / 0 | 1 / 1 |
| Testes | 6 / 4 | 2 / 1 |
| Arquitetura | 4 / 4 | 2 / 1 |
| Desempenho | 1 / 0 | 1 / 1 |
| Observabilidade | 1 / 1 | 1 / 1 |
| Engenharia de IA | 1 / 1 | 1 / 0 |

## Como reproduzir

Na raiz do kit, com as dependências de teste instaladas, estes comandos rodam
offline. O primeiro exibe métricas, pares ganhos e perdidos, chamadas por
papel, tokens, tempo, rotas omitidas e contribuição de cada perfil.
`quality-gates calibrate` continua reproduzindo o banco histórico da v2.

```bash
python evals/v21/compare.py
python evals/v21/clarify.py
python -m pytest gates/tests/test_judge21.py gates/tests/test_routing21.py gates/tests/test_benchmark21.py -q
promptfoo eval -c evals/v21/promptfooconfig.yaml --no-cache --no-write
```

O [comparador](../evals/v21/compare.py) preserva a [reserva v2](../benchmarks/v2/holdout.json),
usa [12 casos sintéticos pré-rotulados](../benchmarks/v21/fresh_cases.json) e
guarda [respostas adicionais](../benchmarks/v21/paired.json) por caso, instrução,
entrada, esquema e ocorrência. Requisições idênticas compartilham a captura entre
condições. Os totais da tabela simulam cada condição isolada. A coleta registrou
161 respostas adicionais, mais duas na contraprova. O CLI Codex usou o modelo
padrão, sem informar seu identificador. As medições históricas e novas ocorreram
em momentos distintos. A amostra pequena e dirigida não estima qualidade em produção.

No Promptfoo, a rodada original teve quatro acertos em cinco. O controle original
permanece em [ambiguous.yaml](../evals/v21/ambiguous.yaml) e falha com a
captura preservada. A suíte com a pré-condição explícita passou nos cinco casos.
Para uma coleta nova, use `python evals/v21/compare.py --live codex --work PASTA --save NOVO.json`.
Isso consome a cota da conta nas chamadas ausentes. Use uma pasta vazia ou
retome a mesma medição. Guarde a referência histórica intacta.
