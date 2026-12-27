# Comentários de revisão e feedback por achado

Para reunir os achados e o estado dos gates em um único comentário, consulte [quality-comments summary](fluxo-v2.md#3-conferir-o-resumo-antes-de-publicar).

O comando opcional `quality-comments` usa o JSON da [revisão cruzada](revisao-cruzada.md)
ou da [revisão de lógica](revisao-logica.md). Ele consulta o PR aberto e trabalha com
`ai_review.findings` confirmados na versão nova do código. Ignora achados marcados como
preexistentes. Não chama modelos, não aprova o PR e não altera os gates.

## Preparação

Instale o checkout do kit com `python -m pip install ./gates`. Execute o comando no
clone do projeto com o histórico do PR e da branch de destino. O kit verifica se o
HEAD remoto coincide com o relatório, se a base é o ancestral comum e se cada linha
foi adicionada no diff. Use um relatório limpo e confiável. Inspecione sua evidência
antes de publicar. Execute apenas código confiável com acesso a credenciais.

Use sempre a mesma identidade para publicar e recuperar respostas. Cada execução
reconhece apenas comentários dessa identidade com a marca do kit. Configure o segredo
no ambiente do processo e limite o acesso ao repositório necessário.

- GitHub.com usa `GH_TOKEN` de usuário com acesso a `/user` e leitura de pull requests.
  Para publicar, habilite escrita em pull requests. Uma sessão do GitHub CLI permite
  usar `export GH_TOKEN="$(gh auth token)"` localmente. Tokens de instalação sem
  acesso a `/user` não são compatíveis.
- Azure DevOps Services usa `AZURE_DEVOPS_EXT_PAT` com acesso ao projeto e ao código,
  incluindo escrita de comentários para publicar. Informe organização, projeto e
  repositório. Use PRs com iterações disponíveis.

## Uso no dia a dia

Exemplo em Bash na raiz do projeto. Substitua o destino, o número e o arquivo.
Escolha apenas uma das linhas de configuração.

```bash
destino=(--provider github --repo dono/repositorio --pr 42)
# destino=(--provider azure --repo "org/Meu Projeto/repositorio" --pr 42)

quality-comments plan revisao.json "${destino[@]}"
quality-comments publish revisao.json "${destino[@]}"
quality-comments feedback revisao.json "${destino[@]}" --output respostas.json
```

1. `plan` consulta a plataforma e mostra por ID o que seria criado (`POST`), editado
   (`PATCH`) ou mantido (`unchanged`). Nenhum comentário é enviado.
2. `publish` recalcula o plano e escreve apenas as diferenças. Uma conversa por
   achado permite responder separadamente a dois problemas na mesma linha.
3. `feedback` lê as respostas enquanto o PR está aberto e grava uma nova cópia do
   relatório, incluindo `pr_comments.actions` e os campos de `feedback` de cada achado.
   `missing` indica que o kit não encontrou uma conversa correspondente.
   O comando preserva o `exit_code` dos gates e recusa sobrescrever a saída.

## Como responder

Em uma resposta direta ao comentário do kit, envie uma linha como a seguinte.

```text
/kit util=sim falso_positivo=nao duplicado=nao resolvido=sim
```

Use um ou mais campos com `sim` ou `nao`. Eles correspondem a `useful`, `false_positive`,
`duplicate` e `addressed` no [contrato v1](achados-ia.md). Campos omitidos permanecem
desconhecidos ou preservam o valor anterior. Por campo, vence a última resposta válida
na ordem de criação. O kit ignora comandos com campos repetidos ou inválidos, texto
livre e reações. Qualquer participante pode responder. A marca de resolução é uma
declaração do participante e não fecha a conversa nem comprova uma correção.

## Atualizações e recuperação

O marcador no final do comentário identifica o achado sem expor seu ID. Quando o ID
muda, o kit procura categoria e evidência iguais na mesma linha atual da plataforma.
Para uma nova descrição em uma conversa existente use `--link NOVO=ANTIGO` nos
comandos de plano e publicação. Para um problema adicional na linha use
`--link NOVO=+`. Substitua os nomes pelos IDs do relatório. A opção é repetível.
Se a linha de uma conversa existente ficar obsoleta, confira o diff manualmente.
O kit não apaga nem fecha conversas antigas. Evite remover a marca ou trocar a conta.

Execute uma publicação por vez em cada PR. As APIs não oferecem transação para o
lote inteiro. Em caso de erro (saída 2), algumas chamadas podem ter sido aceitas.
Confira o PR, atualize o relatório se o código mudou e rode `plan` antes de repetir.
A publicação e a coleta são optativas e ficam fora dos workflows padrão.

## Validação

`python -m pytest gates/tests/test_pr_comments.py -q` usa Git local e respostas HTTP
simuladas das duas plataformas. A validação em um PR real no Azure está pendente.
Para reproduzir em um projeto de teste, publique um exemplo, confira arquivo e linha,
repita até obter `unchanged`, responda com `/kit util=sim`, atualize o texto do mesmo
achado e confira o mesmo ID remoto e `feedback.useful` na cópia.

Referências das APIs de [comentários do GitHub](https://docs.github.com/en/rest/pulls/comments),
[conversas no Azure](https://learn.microsoft.com/en-us/rest/api/azure/devops/git/pull-request-threads/create?view=azure-devops-rest-7.1)
e [edição de comentários no Azure](https://learn.microsoft.com/en-us/rest/api/azure/devops/git/pull-request-thread-comments/update?view=azure-devops-rest-7.1).

## Histórico local

A revisão cruzada, a publicação e a coleta de feedback alimentam o
[histórico do projeto](historico.md). Use `--sample` na revisão cruzada para
excluir ensaios ou `QUALITY_HISTORY=off` para desligar a gravação automática.

## Exigir reprodução

Use o relatório produzido por [quality-regression](regressao.md) com a opção
`--reproduced-only` em `plan` e em `publish` para selecionar achados com regressão
reproduzida nos commits do PR. O filtro não modifica os achados nem remove
comentários anteriores. Colete o feedback sem essa opção.
