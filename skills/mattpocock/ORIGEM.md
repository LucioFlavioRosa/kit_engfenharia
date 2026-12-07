# Origem das skills desta pasta

Cópia fixada, sem nenhuma alteração, de skills do repositório
[mattpocock/skills](https://github.com/mattpocock/skills), de Matt Pocock, licença MIT
(o arquivo `LICENSE` desta pasta é o original e deve acompanhar toda cópia).

| Dado | Valor |
|---|---|
| Repositório de origem | https://github.com/mattpocock/skills |
| Commit copiado | `b2fb44151ea2afdfc7a15b5928eff495285e2dc4` (2026-12-07) |
| Caminhos de origem | `skills/engineering/tdd`, `skills/engineering/code-review`, `skills/engineering/retro`, `skills/productivity/writing-for-agents` |

## Por que uma cópia fixada

O repositório de origem muda quase todo dia, e o plugin oficial se atualiza sozinho. Com a
cópia, o comportamento do agente só muda quando alguém revisa a diferença e atualiza esta
pasta por PR, como o resto do kit.

## O que entra e o que ficou de fora

- **`tdd`, `code-review` e `retro`:** as três do piloto.
- **`writing-for-agents`:** dependência do `retro`, cujo primeiro passo chama essa skill.
- **Fora, de propósito:** `codebase-design` (o `tdd` só a consulta quando a forma da interface
  está em dúvida) e `setup-matt-pocock-skills` (configura o rastreador de tickets; o
  `code-review` pede por ela quando não encontra um, mas aceita o caminho de uma spec
  informado na chamada). Se faltarem na prática, copie do repositório de origem, no mesmo
  commit, e registre aqui.

## Como atualizar

1. Clone o repositório de origem e veja o que mudou nos quatro caminhos acima entre o commit
   fixado e o novo: `git diff b2fb441..<novo> -- skills/engineering/tdd skills/engineering/code-review skills/engineering/retro skills/productivity/writing-for-agents`.
2. Leia a diferença. Mudança de comportamento (passos, gatilhos, subagentes) merece teste no
   projeto do piloto antes de seguir.
3. Substitua os arquivos pelos do novo commit, sem editar, e troque o commit nesta tabela.
4. Se precisar de uma alteração nossa, não edite aqui: registre-a neste arquivo, com o motivo,
   para que a próxima atualização não a perca.
