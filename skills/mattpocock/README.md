# Skills de apoio (piloto): tdd, code-review e retro

Três skills de [Matt Pocock](https://github.com/mattpocock/skills) (MIT), copiadas sem
alteração e fixadas num commit ([origem e atualização](ORIGEM.md)). Elas cobrem lacunas que
os gates não cobrem, porque tratam de julgamento, não de regra mecânica.

| Skill | Para que serve | Lacuna do kit que ela ataca |
|---|---|---|
| `tdd` | Construir test-first, uma fatia por vez, com os pontos de teste (seams) combinados antes | O gate de testes mede a cobertura das linhas alteradas, e um teste que repete o cálculo do código passa sem verificar nada. A skill trata isso como anti-padrão ("tautológico") |
| `code-review` | Revisar a diferença desde um ponto fixo em dois eixos, padrões e spec, com subagentes em paralelo | A correção do agente costuma mexer em funções antigas, e o gate não protege contra isso. O eixo da spec aponta comportamento que ninguém pediu. Os cheiros de código dele incluem "Duplicated Code" |
| `retro` | Olhar uma sessão e sugerir melhorias no ambiente do agente | Erro mecânico vira verificação automática e só julgamento vira regra escrita. Pode indicar o próximo gate |
| `writing-for-agents` | Guia de escrita de skills e de `AGENTS.md` | Não é do piloto: é dependência do `retro`, que o chama no primeiro passo |

Isto é um **piloto**. Nenhuma das três foi medida pelo kit; a evidência de que ajudam é a que
o piloto gerar (veja os critérios abaixo).

## Instalar num projeto

Na raiz do projeto, com este repositório clonado ao lado (ajuste o caminho do kit):

```powershell
$kit = "..\kit_engfenharia\skills\mattpocock"
foreach ($destino in ".claude\skills", ".agents\skills") {
    New-Item -ItemType Directory -Force $destino | Out-Null
    Get-ChildItem $kit -Directory | Copy-Item -Recurse -Force -Destination $destino
    New-Item -ItemType Directory -Force "$destino\_mattpocock" | Out-Null
    Copy-Item "$kit\LICENSE", "$kit\ORIGEM.md" "$destino\_mattpocock" -Force
}
```

- `.claude\skills` é onde o Claude Code procura skills do projeto. `.agents\skills` é o
  equivalente que o Codex e outros agentes leem; confirme na primeira sessão do Codex que
  ele lista as skills.
- A pasta `_mattpocock` leva a licença e a origem junto com a cópia. Não tem `SKILL.md`, então
  nenhum agente a trata como skill.
- Commite as pastas no projeto: a cópia fixada é parte do projeto, e quem clonar já a recebe.
- Feche e abra a sessão do agente depois de copiar, para ele listar as skills.

## Como usar no piloto

- **`tdd`**: ao construir uma funcionalidade ou corrigir um erro. A skill pede que os pontos
  de teste sejam combinados com você antes de escrever o primeiro teste; responda, não pule.
- **`code-review`**: depois que `quality-gates` passar, antes de abrir o PR:
  `/code-review origin/main` e, se houver spec, o caminho dela (por exemplo
  `/code-review origin/main docs/spec-x.md`). **Sem rastreador de tickets configurado**, diga na
  chamada que não há spec ou informe o arquivo, para o agente não pedir pela skill de
  configuração, que não está aqui. Cada chamada abre dois subagentes, então gasta mais tokens
  que uma revisão comum.
- **`retro`**: ao fim de uma sessão que deu errado ou ficou lenta, na própria sessão, antes de
  limpar o contexto: `/retro`. Trate cada sugestão como candidata: erro mecânico vira gate ou
  verificação, e só o resto vira regra no `AGENTS.md`.

## Critérios do piloto (duas semanas, um projeto)

Registre por PR, numa linha, para decidir se as skills ficam:

| Critério | Pergunta |
|---|---|
| Achado que o gate não pegou | O `code-review` apontou algo real que os gates deixaram passar? (edição em função antiga, comportamento não pedido, teste que não verifica) |
| Falso alarme | Quantos achados eram ruído? Se a maioria for, a skill custa mais do que rende |
| Custo | Quanto tempo e quantos tokens a revisão e o `tdd` somaram por PR? |
| Efeito do `retro` | Alguma sugestão virou verificação automática ou regra que evitou um erro repetido? |

Se o `code-review` não achar nada que o gate não achasse em duas semanas, retire-o. Retirar
é apagar as pastas; o kit não depende delas.

## Licença

As skills são de Matt Pocock, sob MIT (`LICENSE` nesta pasta). Este kit não as modifica.
