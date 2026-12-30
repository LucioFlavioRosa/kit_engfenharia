# Refinamento da preparação por links · kit-consultoria 0.1.0rc2

A experiência começa com “Instale o kit” e o link da versão. Após a confirmação, a pessoa envia os links dos repositórios na mesma mensagem. O agente faz a identificação, a preparação e a validação. Só deve pedir acesso, autorização ou esclarecimentos indispensáveis.

## Origem e critérios de aceite

No primeiro ensaio da RC1 no Windows, a pessoa relatou 5.835 testes da aplicação aprovados e 42 de 43 consultas respondidas. O agente iniciou uma pilha própria. O kit bloqueou a preparação antes das verificações. O relato apontou 22 URLs de exemplo. Foi possível reproduzir 14 no backend público. As demais precisam ser conferidas no ambiente original.

| Etapa | Entrega | Como conferir |
| --- | --- | --- |
| 66.15 | Separar exemplos de URLs de possíveis segredos | Exigir contexto e marcadores sintéticos conhecidos juntos. Bloquear os demais valores no índice e em disco, inclusive em testes e documentação. |
| 66.16 | Explicar cada bloqueio | Informar categoria, arquivo relativo, linha e origem sem reproduzir valores, trechos ou URLs. |
| 66.17 | Reconhecer ambientes Docker existentes | Inventariar os arquivos de Compose e identificar pilhas locais pela relação com os clones. Recusar ambiguidades, recursos alheios e portas abertas fora do loopback. |
| 66.18 | Integrar a pilha alternativa ao kit | Inspecionar e verificar serviços já iniciados pelo procedimento aprovado do projeto, sem assumir a propriedade, reiniciar serviços ou alterar volumes. Manter a verificação de credenciais e de política. |
| 66.19 | Validar rotas conforme contrato | Usar parâmetros sintéticos e o status esperado. Separar parâmetro ausente, resposta negativa prevista, falha de contrato e indisponibilidade. Não tratar 422 como aprovação automática. |
| 66.20 | Identificar e executar testes de navegador | Identificar Playwright, executar a suíte local autorizada contra a porta conferida e distinguir ausência, falta de instalação, zero testes e falha. |
| 66.21 | Oferecer uma carga sintética | Consultar presença de registros em tabela de referência do PostgreSQL local. Oferecer carga apenas com evidência de vazio e sem executá-la durante a preparação. |
| 66.22 | Consolidar prontidão | Separar serviços, aplicação, testes, gates, integrações, navegador e dados. Nenhuma aprovação por ausência de evidência. |

## Publicação e retorno

A candidata usa a tag fixa `kit-consultoria-v0.1.0rc2`. Preservar a RC1, os gates 2.1.0 e as tags estáveis. No Mac, comparar com a RC1, instalar a partir do código e testar projetos sintéticos isolados. No Windows, repetir o fluxo por links, preservar a pilha anterior, levantar evidências de testes e verificar alertas reais sem compartilhar dados sensíveis.

Uma falha de segurança ou de isolamento interrompe o fluxo. Para reverter, restaurar o instalador anterior ou a revisão da RC1 e manter intactos o cadastro, os clones e os volumes. A avaliação do piloto e a autorização para enviar código a outro provedor são decisões separadas.
