# Candidata para o piloto de 30 dias do Painel Reputacional

O pacote `kit-consultoria 0.1.0rc1` mantém `quality-gates 2.1.0`. A base é o [merge do PR 65](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/219179cb8e1133ef8836c7270c1049a7efc8893c). Esta promoção atualiza a versão, a referência usada pelo laboratório e a documentação. Preserva o código de execução, o instalador, os critérios de revisão e a coleta opcional.

O [ensaio nativo do Windows](resultado-dev11.md) corresponde ao ZIP da dev11. A candidata tem outro hash. Antes de abrir a janela, confira o ZIP da candidata na estação participante com a instalação, a repetição e a verificação das duas integrações. Registre o resultado, a versão ativa, eventuais solicitações de ajuda e o estado dos serviços locais.

## Preparar pelo assistente

A coordenação entrega o ZIP de apoio do Painel e o hash de verificação em mensagem separada. O ZIP contém o instalador universal, a ficha dos dois repositórios, os roteiros para Claude Code e Codex e os auxiliares de demonstração e acompanhamento. Os auxiliares do Painel ficam fora do instalador genérico. O analista pede a preparação pelo chat.

1. O assistente confere a origem e o manifesto. Faz a prévia, instala no perfil do usuário e confirma o diagnóstico. A preparação não inicia a contagem.
2. O assistente confere o acesso, reutiliza clones correspondentes ou prepara os dois repositórios lado a lado. Revisa as regras dos projetos e apresenta a prévia de eventuais ajustes de configuração. Preserva alterações locais e não publica arquivos.
3. A equipe usa apenas o ambiente de demonstração local. Confere as migrações e os quatro serviços da pilha, autoriza separadamente a carga inicial em banco novo e valida a interface, a API e os gates dos dois projetos.
4. O responsável define a data UTC comum, os PRs elegíveis, quem revisa amostras e os limites de acesso ao GitHub e aos modelos. As medições opcionais de experiência exigem consentimento.

## Medir e decidir

A janela começa na data aprovada e termina antes do dia 31 UTC. A cada semana, o assistente consulta os PRs autorizados e exporta os dados locais por repositório. Revisões precisam estar ligadas ao PR correto. A equipe deve conferir PRs sem alertas para avaliar omissões. Mantenha os totais de cada amostra e sinalize os casos sem evidência. Acompanhe as intervenções necessárias e o tempo de preparação em relação ao processo anterior.

Depois do dia 30, faça a sincronização final, elimine duplicidades entre estações e confronte a cobertura, as falhas, omissões e a experiência de uso. Em caso de exposição de dados, contato com produção ou perda de trabalho, interrompa o piloto e preserve as evidências. Para reverter, pare apenas os serviços do piloto, preserve os volumes e os clones e restaure a instalação anterior. Consulte o [guia de ambientes](ambientes.md).
