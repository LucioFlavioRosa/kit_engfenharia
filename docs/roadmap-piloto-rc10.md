# RC10 · Trabalhar com o projeto depois da preparação

A RC9 (8d75889) conseguiu executar testes e consultas temporárias. No Windows houve uma liberação indevida de atividade com saúde negativa, duas falhas de caminho e divergências entre a preparação e a sessão diária. O Mac reproduziu a liberação indevida. A equipe manteve a publicação suspensa. O relatório Windows registra um dos dez critérios atendido, seis não atendidos e três sem evidência.

## Objetivo

O consultor informa links e a atividade. O kit descobre o procedimento local do projeto, monta uma sessão isolada, comprova a operação solicitada e informa o endereço utilizável. Retomar exige conferir os mesmos recursos e uma nova prova. A sessão permanece disponível até o encerramento. A homologação descartável continua separada. Nem uma consulta bem-sucedida nem a inicialização de um serviço dispensam os controles para uma contribuição.

## Escopo e aceite

| Etapa | Entrega | Como verificar |
|---|---|---|
| 66.116 | Congelar os casos e reproduzir as divergências antes da alteração | Executar primeiro os controles negativos na base RC9 e conservar os resultados. |
| 66.117 | Saúde e leitura obrigatórias no início e na retomada | Saúde 200 com ready falso, 503 ou leitura 403 impedem autorização. Recuperação requer nova prova. |
| 66.118 | Resolver o ambiente pela receita do projeto | Quando o Compose padrão descreve só dependências, localizar outra receita completa. Empate real pede confirmação. |
| 66.119 | Montar uma pilha a partir de Compose parcial | No perfil compatível, criar serviços de API e front usando os manifestos, migrações e proxy do projeto. Bloquear dependências sem contrato. |
| 66.120 | Isolar nomes fixos e volumes | Nomes privados por sessão e publicações só em loopback. Não adotar volumes externos, dados, processos ou portas já ocupadas. |
| 66.121 | Sessão persistente por atividade | Comprovar tela, leitura permitida e perfil. Retomar com mesmos IDs, interromper com segurança, conservar recursos anteriores. |
| 66.122 | Decisão por atividade | Suíte aprovada não mascara pilha ou coluna reprovada. Separar contribuição, homologação e CI. |
| 66.123 | Pedidos úteis | Mostrar tabela e coluna, rota, arquivo e linha quando disponíveis, causa e aceite. Consolidar rascunhos, sem envio. |
| 66.124 | PostgreSQL por referência declarada | Exercitar tag e digest oficial, curto e qualificado. Verificar identidade e arquitetura. Recusar procedência divergente. |
| 66.125 | Caminhos privados curtos no Windows | Usar nome de cliente de 40 caracteres, diretório-base longo, preservar primeira tentativa e isolamento. |
| 66.126 | PowerShell no Windows | Aceitar o Windows PowerShell 5.1 quando pwsh estiver ausente no roteiro oficial. Diagnóstico antes da extração. |
| 66.127 | Retomada e pressão de memória | Diferenciar consulta de contexto e serviço ativo. Checar orçamento antes das fases pesadas, interromper de forma rastreável. |
| 66.128 | Homologação e entrega | Ensaios sintéticos e Painel Reputacional no Mac. Entregar branch sem tag. O usuário valida o Portal de TI exclusivamente com Claude Code no Windows. |

## Regras de decisão

- Sem nomes de cliente no código de descoberta. Usar exemplos sintéticos independentes, registrar intervenções e preservar o primeiro resultado. Uma ajuda técnica ou um perfil fornecido entram em coorte separada.
- O ambiente diário usa uma cópia privada da revisão declarada. Atividade autorizada é leitura no perfil observado. Mudanças de código exigem nova validação, gates determinísticos e revisão independente conforme a política. Não iniciar integrações de produção, tarefas de negócio ou cargas reais.
- A equipe pode informar uma rota autorizada, um perfil ou uma coluna necessária. Se faltar um contrato, indicar o responsável e propor a verificação mínima. Não transferir operação de terminal para o consultor.
- Manter os dez critérios de publicação do roteiro anterior. O Portal é reservado para validação externa desta rodada e já conhecido historicamente. Não contabilizá-lo como projeto inédito. Uma branch candidata e um CI verde não encerram a homologação.

## Escopo da candidata e repetição

A integração do assistente segue o [procedimento de sessão](../workstation/kit_local/SKILL.md). O [roteiro do Windows](homologar-piloto-rc10-windows.md) mantém a primeira prova pelos links separada de uma rodada com perfil fornecido. A instalação, a preparação descartável, o acesso à aplicação e a aprovação de uma mudança têm evidências independentes.

O modo automático cobre receitas completas do Compose reconhecidas pelo kit e a composição parcial com API ASGI, Vite e PostgreSQL com migrações, incluindo o perfil compatível de armazenamento local. O modo parcial usa o primeiro perfil simulado declarado na receita e o mostra na prévia. Autorização para um perfil não se estende a outros. A identificação de uma leitura segura e do contrato vem do projeto. Quando houver ambiguidade, é necessário confirmar a operação. Um HTTP 200 sem sinal reconhecido de saúde não basta. A entrega de HTML pelo kit e a renderização no navegador são provas distintas. A validação da consulta não garante que toda a interface funcione.

A suíte inclui os controles [da sessão e do histórico](../workstation/tests/test_rc10.py), [do Compose](../workstation/tests/test_own_stack.py) e [do serviço real](../workstation/tests/test_activity9.py). Em caso de mudança da revisão, encerre a sessão temporária autorizada e valide a nova cópia. A sessão não sincroniza edições em tempo real. Os gates permanecem em 2.1.1rc2.
