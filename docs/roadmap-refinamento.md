# Refinamento e estabilização · 2.1.0rc4

[Continuação na rc5](roadmap-rc5.md) · [Etapas 26 a 29](roadmap-v2-1.md) · [Ambientes e adoção](roadmap-ambientes.md) · [Como validar a rc4](validacao-rc4.md)

**Decisão de 28/12/2026** — Manter o protocolo 3 no uso cotidiano. O protocolo 4, a recuperação de respostas inválidas, a seleção progressiva e a deduplicação semântica exigem adesão explícita. O benchmark continua fora dos PRs. Os gates preservam o funcionamento independente de login e de chamadas de IA.

## Evidência que motivou a mudança

A homologação anterior do Windows confirmou o caminho `codex.cmd`, o aviso de incompatibilidade e a revisão da rc2 intacta com defeito e controle nos dois sentidos. A leitura real produziu somente um valor por chamada. Em 28/12 a etapa 27.5 da rc3 usou os mesmos 13 casos sintéticos, uma rodada e cinco modos. Com quatro controles corretos, a precisão observada tem amostra limitada.

| Revisor | Julgamento e conferência | Generalista detectou | Generalista confirmou | Automático confirmou | Chamadas auto → progressivo |
|---|---|---|---|---|---|
| Codex | Claude | 9/9 | 5/9 | 8/9 | 56 → 52 |
| Claude | Codex | 9/9 | 9/9 | 9/9 | 56 → 48 |

Os quatro casos perdidos na primeira direção já tinham candidatos válidos. Contratos, testes e observabilidade contribuíram para recuperar três confirmações. A análise do laboratório indicou argumentos codificados duas vezes, tipos divergentes e observações vazias. São hipóteses para os testes de regressão. Os dados agregados não identificam a sequência de respostas de cada chamada.

## Entregas e critérios

| Etapa | Entrega na rc4 | Como verificar |
|---|---|---|
| 28.8.1 | Diagnóstico de candidato, voto, conferência, causa e decisão. O histórico usa contagens e categorias sem salvar o texto da revisão. | Conferir `cross_review.diagnostics`, `calls` e `decisions`. Verificar separadamente exclusões, falhas operacionais e resultados inconclusivos. |
| 28.8.2 | Contrato tipado experimental, compartilhado pelos dois CLIs. Uma observação por entrada. | Rodar os testes de regressão, os cenários do Promptfoo e o ensaio `price` com os dois CLIs. A prova real da candidata está pendente. |
| 28.8.3 | Uma repetição opcional por revisão inteira, limitada ao menor valor entre 30 segundos e o limite do projeto. | Confirmar causa inicial, custo e tempo da repetição. Divergências de mérito, observações repetidas ou sem vínculo permanecem inconclusivas. |
| 28.5 | Prontidão separada dos gates, da revisão e do ambiente. | Simular CLI incompatível, ausente, login desconhecido e login confirmado. Executar `doctor --auth` apenas quando se deseja consultar as sessões. |
| 28.6 | O import de tipos inalterado de `@/api/schema` deixa de tornar todo o arquivo sensível. | Verificar nome comum, autorização em português e inglês, alteração de contrato e import modificado. Manter a execução completa em caso de risco. |
| 28.7 | Seleção local para pnpm e Vitest em subpasta. | Comparar seleção, suíte completa e cobertura. Confirmar retorno ao plano completo no CI, com índice inválido, script desconhecido ou teste fora do escopo. |
| 27.7 | Associação por identificador de defeito, arquivo, trecho e evidência. | Dois rótulos na mesma linha sem relatos produzem dois erros perdidos e nenhum acerto. Um achado ambíguo exige avaliação. O comparador antigo aceita um defeito por caso. |
| 27.8 | Nove alterações com dois ou três defeitos e três controles grandes. Há 20 defeitos novos e uma reserva de quatro casos. | Exercitar o Teste 2 nos dois sentidos. O roteiro distingue desenvolvimento, reserva e os casos do piloto original. |
| 27.9 | Comparação por modo, direção, grupo e rodada, com retomada e teto de chamadas. | Repetir com autorização. Conferir os defeitos instáveis, os alertas suprimidos e as taxas com denominadores. A decisão final permanece humana. |
| 28.9 | Pacotes compatíveis `quality-gates 2.1.0rc4` e `kit-consultoria 0.1.0.dev3`, Action fixada e matriz de sistemas atualizada. | Validar wheel, instalação, repetição, atualização, reversão, integridade e remoção. A execução hospedada e o Windows nativo aguardam homologação. |
| 29 e 30–66 | O piloto mostra a amostra silenciosa ainda sem análise, respostas, causas, recuperação e consumo por direção. | Completar 30 dias de uso autorizado e observar o primeiro PR por pessoas novas no Mac e no Windows. Sem dados, o painel informa evidência insuficiente. |

