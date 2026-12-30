# Homologação no Windows · kit-consultoria 0.1.0rc4

Use o Claude Code ou o Codex local com acesso autorizado aos arquivos e ao Docker do projeto. O objetivo é observar o preparo normal por conversa. Mantenha a versão anterior e os contêineres que já estiverem em uso. Não é preciso desinstalar o kit.

## Primeira mensagem

> Instale o kit de engenharia desta versão e me avise quando eu puder enviar os repositórios.
>
> https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc4

A confirmação deve identificar `kit-consultoria 0.1.0rc4` e `quality-gates 2.1.0`. Se o assistente preservar uma integração personalizada, ele precisa avisar e seguir a orientação da revisão indicada.

## Segunda mensagem

Envie apenas os links reais dos repositórios, um por linha. Use uma conversa contínua. Responda às autorizações que o aplicativo ou o projeto exigirem. Não antecipe nomes de ferramentas ou soluções. Se o assistente transferir uma operação técnica para o analista, registre em qual ponto aconteceu.

## Depois que o assistente apresentar o resultado

> Registre a homologação da RC4 em um relatório local. Separe as ações automáticas das intervenções que precisei solicitar. Confirme as versões, a instalação ou reutilização do CodeGraph, a atualização de cada índice, o estado dos contêineres antes e depois e a versão do Node usada por cada tarefa. Mostre por repositório quais verificações rodaram, quanto demoraram, quantos testes passaram, falharam ou foram pulados e o motivo de qualquer pendência. Compare com a referência do CI para a mesma revisão, se estiver disponível. Diferencie aplicação acessível de validação concluída e resultados do kit de ensaios complementares. Informe se encontrou o Playwright e se ele realmente rodou. Não faça push, não publique comentários e não compartilhe segredos, dados, URLs privadas ou código do cliente. Gere um resumo em Markdown e o JSON de resultados sanitizado para eu trazer de volta.

## Critérios para quem acompanha a homologação

- **Primeiro uso.** Se o CodeGraph já estava instalado e foi reutilizado, registrar reutilização. A instalação a partir do zero requer uma estação ou perfil de teste separado. Não remover a ferramenta do analista para forçar o cenário.
- **Segundo uso.** Ao pedir para retomar o mesmo projeto, não devem aparecer novos clones, índices desnecessariamente reconstruídos nem uma segunda pilha. Serviços externos e seus volumes devem ficar preservados.
- **Windows e Docker.** Em clone limpo, só diferenças de final de linha devem produzir zero mudanças falsas. Em cópia temporária autorizada, uma edição verdadeira deve continuar visível. Para o front em subpasta, conferir a descoberta de configuração do navegador e a execução quando autorizada.
- **Integração.** Verificar se a preparação usa as dependências de teste previstas pelo projeto. Um módulo obrigatório que desistir por falta de serviço deve bloquear a prontidão. A equipe pode ensaiar a falha em ambiente sintético com os testes da RC4 sem interromper o banco em uso. A lista de exceções exige justificativa prévia.
- **Desempenho.** Comparar as mesmas suítes, no mesmo commit e com cobertura idêntica. Se o projeto aceitar paralelismo, conferir bancos e serviços separados por processo e a remoção dos recursos temporários ao terminar.
- **Limites.** Resultados sintéticos, login simulado, banco vazio e testes sem alteração de código não comprovam o comportamento com dados, login real ou cobertura de uma funcionalidade nova.

[Critérios das etapas 66.23 a 66.34](roadmap-piloto-rc4.md) · [Resultados no Mac](resultado-piloto-rc4.md)
