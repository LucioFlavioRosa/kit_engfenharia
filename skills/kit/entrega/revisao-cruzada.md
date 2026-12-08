# Revisão cruzada

Leitura independente da mudança pelo **outro** agente: quem roda no Claude Code chama o Codex; quem roda no Codex chama o Claude Code. O revisor de outro modelo não herda as suposições de quem escreveu o código, e é por isso que ele vale. Só leitura: nenhuma edição, nenhum commit.

Roda uma vez, depois que o `code-review` próprio e as correções dele terminaram e antes do PR.

## 1. Preparar o pedido

Escreva o pedido num arquivo, para a chamada de linha de comando ficar curta e sem aspas aninhadas, em `$(git rev-parse --git-path revisao-cruzada.md)`:

```
Você é revisor independente, só leitura: não edite arquivo, não faça commit.
Revise a diferença `git diff <base>...HEAD` mais os arquivos novos (`git ls-files --others --exclude-standard`).
Spec: <caminho de entrega-plano.md e da especificação do projeto, se houver>.
Padrões: <AGENTS.md, CLAUDE.md, CONTRIBUTING.md e o que mais o repositório documentar>.
Relate por arquivo e trecho, cada achado com gravidade (alta, média, baixa):
1. requisito da spec ausente, parcial ou implementado errado;
2. violação de padrão documentado;
3. bug, caso de borda sem teste ou risco de segurança.
Até 400 palavras. Sem achado, diga "nenhum achado" e o que você conferiu.
```

`<base>` é o ponto de partida da branch (`git merge-base origin/<principal> HEAD`). Não inclua os achados do `code-review` próprio: a independência é o que se está comprando.

## 2. Chamar o outro agente

Rode em primeiro plano, na raiz do repositório (a revisão leva minutos).

**Você é o Claude Code, chame o Codex.** `codex exec` roda em sandbox somente leitura por padrão:

```
codex exec --sandbox read-only -c model_reasoning_effort="high" "Leia <caminho do arquivo do passo 1> e execute a revisão descrita nele."
```

`codex review --base <base>` também revisa a diferença, mas não aceita prompt junto (verificado só em scripts de terceiros, pode variar por versão), então não leva a spec: prefira o `codex exec`.

**Você é o Codex, chame o Claude Code.** `--permission-mode dontAsk` nega tudo o que pediria aprovação (edição, comando fora da lista) e deixa passar leitura de arquivo e os comandos listados:

```
claude -p "Leia <caminho do arquivo do passo 1> e execute a revisão descrita nele." --effort high --permission-mode dontAsk --allowedTools "Bash(git diff *)" "Bash(git log *)" "Bash(git show *)"
```

Os dois precisam estar instalados e autenticados na máquina (`codex --version`, `claude --version`).

**Esforço de raciocínio alto.** O padrão de cada CLI pode ser baixo ou nenhum (o Codex da máquina do piloto mostrava `reasoning effort: none`), e revisão rasa não serve a este passo. Por isso as duas chamadas pedem `high`. O cabeçalho que o `codex exec` imprime confirma o valor aplicado; se ele não mostrar `high`, ou se o `claude` rejeitar `--effort`, siga sem a opção e registre o valor usado nas *Observações* do PR.

## 3. Usar o resultado

Os achados entram na mesma triagem do passo 5 da `entrega` (aplicar, registrar, perguntar), junto com os do `code-review`. Achado que os dois revisores apontam sobe de importância. Não rode uma segunda rodada cruzada.

## 4. Quando não rodar

Comando não encontrado, sem autenticação, tempo esgotado ou sandbox sem rede: **não contorne** (não desligue o sandbox, não troque permissões). Escreva "revisão cruzada não rodou: <motivo>" no relatório final e na seção *Observações* do PR, e siga. Ausência registrada é o que mantém a garantia honesta.