## Operação no projeto

Para experimentar o contrato, mescle as opções na seção existente de `quality-gates.toml`. Criar a seção habilita a capacidade de revisão em um perfil compatível. Não substitua as escolhas de especialistas do projeto.

```toml
[cross_review]
protocol = 4
retry_format = false
required = false
progressive = false
semantic_dedup = "off"
```

- `required` governa a prontidão do diagnóstico. Se estiver ativo, a ausência de prova de login ou de compatibilidade impede o sinal verde do ambiente. Verifique com `quality-gates doctor --auth --json`, `kit doctor --client CLIENTE --auth` ou `kit prepare --client CLIENTE --auth --apply --trust` depois de conferir e autorizar os scripts e imagens. As regras de risco e a autorização para chamar agentes continuam independentes.
- `protocol = 4` associa um tipo explícito a cada valor e preserva zeros à esquerda, booleanos, nulos, listas, objetos e decimais. O verificador recebe o código e a especificação. A hipótese, o voto e a entrada escolhida pelo juiz ficam fora dessa chamada. Para reverter, desative `retry_format` e use `protocol = 3`. Os protocolos 1 e 2 continuam disponíveis para reprodução histórica.
- `retry_format = true` exige protocolo 4 e pode consumir uma chamada adicional para formato inválido ou uma lista vazia. O kit preserva a tentativa inicial nas chamadas e mantém a dúvida quando falta evidência. Sem tarifa por provedor, modelo e categoria de tokens, o custo monetário fica indisponível.
- O modo rápido reconhece a forma exata `pnpm --dir frontend run test:coverage` com `source = "frontend/src"`, `project_dir = "frontend"` e `coverage_report = "frontend/coverage/lcov.info"`. Exige `vitest run --coverage` sem etapas extras de pré ou pós-teste, com Vitest local. O processo de seleção roda dentro da pasta, sem shell, com cobertura temporária. O arquivo LCOV da execução completa é preservado.
- O import de tipos tem exceção estreita em TypeScript. A verificação continua olhando caminhos, arquivo, linhas removidas e adicionadas. Nomes como `eSuperusuario` conservam o plano completo.

## Decisões independentes

**Piloto controlado.** Exigir defeito e controle em ambos os sentidos, associação de 14 e 18 aos argumentos corretos em uma leitura real e ausência de regressão nos 13 casos. Manter os controles limpos. Se o provedor devolver só um valor, a associação múltipla segue sem prova real.

**Política de especialistas.** Comparar cada estratégia com o automático nos mesmos casos. Exigir zero omissões críticas, preservação da precisão e das detecções e confirmações, além de reduções simultâneas de pelo menos 30% em chamadas, 25% na mediana e 70% nas repetições. Uma única rodada, amostra parcial, ambiguidade ou denominador indisponível impede a recomendação automática. Nenhum relatório muda a política do projeto.

**Adoção.** Acompanhar a [janela de 30 dias](roadmap-ambientes.md#medição-de-qualidade-em-30-dias), riscos e direções. Registrar PRs elegíveis, revisados, silenciosos, omissões observadas, tempo e comentários sem resposta. Ausência de resposta é desconhecida. A conclusão da janela com amostra suficiente encaminha o resultado para análise humana. Preservar isolamento por cliente e observar recuperação de erros, preparação, Docker, primeira alteração e primeiro PR.
