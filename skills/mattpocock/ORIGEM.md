# Origem das skills desta pasta

Cópia fixada, sem nenhuma alteração, de skills do repositório
[mattpocock/skills](https://github.com/mattpocock/skills), de Matt Pocock, licença MIT
(o arquivo `LICENSE` desta pasta é o original e deve acompanhar toda cópia).

| Dado | Valor |
|---|---|
| Repositório de origem | https://github.com/mattpocock/skills |
| Commit copiado | `b2fb44151ea2afdfc7a15b5928eff495285e2dc4` (2026-12-07) |
| Caminhos de origem | `skills/engineering/tdd`, `skills/engineering/code-review`, `skills/engineering/retro`, `skills/engineering/codebase-design`, `skills/productivity/writing-for-agents` |

## Por que uma cópia fixada

O repositório de origem muda quase todo dia, e o plugin oficial se atualiza sozinho. Com a
cópia, o comportamento do agente só muda quando alguém revisa a diferença e atualiza esta
pasta por PR, como o resto do kit.

## O que entra e o que ficou de fora

- **`tdd`, `code-review` e `retro`:** as três do piloto.
- **`writing-for-agents`:** dependência do `retro`, cujo primeiro passo chama essa skill.
- **`codebase-design`** é a referência consultada pelo `tdd` quando a forma da interface
  de teste está em dúvida. A cópia inclui o `SKILL.md` e os dois materiais que ele referencia.
- A configuração do rastreador de tickets continua a cargo do projeto. O `code-review`
  aceita o caminho da especificação na chamada.

## Como atualizar

1. Clone o repositório de origem e veja o que mudou nos caminhos acima entre o commit
   fixado e o novo: `git diff b2fb441..<novo> -- skills/engineering/tdd skills/engineering/code-review skills/engineering/retro skills/engineering/codebase-design skills/productivity/writing-for-agents`.
2. Leia a diferença. Mudança de comportamento (passos, gatilhos, subagentes) merece teste no
   projeto do piloto antes de seguir.
3. Substitua os arquivos pelos do novo commit, sem editar, e troque o commit nesta tabela.
4. Se precisar de uma alteração nossa, não edite aqui: registre-a neste arquivo, com o motivo,
   para que a próxima atualização não a perca.
