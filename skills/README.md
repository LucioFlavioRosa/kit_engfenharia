# Skills em piloto

O [guia de primeiro uso](../docs/inicio-rapido.md) mostra como a candidata
2.0.0rc2 prepara `entrega`, `rodada`, `tdd` e `code-review` para Claude Code e
Codex. Os demais itens do catálogo continuam opcionais.

Cópias fixadas, sem alteração, de skills de outros projetos de código aberto (`mattpocock/` e
`cloudflare/`), mais uma skill própria do kit (`kit/`). Cada cópia traz a licença original e
um `ORIGEM.md` com o commit copiado e como atualizar. O kit não depende de nenhuma: retirar é
apagar as pastas.

| Pasta | Skills | Origem | Para que serve |
|---|---|---|---|
| [`mattpocock/`](mattpocock/README.md) | `tdd`, `code-review`, `retro`, `codebase-design` e `writing-for-agents` | [mattpocock/skills](https://github.com/mattpocock/skills), MIT | Julgamento que os gates não cobrem: testes que verificam de verdade, revisão em dois eixos e melhoria do ambiente do agente |
| [`kit/`](kit/README.md) | `entrega` e `rodada` | Própria do kit | `entrega`: do pedido ao PR em rascunho num fluxo só, disparada sozinha em pedido que altere código e encadeando `tdd` e `code-review`. `rodada`: de um plano com fases a uma fila de PRs em rascunho, com o estado em arquivo, para rodar sem a pessoa por perto. Precisam das skills de `mattpocock/` |
| [`cloudflare/`](cloudflare/ORIGEM.md) | `security-audit` | [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill), MIT | Auditoria de segurança por subagentes. Revisão sob demanda, complementar aos checks defensivos opcionais de CI |

Isto é um **piloto**. Nenhuma foi medida pelo kit; a evidência de que ajudam é a que o piloto
gerar. Os critérios de decisão estão no [README do `mattpocock/`](mattpocock/README.md#critérios-do-piloto-duas-semanas-um-projeto).

## Instalar num projeto

Na raiz do projeto, com este repositório clonado ao lado (ajuste o caminho do kit):

```powershell
$kit = "..\kit_engfenharia\skills"
foreach ($destino in ".claude\skills", ".agents\skills") {
    New-Item -ItemType Directory -Force $destino | Out-Null
    foreach ($origem in "mattpocock", "cloudflare", "kit") {
        Get-ChildItem "$kit\$origem" -Directory | Copy-Item -Recurse -Force -Destination $destino
        if (Test-Path "$kit\$origem\LICENSE") {
            New-Item -ItemType Directory -Force "$destino\_$origem" | Out-Null
            Copy-Item "$kit\$origem\LICENSE", "$kit\$origem\ORIGEM.md" "$destino\_$origem" -Force
        }
    }
}
```

- `.claude\skills` é onde o Claude Code procura skills do projeto. `.agents\skills` é o
  equivalente que o Codex e outros agentes leem; confirme na primeira sessão do Codex que ele
  lista as skills.
- A `entrega` só funciona com `tdd` e `code-review` instaladas no mesmo projeto, e a `rodada`
  com as três: copie as origens juntas, como no bloco acima.
- As pastas `_mattpocock` e `_cloudflare` levam a licença e a origem junto com a cópia. Não
  têm `SKILL.md`, então nenhum agente as trata como skill.
- Durante o piloto, esconda as pastas do git só na sua máquina
  (`Add-Content .git\info\exclude ".claude/"` e o mesmo para `".agents/"`), para as skills
  ficarem disponíveis em qualquer branch e nada ir para um commit por engano. Ao fim do piloto,
  se ficarem, commite com `git add .claude/skills .agents/skills`, nunca `git add .claude`
  inteiro: o `settings.local.json` fica lá.
- Feche e abra a sessão do agente depois de copiar, para ele listar as skills.

## Usar a `security-audit`

- **Pergunta ou revisão pontual de segurança:** ela responde sem criar arquivos (modo de
  orientação). Ex.: "revise a segurança deste endpoint".
- **Auditoria completa:** só roda quando o pedido é explícito, como "faça uma auditoria de
  segurança deste código". Comece pelo perfil `quick` e, se possível, restrinja o escopo a um
  caminho ou à diferença entre dois commits, e defina um orçamento máximo de agentes. A
  auditoria usa muitos subagentes e gasta bem mais tokens que uma revisão comum.
- **Onde fica o resultado:** fora do projeto, em `~/security-audit-skill/<repositorio>/run-<N>`
  (`REPORT.md`, `FINDINGS-DETAIL.md`, `NEEDS-VALIDATION.md` e os JSON). Nada entra no
  repositório, a menos que você escolha uma pasta ignorada pelo git.
- **Execução de código do alvo:** a skill só roda código do projeto dentro de um sandbox do
  sistema operacional, sem rede. Sem sandbox (o caso comum numa máquina Windows de
  desenvolvimento), ela não executa nada e marca o item como `needs_validation` com um plano
  de validação. Ela nunca testa endpoints em produção.
- **Precisa de** Node.js, para os validadores dos resultados.
- **Leia o relatório como hipótese.** O que a skill chama de confirmado foi verificado por
  outro agente, não por uma pessoa: um achado crítico merece revisão humana antes de agir.
- **Critério do piloto:** quantos achados `confirmed` eram reais, quantos eram ruído e quanto
  custou a rodada. Sem achado real em duas rodadas, retire.
