# RC9 • validação independente no Windows antes da tag

Este roteiro é para o assistente. O consultor fornece a origem do kit, os links, o objetivo e as permissões necessárias. Todas as operações técnicas ficam com o assistente.

## Preparação

1. Use o SHA completo recebido e um clone limpo, curto e separado, sem trocar branch ou limpar cópias existentes. Confira HEAD e a ausência de alterações antes de cada ensaio. Não use main, tags nem uma instalação anterior para substituir a candidata.
2. Registre Windows, PowerShell, CPU, Docker Desktop em modo Linux, memória, disco, Python, Node, CodeGraph e versões dos pacotes. Separe o diretório de instalação, KIT_HOME e ferramentas. Não mude o perfil global nem descarte caches ou dados. Prefira Python 3.12 e use UTF-8. Siga as verificações do instalador da raiz, com prefixo temporário, e teste a reversão somente em área descartável.
3. No ambiente virtual isolado com os dois pacotes desta revisão, confirme `kit-consultoria 0.1.0rc9` e `quality-gates 2.1.1rc2`. Execute `python workstation/tests/ci_compatibility.py PASTA_NOVA --index`. Para a rodada Docker use o pacote local gerado pela compatibilidade em `python workstation/homologate.py PASTA_NOVA/kit.zip OUTRA_PASTA --docker --index`. Caso o arquivo não esteja presente, gere-o nesta revisão com `python workstation/bundle.py PASTA_NOVA/kit.zip`. Verifique `test_daily_docker` e a preservação de dois clientes. Registre bloqueios e pulos. Não adapte o teste para passar.

## Prova pelos links

- Reserve um projeto inédito para a primeira prova independente. Antes da execução registre objetivo, leitura local permitida, perfil esperado, critérios, casos sem suporte e projetos elegíveis. Não use o projeto para ajustar o kit. Inspecione código, scripts, dados, imagens e permissões antes de autorizar sua execução. Não rode cargas, motores ou integrações externas sem escopo explícito. Não envie código de cliente para modelos.
- Com o interpretador do ambiente virtual e `KIT_CALLER=claude`, execute `python workstation/trial.py --case holdout --output PASTA_INEDITA --execute --repeat LINKS`. Os links são argumentos separados. Cada pasta deve ser nova. Se a prévia bloquear a integração e permitir suítes independentes, o próprio kit deve tentá-las. Confira no resumo o primeiro resultado, causas, índices, decisões, rascunhos e o inventário. Código 2 significa prova incompleta e exige diagnóstico. Falha na prévia, ausência de plano ou autorização não é sucesso.
- Para repetir também um ensaio bloqueado, só acrescente `--repeat-blocked` junto de `--repeat` se o cenário for isolado, reversível e a repetição estiver autorizada. O histórico deve preservar a primeira decisão. Registre cache real, sem limpar o Docker compartilhado. A prévia nos canais standalone, Claude e Codex mede consistência da CLI. Não contabilize isso como revisão real.
- Faça nova execução com outros links autorizados usando `--case alternative`. Para repetir o Portal use `--case portal`. Para um diagnóstico com motor sob demanda use `--case capex`. Essa classificação vale apenas para as métricas. Não execute o motor. Compare os SHAs de cada componente com os registros do Mac antes de interpretar divergências.
- Em uma segunda rodada, fora da pontuação de autonomia só com links, uma receita de projeto explicitamente autorizada pode incluir `--read-route ROTA --access-profile simulated --required-column tabela.coluna`. Use rotas, perfil e colunas derivados do projeto real, nunca valores inventados. Uma receita incompatível ou duvidosa fica bloqueada. Registre assistência com `--interventions N` mesmo que o ajuste tenha sido feito pelo próprio assistente.

## Uso diário e contribuição

Para um serviço compatível siga o fluxo `work start` e `work resume` da integração instalada. Confira os mesmos IDs e uma consulta real com dados de teste autorizados. Diferencie sessão útil de ensaio descartável. Uma recusa 403 impede a consulta. Simule o encaminhamento do pedido local, sem enviá-lo. Teste uma resposta e nova prova em uma cópia sintética, preservando a primeira decisão. Confira também uma falha 503, dependência ausente, saúde falsa, alteração do contrato e recusa de aprovação com testes pulados.

Teste a alternativa humana sem envio. Chamadas reais de revisão exigem autorização própria e casos sintéticos. Não reutilize uma autorização de cota do Mac. Para uma mudança de teste autorizada em cópia sintética, registre a base, teste de reprodução, alteração, atualização de índice, gates e revisão exigida. Não edite repositórios de cliente para acomodar o kit. Não abra PR, não faça push, merge, deploy ou publicação de tag.

## Entrega

Produza Markdown e JSON sanitizados com revisões, duração seriada, resultados por atividade e tecnologia, contagens e pulos, primeira tentativa, retomadas e intervenções, sem dados privados ou saídas brutas. Marque os dez critérios de publicação individualmente. Compare inventário inicial e final, inclusive arquivos não rastreados, serviços, volumes e redes. Limpe somente recursos temporários com propriedade comprovada. Não remova imagens ou caches compartilhados. Uma evidência ausente continua pendente.
