# Módulo de ciência de dados

`profile = "datascience"` no `quality-gates.toml`. Roda **todos os gates do
[módulo Python](modulo-python.md)** e mais três. Os gates de Python só alcançam arquivos
`.py`; estes cobrem o que é próprio de um projeto de dados. Modelo de configuração em
`examples/quality-gates.datascience.toml`.

| Gate | O que pega | Resultado |
|---|---|---|
| notebooks | Notebook alterado com resultado salvo; função ou classe nova dentro de notebook | Bloqueia |
| arquivos | Arquivo de dados ou de modelo dentro do git; arquivo acima de 1 MB | Bloqueia |
| modelo | Métrica do modelo pior que a referência versionada | Bloqueia; opcional |

## notebooks

Vale para o notebook que o PR criou ou alterou:

- Não pode ter resultado salvo nas células. Resultado salvo leva dado para dentro do git e
  incha o repositório. Limpa-se com `jupyter nbconvert --clear-output --inplace <arquivo>`.
- Não pode ganhar função nem classe. A lógica vai para um `.py` do pacote, onde os testes e
  os outros gates alcançam. O que já estava no notebook antes do PR não bloqueia.
- Notebook que precisa guardar o resultado, como um relatório, entra em
  `notebook_outputs_allowed`.

## arquivos

Vale para o arquivo que o PR criou ou alterou:

- Arquivo de dados ou de modelo não entra no git, a não ser amostra para teste, na pasta de
  testes. Extensões: `data_extensions` (CSV, Parquet, Excel, pickle, pesos de modelo e
  bancos locais, por padrão). Onde pode ficar: `data_allowed` (`["tests/**"]`).
- Nenhum arquivo passa de 1 MB (`max_file_kb`, padrão 1024).
- Arquivo no Git LFS não é cobrado.

## modelo

É opcional: aparece como `DESLIGADO` até o projeto declarar o comando. O projeto fornece
duas coisas:

- um comando que avalia o modelo em um conjunto de validação fixo e grava, no caminho
  `{model_report}`, um JSON plano como `{"auc": 0.91, "perda": 0.38}`;
- um arquivo de referência com o mesmo formato, versionado no repositório.

```toml
profile = "datascience"
model_command = "{python} avaliar.py {model_report}"
model_baseline = "metricas/referencia.json"
model_higher_is_better = ["auc"]
model_lower_is_better = ["perda"]
```

O gate falha se alguma métrica ficar pior que a referência. É a mesma catraca da
complexidade, aplicada ao resultado do modelo.

- Se a métrica melhora, o gate passa e pede para atualizar a referência. É assim que o
  ganho fica travado.
- Se o próprio PR baixa a referência, o gate avisa e não bloqueia: quem aprova é o revisor
  obrigatório do arquivo. Inclua o arquivo de referência no CODEOWNERS.
- `model_tolerance` aceita uma oscilação pequena, para avaliação que não é exatamente
  reprodutível (`0.01` é 1% da referência).
- As métricas precisam ser finitas, com uma direção por métrica e uma tolerância finita
  e não negativa.
- Com `model_paths`, a avaliação roda quando o PR altera ou remove um dos caminhos
  listados ou quando muda a referência.
- O comando precisa conseguir avaliar dentro do pipeline: ou treina ali um modelo pequeno,
  ou baixa o artefato de onde ele fica guardado.
- Se o treino e a avaliação são scripts na raiz, liste-os em `entry_points`, para o código
  que eles usam não aparecer como sem uso.

## O que o módulo não confere

Erro de método, como vazamento de dados entre treino e validação. Isso se pega com testes
de contrato dos dados (esquema, faixas, nulos), que são testes comuns e entram no gate de
testes.

## Gate docstring

O módulo herda o gate `docstring` do [módulo Python](modulo-python.md#docstring-opcional): opcional, desligado por padrão.

## Limite conhecido

O módulo não rodou em projeto real; rodou em um projeto de exemplo ([o que foi
testado](testado.md)).
