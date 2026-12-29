# Kit de engenharia 2.1.0

Esta versão mantém o uso diário dos gates sem chamadas de IA. A revisão cruzada com Claude Code e Codex continua opcional e usa o protocolo 3 por padrão. Quem utiliza a 2.0.0 pode experimentar a atualização em um ambiente isolado e preservar o workflow do projeto.

## O que muda desde a 2.0.0

- **Diagnóstico.** O diagnóstico e a revisão localizam o mesmo executável, inclusive `codex.cmd` no Windows. O kit verifica a compatibilidade do Codex e procura o Claude Code instalado pelo aplicativo no Mac quando o CLI está fora do PATH. Use `quality-gates doctor --auth` para conferir as sessões quando a revisão estiver habilitada.
- **Validação rápida.** O plano informa a regra que determinou o escopo. Em TypeScript, um import de tipos inalterado de `@/api/schema` deixa de forçar sozinho a suíte completa. Mudanças sensíveis e impacto incerto preservam a execução completa.
- **Revisão.** O julgamento e a verificação independente associam resultados às entradas correspondentes. A avaliação identifica defeitos distintos no mesmo arquivo e registra incertezas. O protocolo 4, a seleção progressiva de especialistas e a deduplicação semântica permanecem opcionais. O benchmark fica fora do fluxo diário.
- **Ambientes de consultoria.** O pacote separado `kit-consultoria 0.1.0.dev7` requer `quality-gates 2.1.0` e continua em piloto. O instalador confere a versão do Python e a integridade do pacote offline. A CLI usa JSON em UTF-8 e distingue origens Git locais e remotas. Veja o [guia do piloto](ambientes.md) para Docker, PowerShell 7 e perfis com acentos.

## Atualização e reversão

Em um projeto configurado com a 2.0.0, ative o ambiente virtual, guarde o wheel anterior e preserve as configurações no Git. Confira a procedência e o SHA-256 do novo wheel. Substitua o caminho pelo local do arquivo.

```bash
quality-gates update --wheel /caminho/quality_gates-2.1.0-py3-none-any.whl --dry-run
quality-gates update --wheel /caminho/quality_gates-2.1.0-py3-none-any.whl
python -m pip check
quality-gates doctor
```

Em uma instalação nova, use `python -m pip install /caminho/quality_gates-2.1.0-py3-none-any.whl` e siga o [guia de primeiro uso](inicio-rapido.md). O wheel avulso requer as dependências do pacote. O ZIP offline do piloto atende somente à plataforma, à arquitetura e à versão do Python indicadas no nome do arquivo.

Para reverter a atualização dos gates, repita a prévia e a aplicação com o wheel da 2.0.0. Confira o diagnóstico e restaure eventuais alterações de configuração feitas pela equipe. A atualização preserva o TOML, o workflow e os arquivos personalizados. O [piloto de ambientes](ambientes.md) tem reversão própria.

Use referências Git a `v2.1.0` somente depois da publicação da tag exata. A referência móvel `v2` acompanha a linha 2 quando promovida. As linhas `v0` e `v1` continuam independentes.

## Evidências da preparação

| Escopo | Resultado |
|---|---|
| [Homologação da rc7](resultado-rc7.md) | 341 testes aprovados no Windows nativo e três testes opcionais de Docker pulados. Os [11 checks do PR #62](https://github.com/LucioFlavioRosa/kit_engfenharia/pull/62) passaram, inclusive Windows em Python 3.11 e 3.12. |
| Gates 2.1.0 no Mac | 1.220 testes aprovados e um teste exclusivo do Windows pulado. O wheel instalado em um consumidor sintético retornou 0 para sucesso, 1 para violação e 2 para configuração inválida. |
| Compatibilidade 2.1.0 no Mac | Python 3.11 teve 340 aprovações e quatro exclusões. Python 3.12 com Docker teve 343 aprovações e uma exclusão exclusiva de Windows. Os pacotes offline passaram nas duas versões. |
| Migração no Mac | 2.0.0 → 2.1.0 → 2.0.0 com prévia sem gravação, diagnóstico e dependências verificados. O instalador piloto também passou na atualização da rc7, reinstalação, reversão e remoção em caminho com acentos. |
| Equivalência dos pacotes | Comparados os arquivos dos wheels com os da rc7, somente a constante da versão dos gates mudou fora dos metadados de empacotamento. A Action do workflow reutilizável agora referencia `gates@v2.1.0`. |

As contagens têm sobreposição. O CI da rc7 cobre a revisão `b7fba54`. Os resultados da 2.1.0 acima foram obtidos localmente.

O ensaio reproduziu os 125 casos históricos e as duas rodadas dos 25 casos conhecidos nos dois sentidos sem novas chamadas aos modelos. No protocolo 4 experimental, o modo automático repetiu 114 confirmações em 116 oportunidades, incluindo 28 de 28 críticas. Permanecem duas omissões e seis falsos positivos segundo a pontuação oficial. As [medições originais](resultado-rc6.md) usam dados sintéticos e não estimam a precisão em clientes.

## Limites e publicação

A [avaliação em projetos autorizados](roadmap-ambientes.md), os casos inéditos e a janela de 30 dias continuam em aberto. A validação desta preparação não incluiu Docker no Windows nem um novo PR real no Azure DevOps.

O [processo de lançamento](contribuir.md#lançar-uma-versão-do-kit) exige verificar o CI da revisão final e da `main` antes da tag. Depois de publicar a tag exata, testar o workflow a partir de um consumidor e conferir os artefatos antes de promover `v2`.
