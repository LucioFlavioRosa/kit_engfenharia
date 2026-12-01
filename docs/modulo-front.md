# Módulo de front (TypeScript e JavaScript)

`profile = "typescript"` (ou `javascript`) no `quality-gates.toml`. Cobre TypeScript e
JavaScript, incluindo JSX e TSX. As ferramentas rodam por `npx`, nas versões fixadas pelo
kit, sem depender do `node_modules` do projeto: o resultado é o mesmo em todos os
projetos.

| Gate | O que pega | Ferramenta | Resultado |
|---|---|---|---|
| lint | Erros prováveis e código sem uso dentro do arquivo: import, variável e parâmetro | Biome | Bloqueia |
| arquitetura | Dependência na direção errada, conforme as regras do projeto | dependency-cruiser | Bloqueia |
| sem-uso | Arquivo que ninguém importa e export que ninguém usa | knip | Bloqueia |

## Padrões do módulo

| Chave | Padrão |
|---|---|
| `source` | `src` |
| `test_command` | `npm run test:coverage` |
| `coverage_report` | `coverage/lcov.info` |
| `duplication_ignore` | `**/*.test.*,**/*.spec.*` (no front os testes ficam ao lado do código, e bloco repetido em teste é comum) |
| `manifests` | `package.json` |

O gate de duplicação usa os formatos `typescript`, `tsx`, `javascript` e `jsx` do jscpd.

## O que o projeto precisa ter

- **Um script `test:coverage` no `package.json`** que rode os testes e grave a cobertura
  em `coverage/lcov.info`, listando todos os arquivos de produção. O motivo da lista está
  em "arquivo que nenhum teste executa", no [gate de testes](nucleo.md#gate-de-testes).
  `examples/quality-gates.typescript.toml` traz exemplos para Vitest e Jest.
- **Vitest:** a cobertura precisa do pacote `@vitest/coverage-v8` nas dependências de
  desenvolvimento.
- **`.dependency-cruiser.cjs` na raiz**, copiado de `examples/dependency-cruiser.example.cjs`
  e ajustado às pastas do projeto. O gate de arquitetura falha enquanto as regras não
  forem declaradas.
- **No pipeline**, `npm ci` como comando de instalação.

## Lint

Valem as regras recomendadas do Biome, com avisos tratados como erro. Se o projeto tem um
`biome.json`, ele é respeitado, mas import, variável e parâmetro sem uso continuam
bloqueando. O ESLint do projeto, se houver, não é rodado pelo kit.

**Como corrigir:** corrija o apontamento (vários têm correção automática,
`npx @biomejs/biome lint --write`); código sem uso se apaga; não silencie a regra com
`biome-ignore`.

## Arquitetura

As regras ficam no `.dependency-cruiser.cjs` do projeto. Projeto que já existe e tem
violações: gere a linha de base uma vez e faça commit do arquivo
`.dependency-cruiser-known-violations.json`. O gate passa a cobrar só violação nova.

```
npx -p dependency-cruiser@18.9.0 -p typescript@6.0.3 depcruise src --config .dependency-cruiser.cjs --baseline
```

**Como corrigir:** respeite a fronteira, movendo o código para o módulo certo ou usando a
pasta compartilhada. Não altere a regra para passar.

## Sem uso

Só bloqueia o que foi declarado em linha nova: arquivo ou export antigo sem uso não
bloqueia. Diferente do módulo Python, aqui os testes contam como uso.

**Como corrigir:** apague o export ou o arquivo que ninguém importa. Não crie um uso
artificial.

## Limites conhecidos

O módulo foi testado em um projeto React com Vite e Vitest. Não há teste com Next, Vue,
Angular ou Svelte, nem execução do Jest ([o que foi testado](testado.md)).
