# Homologação do kit-consultoria 0.1.0rc2

O [roadmap 66.15 a 66.22](roadmap-rc2.md) trata da preparação por links. A candidata conserva os gates 2.1.0. Esta avaliação é local no macOS Apple Silicon. O uso do Claude Code com o projeto real no Windows continua pendente.

## Evidências do Mac

| Verificação | Resultado |
| --- | --- |
| [Testes de credenciais](../workstation/tests/test_rc2_credentials.py), [preparação](../workstation/tests/test_rc2_preparation.py) e [pilha existente](../workstation/tests/test_rc2_existing.py) | 60 casos passaram. Cobrem inclusive alertas mistos, índice e disco divergentes, ausência de autorização, origem ambígua, respostas incorretas e estado parcial. |
| Comparação com a RC1 | Sobre o mesmo índice Git do backend, a RC1 bloqueou por possível credencial e a RC2 classificou 14 ocorrências como exemplos. Nenhum código do projeto foi executado nessa comparação. Restam oito das 22 ocorrências relatadas para verificar no ambiente original. |
| Instaladores | PowerShell no Mac, instalação por pacote em Python 3.11.6 e 3.12.8, verificação de dependências, duas integrações, caminho com espaços e acentos, recuperação do interpretador, atualização da RC1, reinstalação e reversão aprovados. |
| Compatibilidade | 465 testes aprovados por versão do Python. Dos quatro adiados nessa fase, três usam Docker e um requer o lançador nativo do Windows. Índice CodeGraph e jornada de dois repositórios com cinco bloqueios esperados aprovados nas duas versões. |
| Docker gerenciado | 17 testes aprovados por versão, inclusive os três adiados. A jornada de quatro serviços preservou os dados e detectou uma regressão intencional. A jornada por três links sintéticos conferiu os três serviços e suas duas integrações. |
| Suíte dos gates | 1.220 testes aprovados com Python 3.12 e Docker. Ficou de fora somente o teste do lançador nativo do Windows. |
| [Compose já existente](../workstation/tests/ci_existing.py) | Aplicação sintética, PostgreSQL 17 e Playwright no Chrome. Um teste de navegador passou. Sete gates passaram e um opcional estava desligado. O identificador dos dois contêineres permaneceu o mesmo. A consulta de uma tabela vazia ofereceu carga sem gravar linhas. Após a inserção pelo próprio ensaio, a oferta desapareceu. |
| [Contrato HTTP](../workstation/tests/ci_contract.py) | Simulação local com 43 rotas. Com 42 respostas válidas e um 422 inesperado, a aplicação estava acessível e a validação pendente. O kit apontou o parâmetro ausente e aprovou 43 de 43 após sua inclusão. Um 422 negativo previsto foi validado separadamente. |
| Windows x64 | A resolução offline encontrou 26 pacotes para Python 3.11 e 26 para 3.12. A simulação no Mac não executa o Windows. |

As contagens têm sobreposição. O ensaio de compatibilidade conferiu o **plano** de 25 casos e duas rodadas, sem chamadas aos modelos. Os exemplos sintéticos medem o comportamento do kit. Não representam uma homologação integral de um projeto de cliente.

## Como repetir na equipe técnica

Use a [orientação de homologação](projetos-por-conversa.md) com a mesma revisão, habilitando Docker e índice. Os scripts opcionais desta candidata usam o Python do kit instalado. O ensaio de contrato cria seu próprio servidor de loopback. O ensaio de pilha exige Docker local, imagens Python 3.12 slim e PostgreSQL 17 Alpine, `KIT_DOCKER_TESTS=1` e `KIT_TEST_IMAGE` apontando para uma imagem local dos gates. Para incluir navegador, defina `KIT_PLAYWRIGHT_MODULES` como a pasta de módulos de uma instalação de teste aprovada de Playwright com Chrome e Node presentes. Use apenas recursos de teste. A limpeza do ensaio é restrita ao projeto temporário criado por ele.

## Aceite no Windows com Claude Code

1. Em uma conversa local, enviar “Instale o kit” e o [link fixo da candidata](https://github.com/LucioFlavioRosa/kit_engfenharia/tree/kit-consultoria-v0.1.0rc2). Conferir que o assistente identifica a RC2 e os gates 2.1.0.
2. Após a confirmação, enviar juntos apenas os links dos repositórios. O assistente segue o [guia integrado](../workstation/kit_local/SKILL.md). O analista não precisa abrir um terminal.
3. Conferir se o assistente preserva as cópias e os volumes, identifica o Compose compatível e distingue exemplos de bloqueios. Se um alerta persistir, guardar somente categoria, arquivo relativo, linha e origem do alerta. Nunca anexar valores, código ou logs brutos.
4. Comparar as verificações positivas e negativas da API, os testes de cada repositório, os gates do kit, o navegador, os dados e o tipo de autenticação. Uma tabela vazia não autoriza carga. Login simulado não confirma o provedor real. Registrar qualquer etapa pendente, inclusive execução externa ao kit.

Para retomar a RC1, o assistente deve conferir o histórico da instalação e a prévia da reversão, preservando personalizações e os projetos locais.
