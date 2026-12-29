# Compatibilidade da v2.1.0rc7

## Origem e limites

A [rc6 no Mac](resultado-rc6.md) confirmou 114 de 116 oportunidades no modo automático, incluindo 28 de 28 críticas. A homologação da seção 1 no Windows em 28/12/2026 testou o ZIP do commit `7d06fd905bcc616c1533889a1f185e8c5ba3530c` com Python 3.11.4 e Node 22.24.0. Houve 296 aprovações, duas falhas e três testes de Docker pulados. O ensaio de distribuição falhou separadamente. O teste nativo de `codex.cmd`, as 14 regressões da rc5 e as 18 da rc6 passaram. O ensaio auxiliar que aceitou a codificação local ajudou no diagnóstico e não substitui o oficial.

O escopo da rc7 é a compatibilidade do instalador e do pacote de ambientes. O uso diário permanece no protocolo 3. Preservar prompts, modelos, política, avaliador e gabarito. Reproduzir as quatro execuções anteriores com zero chamadas novas. A [avaliação de casos inéditos e a análise do gabarito](roadmap-rc6.md) continuam separadas.

## Etapas e critérios de aceite

| Etapa | Entrega | Evidência exigida |
|---|---|---|
| 28.12 | Saída JSON da CLI e diagnóstico redirecionado (F3) | Consumir os bytes como UTF-8 mesmo com saída local CP1252, CP850 ou ASCII. Cobrir sucesso, bloqueio e caracteres fora da página local. Manter o leitor oficial estrito. |
| 28.13 | Comparação de origens Git (F1) | Distinguir caminhos locais com e sem sufixo `.git` em ambos os sistemas. Preservar equivalência de barras e caixa em Windows e do sufixo nas URLs permitidas. |
| 28.14 | Perfis com espaço e acentos (F2) | Instalar no perfil padrão e com prefixo explícito, atualizar, reverter e preservar personalizações. Testar à parte a recusa segura de um `KIT_HOME` personalizado que não pode ser escrito no lançador. |
| 28.15 | Orientação sobre PowerShell (B1) | Detectar a ausência de `pwsh` ou uma versão incompatível antes de instalar. Explicar como abrir a versão suportada. Não alterar a configuração global. |
| 28.16 | Regressões e matriz | Testar codificação, caminhos, instalação, Docker e os dois ambientes Python. Incluir a combinação Windows com Python 3.11 e diretório temporário acentuado no CI, preservando a execução com 3.12. |
| 28.17 | Distribuição local | Montar os pacotes. Testar prévia, instalação repetida, integridade, atualização rc6 → rc7, reversão para rc6 e desinstalação em prefixo temporário no Mac. |
| 28.18 | Homologação | Entregar fontes, hashes, roteiro e prompt para Windows. Exigir o ensaio oficial, o teste nativo do shim e a matriz hospedada antes de considerar esta etapa aprovada. |

## Achado adicional durante a etapa 28.17

No Mac com Python 3.11 e 3.12 no PATH, o instalador da primeira montagem escolheu 3.12 para um pacote de 3.11. O pip recusou o wheel de PyYAML. O ZIP agora registra a versão maior e menor do construtor em `python-version.txt`. Os lançadores verificam os candidatos e o instalador Python rejeita uma versão divergente antes de criar a instalação. A instalação direta dos fontes permanece compatível com Python 3.11 ou superior.

## Decisão de distribuição

Nenhuma captura de cliente entra nos artefatos. A aprovação é por plataforma. O ensaio do PowerShell no Mac verifica o script e não substitui a execução do `kit.cmd` no Windows. Testes pulados devem vir com motivo. Não publicar tags ou mudar a versão estável durante esta preparação.

## Estado após a homologação nativa

Etapas 28.12 a 28.17 implementadas e verificadas no Mac. A etapa 28.18 tem roteiro compartilhado com o CI, critérios de aprovação e pacote de transferência. O Windows passou com 341 aprovações, zero falhas e três testes opcionais de Docker pulados. A etapa 28.18 depende agora da confirmação da matriz hospedada no PR. As evidências locais estão no [relatório da rc7](resultado-rc7.md). O [roteiro de Windows](validacao-rc7.md) não consome cota de revisão.
