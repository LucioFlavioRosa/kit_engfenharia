# Refinamento da v2.1.0rc5

A [rc4](roadmap-refinamento.md) usou o piloto de 13 mudanças. No Mac, o generalista detectou os nove defeitos nos dois sentidos. Confirmou oito com o Codex revisando e nove com o Claude revisando. Os quatro controles permaneceram limpos. Os dois críticos foram confirmados. Os especialistas não acrescentaram confirmações. O caso 05 ficou inconclusivo quando o juiz tratou o retorno simulado de uma função como argumento. Na rc3 do Windows o automático havia perdido o caso 06 em vez do 05.

## Plano e critérios de aceite

| Etapa | Entrega | Como decidir |
|---|---|---|
| 28.8.4 | Separar argumentos da chamada e retorno simulado no protocolo 4 experimental. | Verificar chamadas sem argumentos, dois retornos para a mesma função, divergência, ausência, ambiguidade e um teste correto. Preservar a leitura independente e o caso de preço com duas entradas. |
| 28.10 | Localizar o Claude Code do aplicativo para macOS quando o PATH não o encontrar. | Verificar assinatura e versão. Exercitar diagnóstico e execução pelo mesmo caminho. Preservar as escolhas do usuário no PATH e o suporte a shims no Windows. |
| 27.10 | Medir os mesmos 25 casos sintéticos nas duas direções e em duas rodadas independentes. | Comparar os cinco modos, identificar omissões por defeito, controles, repetições, casos instáveis, chamadas e tempo. Reproduzir as métricas sem novas chamadas. |
| 28.11 | Preparar os pacotes locais e revalidar o Windows. | Validar instalação, integridade, compatibilidade e reversão. Exigir o teste nativo de Windows e repetir o roteiro naquele sistema antes da homologação. |
| 27.11 | Avaliar a política de especialistas depois dos testes. | Preservar precisão, detecções e confirmações, sem perdas críticas ou ambiguidade. Exigir redução simultânea de 30% nas chamadas, 25% na mediana e 70% nas repetições frente ao automático em cada direção e rodada. A decisão de ativar recursos é humana. |

O protocolo 3 continua padrão. O benchmark permanece fora dos PRs. A candidata não habilita repetição de formato, seleção progressiva ou deduplicação semântica por padrão. Não publicar versão estável nem alterar as tags existentes durante a preparação. A validação em projetos autorizados por 30 dias segue o [plano de adoção](roadmap-ambientes.md).

## Contrato de evidência

No protocolo 4, `arguments` guarda a lista ordenada de argumentos reais. O campo obrigatório `stub` fica vazio na análise estática e nas chamadas sem retorno simulado. Quando a especificação fornece o retorno de uma dependência, o cenário inclui o nome da função, seus argumentos e o valor simulado, com tipo. O resultado do código sob teste continua em `actual`.

Se `get_label()` devolver `"read"` e o teste aceitar a substring indevidamente, o registro da verificação contém a seguinte observação.

```json
{
  "scope": "call",
  "arguments": [],
  "stub": [{"function": "get_label", "returns": {"kind": "text", "value": "read"}}],
  "actual": {"kind": "boolean", "value": "true"}
}
```

O verificador recebe o código e a especificação sem voto ou hipótese. Só há confirmação quando o cenário é inequívoco e os resultados coincidem. Uma leitura pode conter cenários distintos, em qualquer ordem. Cada observação admite uma dependência simulada. Retornos desconhecidos, duplicações ou evidências de outra função não validam o voto. Capturas experimentais da rc4 devem ser reproduzidas com a própria rc4. A nova versão usa outro contrato e outros identificadores de prompt.

## Repetição

Use a [validação da rc5 no Windows](validacao-rc5.md) em uma cópia isolada. Em macOS ou Linux, após instalar os dois pacotes no mesmo ambiente Python, o plano sem chamadas é `python evals/progressive/refinement.py --suite all --rounds 2`. A execução real exige dois logins, diretório privado e orçamento explícito. O código, as regras de seleção e o conjunto de casos devem permanecer congelados durante a medição. Preserve também a versão dos CLIs para interpretar diferenças entre rodadas.

## Pendências encontradas na execução completa

A avaliação da candidata permanece congelada. Os pontos abaixo ficam para a próxima iteração.

1. **Prioridade alta — verificação de resultados mistos.** Reproduzir `multi-07` com observações de chamadas e de análise estática na mesma resposta. Separar escopos sem aceitar evidência sem vínculo. Cobrir chamadas com argumentos iguais em funções diferentes, repetição, contradição, ausência de entrada e uma alteração correta. Exigir que a falha de permissão seja confirmada nos dois sentidos sem suprimir conflitos.
2. **Prioridade alta — funções recebidas como parâmetros.** Em `multi-09`, criar um contrato consistente para representar os parâmetros `save` e `commit` sem executar código. Verificar a ordem das operações e impedir que uma leitura incerta de outra função invalide um cálculo independente. Manter inconclusiva a hipótese sem evidência suficiente.
3. **Medição por defeito.** Rever os casos `multi-01`, `multi-03`, `multi-06` e `multi-08`. Separar um relato com duas causas de um relato que menciona o contexto de outra alteração. Detectar o mesmo erro no cálculo e na linha que consome o resultado. Registrar a decisão humana antes de atualizar o gabarito ou o critério de associação. Preservar o placar original.
4. **Nova validação.** Ao mudar o contrato, o avaliador ou os prompts, versionar os parâmetros, repetir a regressão e reservar mudanças inéditas para confirmar a generalização. Os casos usados no diagnóstico da rc5 passam a integrar a regressão conhecida.

## Fechamento local

As correções 28.8.4 e 28.10 passaram no Mac. A medição 27.10 foi concluída com 841 chamadas, sem novas chamadas no replay. A etapa 28.11 gerou os pacotes locais e continua aberta para homologação nativa no Windows e CI hospedado. A decisão 27.11 é manter a política atual. Os resultados de 25 casos não justificam mudar o padrão. Consulte as [tabelas por modo e as limitações da medição](resultado-rc5.md).

Os três pontos de refinamento e a nova medição continuam no [roteiro da rc6](roadmap-rc6.md).
