# Testes de regressão por achado

Para testar o mesmo comportamento em um commit de correção, consulte [quality-regression verify](fluxo-v2.md#2-verificar-se-uma-correção-funciona).

Use `quality-regression` para verificar um achado confirmado da [revisão cruzada](revisao-cruzada.md)
ou da [revisão de lógica](revisao-logica.md). O teste usa o comportamento exigido pela
especificação atual. A versão anterior serve de controle.

O fluxo é manual. A revisão diária, o benchmark e os gates dos consumidores não
executam esses testes automaticamente.

## Quando usar

Escolha uma função pública isolada que aceite argumentos posicionais e devolva dados
JSON. Forneça um exemplo concreto com entrada e resultado esperado. O arquivo deve
estar nos dois commits com o mesmo caminho, ter até 128 KiB, ser UTF-8 e conter uma
linha adicionada correspondente ao achado.

| Ambiente | Escopo |
|---|---|
| Python | Arquivo `.py` com função síncrona de módulo e biblioteca padrão |
| JavaScript | Arquivos `.js` e `.mjs` tratados como módulos ES com exportação nomeada |
| TypeScript | Arquivo `.ts` com exportação nomeada e tipos removíveis pelo Node 22 |

O teste carrega apenas o arquivo selecionado. Código com imports locais, frameworks,
banco, serviços ou dependências externas exige outra estratégia de teste. Erros de
importação, exceções, limites de recursos e saídas extras podem tornar o resultado
inconclusivo. O teste observa o retorno da função. Não mede cobertura da linha nem
prova sozinho qual trecho causou a diferença.

## 1. Preparar o ambiente

Instale o checkout do kit com `python -m pip install ./gates`. Em um ambiente Docker
Linux confiável, obtenha previamente a imagem da linguagem que vai testar.

```bash
docker pull python:3.12-slim
docker pull node:22-slim
```

O comando fixa o ID da imagem local nas seis tentativas. A execução não baixa
imagens, não monta o projeto e não repassa credenciais do host. Cada tentativa
usa um contêiner descartável sem rede, com usuário sem privilégios, raiz somente
leitura, 8 MiB temporários, uma CPU, 256 MiB de memória, 32 processos e 15 segundos.
O módulo é código executável do PR. Use um ambiente descartável para alterações de
terceiros. Um programa hostil pode manipular sua própria saída. Trate os resultados
como evidência para revisão humana. Não execute o arquivo exportado diretamente
contra módulos desconhecidos na máquina de trabalho.

## 2. Gerar e conferir a proposta

No clone do projeto com os dois commits disponíveis, use o ID de
`ai_review.findings` e a especificação vigente. Neste exemplo a regra diz que
`price(5)` deve retornar 10. Escolha caminhos de saída novos.

```bash
quality-regression generate revisao.json --finding REV-1 --spec regra.md \
  --provider codex --output plano.json
```

Use `--provider claude` para o Claude Code. `--model` escolhe o modelo. A chamada
opcional envia contexto do diff, especificação e hipótese sanitizados ao CLI,
consome cota e fica fora do histórico de custos da revisão cruzada. O modelo
propõe dados. O kit cria o código do teste a partir de um modelo fixo.

Sem consultar IA, substitua `--provider codex` por `--example exemplo.json`.
O exemplo abaixo exige que a citação conste literalmente em `regra.md`.

```json
{
  "intent": "preserve",
  "function": "price",
  "args_json": "[5]",
  "expected_json": "10",
  "requirement": "Preservar o dobro do valor. price(5) deve retornar 10."
}
```

Confira função, argumentos, resultado esperado e citação no plano antes de prosseguir.
A validação da citação não garante a interpretação correta da regra. Se o exemplo
estiver errado, ajuste o JSON de exemplo e gere outro plano. Use apenas dados
sintéticos. Para `intentional` ou `unclear`, os outros campos podem ser strings vazias.

## 3. Executar contra os commits

```bash
quality-regression check revisao.json plano.json --spec regra.md \
  --output verificacao.json --test-output teste_price.py
```

Use extensão `.mjs` para JS e TS. O kit reconstrói o teste e rejeita divergência
de plano, especificação, localização, evidência ou commits. Lê os arquivos do Git
sem checkout. A cópia mantém o relatório original e acrescenta `regression` por ID,
com tentativas, identificação do teste, imagem e hashes das saídas divergentes.
Para verificar outro achado use a última cópia como entrada e uma nova saída.

| Resultado | Significado | Saída de check |
|---|---|---|
| `reproduced` | Passou 3/3 na base e falhou 3/3 na alteração, com o mesmo retorno divergente | 1 |
| `not_reproduced` | As duas versões atenderam ao exemplo | 0 |
| `changed_as_expected` | Apenas a versão nova atendeu ao exemplo | 0 |
| `preexisting` | A base já falhava e a versão nova também falha | 0 |
| `unstable` | Houve variação de resultado entre repetições da mesma versão | 0 |
| `intentional` ou `unclear` | Mudança intencional ou requisito insuficiente, sem execução | 0 |
| `inconclusive` | Houve erro de execução ou tempo excedido | 2 |

Entradas inválidas ou imagem ausente também retornam 2. O código 0 indica ausência
de regressão demonstrada, sem aprovar o PR. Apenas `reproduced` exporta o teste com
`--test-output`. Três repetições ajudam a identificar instabilidade sem eliminá-la.
Revise o teste antes de incorporá-lo à suíte do projeto.

## 4. Usar a evidência no PR

Em [quality-comments](comentarios-pr.md), acrescente `--reproduced-only` tanto em
`plan` quanto em `publish`, usando `verificacao.json`. Assim só entram os confirmados
com reprodução estável no par de commits. Confira o plano antes de publicar. Os
demais achados continuam disponíveis no JSON. Sem essa opção a política da etapa 6
continua valendo. A coleta de feedback permanece independente.

## Validação do kit

Na raiz do kit, `KIT_DOCKER_TESTS=1 python -m pytest gates/tests/test_regression.py -q`
inclui os testes em Docker. O CI do próprio kit prepara as imagens. Para validar o
prompt com o CLI autenticado, use
`promptfoo eval -c evals/regression/promptfooconfig.yaml -j 1 --no-cache`.
Os cenários sintéticos cobrem preservação de regra, mudança intencional e falta
de especificação. O provedor padrão é Codex. Use `REVIEW_CLI=claude` para Claude.
