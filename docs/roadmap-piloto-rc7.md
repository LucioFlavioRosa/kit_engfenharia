# Piloto RC7 • preparação independente do assistente

A [RC6](roadmap-piloto-rc6.md) aprovou o Portal no Windows com intervenção. O front exigiu outra imagem e o plano deixou de indicar a ausência do navegador. Os 4.582 testes do back e os 1.253 do front são evidências daquela revisão. A referência móvel v2 do consumidor apontava para 2.1.0 e a estação usava 2.1.1rc2.

O assistente recebe as origens, explica o plano e transmite a autorização. O kit decide o que executar e registra o que faltou. A política do repositório contém os requisitos de negócio. Nenhum modelo pode inventar o mínimo, autorizar um pulo ou declarar paridade com o CI.

| Etapa | Critério de aceitação |
| --- | --- |
| 66.61 | Regressões F1–F11 da RC6. Validar a origem do pnpm, descobrir o Chrome, preparar pnpm, acusar navegador ausente, antecipar erros, corrigir py no PowerShell 5.1, segunda URL, assinatura, títulos, diagnóstico e documentação. |
| 66.62 | Um planejador de validação compartilhado por CLI, Codex e Claude Code. |
| 66.63 | Descobrir receitas e dependências, provisionar ferramentas autorizadas e preservar instalações pessoais. |
| 66.64 | Política versionada e validada pelo kit por projeto, com mínimos e suítes obrigatórias. |
| 66.65 | Ler contratos OpenAPI locais de forma declarativa. Indicar rotas que exigem parâmetros, acesso ou decisão de negócio. |
| 66.66 | Conferir PostgreSQL em leitura sem gravar dados ou assumir que um banco vazio comprova dados reais. |
| 66.67 | Preparar Playwright com npm ou pnpm em cópia isolada. Separar a pilha descartável da pilha preservada. |
| 66.68 | Comparar versão, revisão, base e evidências do CI. Uma referência móvel sozinha não comprova equivalência. |
| 66.69 | Conferir todas as receitas antes das suítes. |
| 66.70 | Retomar apenas evidências válidas da execução interrompida, invalidando alterações relevantes. |
| 66.71 | Distinguir aprovado, incompleto e reprovado. Tornar cada pendência visível. |
| 66.72 | Manter nos dois assistentes um único roteiro de operação. |
| 66.73 | Testar o procedimento com o executável do kit sem usar IA. |
| 66.74 | Comparar a mesma entrada nos canais CLI, Codex e Claude Code. Distinguir teste do contrato de chamada real. |
| 66.75 | Homologar em projetos reais no macOS e repetir no Windows. Incluir back, front-final-capex e otimzador_capex antes de publicar a candidata. |

A publicação da candidata permite repetir a homologação. A liberação para analistas requer evidências nos dois sistemas, sem correções improvisadas ou omissões. Manter v0, v1 e v2 e os projetos consumidores inalterados.
