# Roadmap do piloto • etapas 66.35 a 66.45

A RC4 foi instalada em 39,2 s sem intervenção do analista no Windows. O ensaio sintético confirmou a instalação do CodeGraph com três repositórios. Na rodada original, 1.579 de 1.626 testes passaram, 31 falharam, sete tiveram erro e nove foram pulados. Dos 38 casos com falha ou erro, 22 passaram com Node 22 e um com LF. A homologação do Portal na RC4 ainda estava pendente no relatório de 30/12/2026.

No Mac, a mesma mudança com 15% de cobertura (mínimo de 70%) passou com um diretório inexistente no Python 3.11.6 e com um diretório vazio em 3.11.6 e 3.12.8. No Linux em Docker, a função que valida o escopo também aceitou o diretório vazio no Python 3.12.16. No Windows, duas verificações personalizadas aceitaram uma expressão que o Node recebeu como texto.

| Etapa | Entrega | Evidência de aceite |
| --- | --- | --- |
| 66.35 | Validar cada padrão de cobertura | Bloquear diretório vazio, inexistente, padrão inválido entre válidos ou fora do projeto. Aceitar mudança fora de escopo válido. |
| 66.36 | Execução portátil de verificações | Argumentos literais, sem interpretação pelo shell. Recusar aspas ambíguas no Windows. Exercitar erro, aviso e bloqueio. |
| 66.37 | Compartilhar a validação de suítes com o CI | Exigir relatório da própria execução, mínimo, suítes e exceções exatas quando configurados, incluindo chamadas diretas dos gates. |
| 66.38 | Preferir Python 3.12 | Procurar 3.12 antes de 3.11, respeitar pacote com versão específica e avisar sobre a alternativa. |
| 66.39 | Node local compatível | Reusar versão apta ou provisionar cópia verificada no espaço privado do kit sem substituir o Node da máquina. |
| 66.40 | Preparar Playwright | Quando solicitado pelo plano autorizado, usar executor local ou preparar dependências travadas em cópia temporária. Diferenciar instalação, indisponibilidade e execução. |
| 66.41 | UTF-8 e LF | Provar legibilidade com acentos e estabilidade dos arquivos verificados por hash. |
| 66.42 | Portabilidade dos ensaios | Tratar diretórios temporários longos, links sem permissão e nomes incompatíveis. Garantir execução em sistema compatível. |
| 66.43 | Instalação sem PowerShell 7 | Aceitar Windows PowerShell 5.1 e conservar limites de tempo, prévia e ação de retorno. |
| 66.44 | Concorrência controlada | Limitar trabalhadores, separar recursos e comparar resultados em série e paralelo com os mesmos casos. |
| 66.45 | Matriz de regressão | Cobrir versões de Python, três sistemas e fluxos da estação, CI, serviços e instalação por link. |

## Decisão de entrega

Publicar candidata independente. Preservar as tags estáveis e as anteriores. Manter a homologação nativa do Windows e a validação em projetos reais separadas dos ensaios sintéticos. O analista fornece o link do kit e depois os links dos repositórios juntos. A instalação inicial independe de um projeto.
