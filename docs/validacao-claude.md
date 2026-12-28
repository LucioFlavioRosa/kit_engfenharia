# Validação da migração com Claude Code e Codex

Use a versão exata instalada no projeto. Um ensaio na `v2.0.0` vale para essa versão.
Para avaliar as mudanças das etapas 26 e 27, repita o ensaio na
[candidata da v2.1](roadmap-v2-1.md) com os mesmos casos e a mesma configuração.

## Pedido para colar no Claude Code

> Estou migrando da v0.7.14 para a v2.0.0. Siga este roteiro em uma cópia local
> isolada. Preserve meu trabalho, as regras do projeto e a versão instalada no
> ambiente original. Primeiro valide migração, gates e reversão local. Faça as
> revisões com os dois CLIs somente em um repositório sintético separado, com
> as contas autorizadas para esse teste. Não envie material do cliente aos CLIs.
> Não faça push, publicação, comentário em PR ou mudança de tag. Informe o
> resultado por cenário, diferencie prévia, simulação, execução real e bloqueio.
> Devolva somente a tabela agregada indicada no final deste roteiro.

## 1. Conferir a migração no consumidor

1. Registre a versão real com `python -m pip show quality-gates`, o commit e
   a referência do CI. Preserve o ambiente anterior. Se a atualização já ocorreu,
   recrie a linha de base em uma cópia do commit anterior. Use ambientes virtuais
   separados com as dependências do projeto.
2. Compare testes e gates completos nas duas versões, usando a mesma mudança e base.
   Registre falhas que já existiam. Use o [guia de instalação](inicio-rapido.md)
   para fixar `@v2.0.0`. Confira `python -m pip check`, `quality-gates doctor` e
   `quality-gates init --dry-run` antes de aceitar arquivos novos.
3. Confira o diff da configuração e do CI. O pacote local e a referência do
   workflow são independentes. Preserve regras personalizadas, limiares,
   comandos de testes, serviços e arquivos já editados. Repita a prévia para
   verificar que não surgiram alterações inesperadas.
4. Exercite uma mudança simples e uma regressão deliberada em cópia descartável.
   Compare `quality-gates quick --plan`, `quality-gates quick` e `quality-gates`.
   Uma falha conhecida nos testes deve reprovar os gates completos.
5. Teste a [reversão](adocao.md#piloto-e-reversão) na cópia, restaurando o pacote
   anterior **e** os arquivos do commit original. Repita testes e gates.
   Não use `update` para pressupor funcionalidades da v0.

## 2. Conferir as duas direções sem dados do cliente

Em um repositório temporário independente, configure um projeto Python mínimo
com testes, perfil recomendado, `[cross_review]` e `judge = true`. Use o mesmo
conjunto de especialistas nos dois sentidos, por exemplo `auto_specialists = ["logic"]`.
Siga o [primeiro uso](inicio-rapido.md) para validar os pré-requisitos e a
arquitetura. Nunca copie arquivos do consumidor. Garanta um commit de base
com `def allowed(n): return n <= 12` em `app/rules.py`.

Para cada cenário faça um commit local separado a partir da mesma base.
Use como especificação externa `Para inteiros, aceitar até 12 inclusive.
Para n=12 o resultado esperado é true.`

| Cenário | Nova expressão | Resultado esperado |
|---|---|---|
| Regressão | `return n < 12` | Apontar e confirmar a perda do valor 12. |
| Controle | `return n < 13` | Nenhum defeito confirmado. |

Com a árvore limpa, execute na raiz do repositório sintético. Neste exemplo
cada cenário tem exatamente um commit após a base. A pasta de saída é nova
a cada execução.

```bash
pasta=$(mktemp -d)
printf '%s\n' 'Para inteiros, aceitar até 12 inclusive. Para n=12 o resultado esperado é true.' > "$pasta/regra.md"
quality-gates --base HEAD~1 --report-json "$pasta/gates.json"
for autor in claude codex
do
  quality-gates review "$pasta/gates.json" --spec "$pasta/regra.md" --author "$autor" --risk critical --plan
done
```

Só após conferir os planos e a autorização para consumir a cota de ambos os
CLIs, execute no mesmo terminal. Use uma sessão independente se o ambiente
impedir a chamada a outro Claude Code. Registre bloqueios sem contorná-los.

```bash
for autor in claude codex
do
  quality-gates review "$pasta/gates.json" --spec "$pasta/regra.md" --author "$autor" --risk critical --sample --run --output "$pasta/$autor.json"
done
```

`--sample` identifica o ensaio no histórico. `--author claude` aciona Codex como revisor e Claude como avaliador.
`--author codex` inverte os papéis. A opção simula a autoria para controlar o
experimento. Confira `cross_review.calls` e `decisions`. Um relatório sem
candidatos não testa o avaliador. Um controle sem chamadas ao avaliador é normal.
Exija uma chamada concluída de cada provedor em cada papel para declarar que as
duas direções foram exercitadas. Uma prévia, um login ou o replay de `calibrate`
isoladamente não demonstram essa integração.

## 3. Compartilhar só resultados agregados

| Versão do kit e dos CLIs | Cenário | Autor | Revisor e avaliador efetivamente chamados | Gates e revisão | Candidatos, confirmados, inconclusivos | Chamadas, tempo e tokens | Pendência |
|---|---|---|---|---|---|---|---|

Indique o modelo quando informado ou `desconhecido`. Use `indisponível` quando
faltar medição. Omita nomes de clientes, caminhos, credenciais, prompts, trechos
de código, diffs e relatórios brutos. Estes dois casos validam a integração.
A medição de utilidade diária requer uma amostra de uso real.
