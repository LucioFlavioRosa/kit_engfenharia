# Preparação por conversa • kit-consultoria 0.1.0rc4

A pessoa informa o link do kit e depois os repositórios. O assistente conduz instalação, clones, preparação e verificação com as autorizações do cliente. O critério de aceite é conseguir explicar tanto uma aprovação quanto o que ficou pendente, sem transferir operações de terminal ao analista.

Na RC3 no Windows, os 22 exemplos de credenciais e os quatro serviços foram reconhecidos. As 54 respostas HTTP atenderam ao plano. O CodeGraph só foi instalado depois de um pedido explícito. O backend recebeu aprovação no fluxo automático. Uma medição separada sem banco executou 1.573 testes, frente a 4.582 com as dependências. A diferença de 3.009 ilustra o efeito de pular módulos inteiros. A contagem varia por projeto e revisão. O front acusou 482 alterações indevidas em uma cópia limpa. A revisão no Mac confirmou os dois defeitos em cenários sintéticos.

| Etapa | Entrega | Evidência para aceitar |
| --- | --- | --- |
| 66.23 | Incorporar [a3ecce1](https://github.com/LucioFlavioRosa/kit_engfenharia/commit/a3ecce1de9d82f6d1ec37020abce3851f137d602) | Cópia Linux limpa no Windows. Preservar edições reais, binários, atributos e originais. |
| 66.24 | CodeGraph automático | Ao preparar pelos links, instalar a versão homologada na estação quando autorizada e criar ou sincronizar o índice de cada clone, inclusive com pilha existente. Reutilizar índices válidos. |
| 66.25 | Impedir aprovação parcial | Exigir evidência de execução, detectar módulo ignorado, zero testes e quantidade inferior ao mínimo do projeto. Só aceitar exceções explícitas. |
| 66.26 | Dependências de integração | Criar serviços descartáveis em rede interna, verificar saúde e limpar inclusive após falhas. Sem usar o banco do analista. |
| 66.27 | Diagnóstico | Mostrar contagens, nomes das falhas, motivos dos pulos e duração. Guardar relatório local sem saída bruta. |
| 66.28 | Runtime correto | Conferir ferramentas no ambiente de execução e continuar exigindo as dependências de tarefas locais. |
| 66.29 | Playwright | Detectar e executar na subpasta declarada, sem permitir escape do clone. |
| 66.30 | Controle de CPU | Respeitar limites de CPU e memória e restringir processos concorrentes do front. |
| 66.31 | Imagem por projeto | Resolver imagens locais versionadas por alias, com alternativa comum. |
| 66.32 | Paralelismo adaptativo | Distribuir a carga sem compartilhar bancos de teste nem relaxar cobertura. Comparar com a execução seriada. |
| 66.33 | Progresso | Indicar etapas durante a preparação, mantendo o JSON de saída legível por máquina. |
| 66.34 | Homologação conversacional | Repetir com perfil limpo, nova pilha e pilha existente, falha induzida, recuperação e nova preparação. Registrar Mac e Windows separadamente. |

O tempo observado no Windows foi de 28 min 08 s para os gates em série e 10 min 38 s para os testes em quatro grupos. Os escopos diferem. Comparações de desempenho exigem o mesmo commit, imagem, cobertura e conjunto de gates. A validação da candidata no Windows continua distinta da publicação da tag.
