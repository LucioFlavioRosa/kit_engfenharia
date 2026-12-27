# Revisão entre arquivos, correções e resumo do PR

As etapas 16 a 18 são opcionais na candidata `2.0.0rc1`. Instale o pacote a partir
do checkout da candidata com `python -m pip install ./gates` em um ambiente
isolado. Execute os comandos seguintes no projeto em revisão. Os gates continuam
independentes. A avaliação de 100 casos fica fora do fluxo diário.

## 1. Incluir contexto de outros arquivos

Use este recurso quando o efeito de uma mudança depende de quem chama a função,
dos contratos ou de testes fora do diff. Confirme se a política do projeto permite
enviar **também esses trechos** aos provedores da revisão e do Judge. A lista de
diretórios abaixo limita o contexto adicional. O diff segue as regras da
[revisão cruzada](revisao-cruzada.md). A sanitização não garante a remoção de
todas as informações sensíveis.

Adicione as opções à seção existente de `quality-gates.toml`.

```toml
[cross_review]
judge = true
codegraph_paths = ["src", "tests"]
codegraph_bytes = 6000
```

Por padrão a lista fica vazia e o kit não consulta o índice. Aceita até 32 raízes
relativas. Use `"."` somente se puder incluir todo o projeto. O limite vale para
o JSON de trechos em cada entrada, entre 512 e 12.000 bytes. O mesmo contexto
pode ser enviado em mais de uma chamada.

Para reutilizar o [índice local](antes-da-escrita.md), tenha a versão 1.6.7 do
executável `codegraph` no PATH. Exemplo com instalação em pasta temporária.

```bash
ferramentas=$(mktemp -d)
npm install --prefix "$ferramentas" @colbymchenry/codegraph@1.6.7
export PATH="$ferramentas/node_modules/.bin:$PATH"
codegraph init -y --local-only   # apenas se o índice ainda não existir
codegraph sync
```

Mantenha `.codegraph/` fora do Git. Depois de fazer commit da mudança, sincronize
o índice na raiz do checkout. Use a mesma base para a revisão inicial e para
a correção. Grave os relatórios fora do projeto.

```bash
pasta=$(mktemp -d)
base=$(git rev-parse origin/main)
quality-gates --base "$base" --report-json "$pasta/gates.json"
python -m quality_gates.cross_review "$pasta/gates.json" --plan \
  --author claude --risk critical --spec docs/regra.md
python -m quality_gates.cross_review "$pasta/gates.json" "$pasta/anterior.json" \
  --author claude --risk critical --spec docs/regra.md
```

O exemplo pressupõe que Claude escreveu uma alteração de risco crítico. Escolha
o risco pelo impacto real. Se o autor for Codex, use `--author codex`.
A prévia consulta o índice local, sem chamar os modelos. Confira `codegraph`
na prévia e `cross_review.codegraph` no relatório. O registro contém estado,
versão, tipos, quantidade de arquivos e bytes. O índice localiza referências e
o Git fornece o texto do commit. Só as linhas adicionadas ao diff podem receber achados.

| Estado | Como interpretar |
|---|---|
| `included` | Há trechos relacionados na entrada. |
| `empty` | Nenhum trecho elegível coube na seleção. |
| `stale` | Checkout, índice ou versão incompatível. Confira o HEAD e sincronize. |
| `unavailable` | Ferramenta ausente, consulta incompleta ou erro de leitura. |

Nos três últimos casos, a revisão usa apenas o contexto anterior. O kit busca
nos seis primeiros arquivos elegíveis em Python, JavaScript e TypeScript, com até
três símbolos e até seis trechos de oito linhas. Prioriza testes, contratos,
chamadores e impactos. A identificação de contratos pelo caminho e a extração
de símbolos em JS e TS são heurísticas. Arquivos ocultos, links simbólicos,
dependências vendorizadas e arquivos acima de 128 KiB ficam fora dos trechos.

## 2. Verificar se uma correção funciona

Escolha um achado confirmado que tenha um [exemplo de regressão](regressao.md).
Substitua `REV-1` pelo identificador real. Confira o exemplo, a especificação e
o teste gerado. Prefira casos pequenos e determinísticos em uma função isolada.
Prepare previamente as imagens Docker descritas no guia de regressão.

```bash
quality-regression generate "$pasta/anterior.json" --finding REV-1 \
  --spec docs/regra.md --example exemplo.json --output "$pasta/plano.json"
```

Após o commit de correção, repita os gates e a revisão no mesmo projeto.
Mantenha a especificação e a base. Se usar CodeGraph, execute `codegraph sync`
antes da segunda revisão.

```bash
quality-gates --base "$base" --report-json "$pasta/gates-novos.json"
python -m quality_gates.cross_review "$pasta/gates-novos.json" "$pasta/novo.json" \
  --author claude --risk critical --spec docs/regra.md
quality-regression verify "$pasta/anterior.json" "$pasta/novo.json" \
  --spec docs/regra.md --plan "$pasta/plano.json" --output "$pasta/verificado.json"
```

Os relatórios devem vir de commits limpos. O novo deve descender do anterior.
Repita `--plan` para outros achados. O comando preserva os originais e acrescenta
`fix_verification` à cópia do novo relatório. O plano deve coincidir com o achado
e a especificação. A verificação não chama IA.

| Resultado | Regra |
|---|---|
| `resolved` | Mesmo teste e imagem. A base passa três vezes, o original falha de modo estável e a correção passa três vezes, sem confirmação conflitante. |
| `pending` | A falha reproduzida persiste ou a nova revisão confirma novamente arquivo, categoria e evidência textual idênticos. |
| `inconclusive` | Falta prova, o teste é instável, há conflito com uma confirmação ou a execução está indisponível sem outra evidência. |

O retorno é 0 quando todos estão resolvidos, 1 com pendência e 2 se houver
incerteza ou erro de entrada. Confira a saída e a existência do relatório.
Silêncio em uma nova revisão e feedback `addressed` não comprovam a correção.
Um teste verde só comprova o comportamento do exemplo exercitado.

## 3. Conferir o resumo antes de publicar

Use o JSON de revisão ou a cópia verificada. Sem `--output`, a prévia sai no
terminal. Sem `--publish`, o comando é local.

```bash
quality-comments summary "$pasta/verificado.json" --output "$pasta/resumo.md"
```

Confira risco, autor, revisor, gates, cobertura informada, achados por perfil,
repetições, decisões inconclusivas, correções, duração e consumo. O resumo exibe
até 20 confirmações em detalhe. O JSON preserva as demais. Use `--rates tarifas.json`
com a [tabela de preços do histórico](historico.md) para estimar custos quando
houver medições e modelo identificável. Informação ausente não equivale a custo zero.

Somente após conferir o conteúdo e com autorização do projeto, siga a
[configuração de acesso](comentarios-pr.md) e escolha um destino.

```bash
quality-comments summary "$pasta/verificado.json" --publish \
  --provider github --repo dono/repositorio --pr 42
# Para Azure, substitua os argumentos de destino por
# --provider azure --repo "org/Meu Projeto/repositorio" --pr 42
```

O comando cria ou atualiza um resumo marcado da mesma identidade. Confere
novamente o commit remoto antes de escrever e recusa múltiplos resumos próprios.
Use a mesma opção de preços na prévia e na publicação. O resumo complementa os
comentários por linha. O responsável pelo PR continua tomando a decisão final.
