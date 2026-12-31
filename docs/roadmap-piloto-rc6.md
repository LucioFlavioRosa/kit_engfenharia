# Piloto • RC6 • autonomia e diagnóstico

A homologação complementar da RC4 no Windows mostrou uma falha de contagem com pnpm e uma divergência de coleta do pytest em paralelo. As duas foram reproduzidas com a RC5. O efeito da disputa de CPU continua como hipótese. Esta candidata mantém as proteções de cobertura e execução da RC5.

| Etapa | Entrega | Critério verificável |
| --- | --- | --- |
| 66.46 | Reconhecer Vitest via npm, pnpm, Yarn e Bun | Executar o script da pasta correta e obter JUnit, inclusive com cobertura. |
| 66.47 | Conferir o relatório antes da suíte | Bloquear configuração incompatível antes de rodar, validar o arquivo novo no fim. |
| 66.48 | Ajustar paralelismo à CPU e à memória | Reservar capacidade do contêiner para o processo principal e limitar os processos. |
| 66.49 | Medir recursos antes de suítes pesadas | Sinalizar pressão de memória ou disco e evitar início sem espaço seguro. |
| 66.50 | Explicar falhas de coleta, interrupções e pulos | Separar processos de testes, preservar motivos sem expor dados do projeto. |
| 66.51 | Recuperar incompatibilidade de coleta em série | Uma única tentativa em ambiente novo, registrar ambas e nunca recuperar erro funcional como sucesso. |
| 66.52 | Identificar requisitos do CI | Ler dados declarativos dos workflows sem executar scripts ou importar segredos. |
| 66.53 | Criar e lembrar o plano local | Prévia sem escrita, plano aprovado por cliente e projetos, detectar mudanças relevantes. |
| 66.54 | Construir e reutilizar imagens aprovadas | Contexto mínimo, versões e dependências verificadas, sem copiar o projeto para o build. |
| 66.55 | Unificar prepare e gates | Mesmos serviços, versões, imagem e exigências de evidência no uso cotidiano. |
| 66.56 | Adaptar o Playwright | Mapear variáveis para portas locais e exigir serviços secundários declarados. |
| 66.57 | Recuperar recursos abandonados | Remover só recursos comprovadamente próprios de validações interrompidas, preservar pilhas e dados de terceiros. |
| 66.58 | Detectar divergências de versão | Separar versão diferente, referência móvel e versão desconhecida, sem mudar o consumidor. |
| 66.59 | Consolidar resultados | Indicar causa, responsabilidade e ação, com contagem e tentativas separadas. |
| 66.60 | Ampliar a homologação | Repetir suítes com evidência, comparar estabilidade e incluir consumidor real sem versionar seus dados. |

## Liberação do piloto

A publicação da candidata não aprova o piloto. No Windows, validar instalação por link, cadastro pelos links, CodeGraph atualizado e recursos existentes preservados. Na revisão de referência do Portal exigir 4.582 testes do back em série e 1.253 do front em três rodadas consecutivas sem falhas, sem alterações no projeto e com uma preparação oficial completa. Uma divergência em relação aos números de referência exige investigação. Não aprovar pulos imprevistos, testes de navegador ausentes ou aprovação indevida. A correção dos identificadores não determinísticos e do isolamento entre testes é responsabilidade do projeto consumidor.
