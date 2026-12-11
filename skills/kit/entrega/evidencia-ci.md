# Evidência dos gates no CI

Quando o projeto usa o Kit, leia o relatório dos gates publicado pela execução do CI: no
GitHub, o arquivo `quality-gates.json` dentro de um artefato chamado `quality-gates.` mais
oito caracteres aleatórios; no Azure DevOps, o artefato `quality-gates-<JobId>` com o arquivo
`quality-gates-<JobId>.json`. Confira `head_sha`, `base_sha` e `kit_version` antes de usar o
resultado na revisão. Para reproduzir localmente, use a mesma revisão e versão do Kit com os
argumentos de `reproduce`. Se o relatório indicar alterações locais, considere também o
conteúdo avaliado além do commit.

Use as regras e os locais dos apontamentos para investigar violações. Se `error.kind`
indicar falha de ambiente, verifique a causa antes de editar código. Registre os estados
`PULADO` e `NAO_EXECUTADO` ao relatar a verificação. Quando `policy_changes` apontar uma
mudança, registre o diff de política para os responsáveis revisarem no provedor.
