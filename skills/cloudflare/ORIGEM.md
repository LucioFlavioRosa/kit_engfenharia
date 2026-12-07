# Origem da skill desta pasta

Cópia fixada, sem nenhuma alteração, da skill `security-audit` do repositório
[cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill), da
Cloudflare, licença MIT (o arquivo `LICENSE` desta pasta é o original e deve acompanhar toda
cópia).

| Dado | Valor |
|---|---|
| Repositório de origem | https://github.com/cloudflare/security-audit-skill |
| Commit copiado | `c1c8a8c1471069fb0e188eeaff69b8e8db6564a8` (2026-09-14) |
| Caminho de origem | `skills/security-audit` |

## O que ela faz

Auditoria de segurança de um código em seis fases (reconhecimento, caça por cobertura,
validação de cada candidato, saída estruturada, verificação independente e relatório), com
subagentes. Por padrão responde perguntas de segurança sem criar arquivos. A auditoria
completa só roda quando o pedido é explícito, e grava o resultado fora do repositório, em
`~/security-audit-skill/<repositorio>/run-<N>`.

## O que foi conferido antes de copiar

Leitura estática em 2026-12-07, não uma auditoria de segurança da skill:

- Os dois validadores (`validate-findings.cjs` e `validate-coverage-ledger.cjs`) usam só os
  módulos `fs`, `path` e `util` do Node: sem rede e sem execução de comandos.
- Nenhum arquivo traz URL, e-mail, comando de instalação ou caractere invisível.
- A skill exige que código do alvo só rode em sandbox do sistema operacional, sem rede; sem
  sandbox, ela não executa o código e registra o item como `needs_validation`.
- Os arquivos `*.test.cjs` usam `child_process` e **não foram executados** aqui.

## Por que uma cópia fixada

O repositório de origem pode mudar. Com a cópia, o comportamento do agente só muda quando
alguém revisa a diferença e atualiza esta pasta por PR, como o resto do kit.

## Como atualizar

1. Clone o repositório de origem e veja o que mudou entre o commit fixado e o novo:
   `git diff c1c8a8c..<novo> -- skills/security-audit`.
2. Leia a diferença. Mudança em regra de segurança de execução (sandbox, escrita, rede) merece
   atenção redobrada.
3. Substitua a pasta `security-audit` pela do novo commit, sem editar, e troque o commit nesta
   tabela.
4. Se precisar de uma alteração nossa, não edite aqui: registre-a neste arquivo, com o motivo,
   para que a próxima atualização não a perca.
