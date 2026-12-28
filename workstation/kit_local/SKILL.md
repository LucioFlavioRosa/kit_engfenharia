---
name: kit-ambiente
description: Preparar, iniciar, testar ou encerrar um ambiente local com o Kit de Engenharia. Funciona a partir de uma pasta vazia, com Claude Code ou Codex.
---

Quando o consultor pedir para preparar um ambiente, use o comando local `kit` e consulte `kit --help`. Responda no idioma da pessoa. Comece pelo estado, cliente e próxima ação. Guarde detalhes para quando forem necessários.

1. Confira `kit environments --json`. Em pasta vazia use o cadastro aprovado ou solicite o apelido, pasta e URLs que faltarem. Não suponha o destino quando houver mais de um. Use sempre `--client` explícito.
2. Para cliente novo use `kit init --client loja --root PASTA --repo api=URL --repo web=URL` e confira a prévia. Acrescente `--apply` se o pedido autorizar o clone. Um clone não autoriza executar scripts, instalar ferramentas globais ou enviar dados aos agentes.
3. Confira `kit doctor --client loja --json` e `kit prepare --client loja`. Inspecione arquivos de configuração e comandos locais antes de confirmar confiança. Execute a preparação com `--apply` e, somente se autorizado, `--trust`. A confiança vale para a configuração conferida. Não marque um ambiente como pronto se houver pendências obrigatórias.
4. Para começar ou encerrar o dia, use `kit start` ou `kit finish` com o cliente e `--apply`. Para verificar, use `kit status`. Para teste ou validação, use `kit test`, `kit quick` ou `kit check` conforme o pedido e a política do projeto. Use `kit repair` para examinar a recuperação e valide de novo depois de aplicar.
5. Preserve branches, arquivos, credenciais e volumes. Não execute operações contra produção. Não autorize publicação, revisão externa, envio de segredos, limpeza de dados ou instalação administrativa por inferência. Nunca envie logs sem sanitização. Se uma etapa falhar, mostre o que pode ser retomado e o que já funcionou. Não substitua a integração contínua por uma prévia local.
