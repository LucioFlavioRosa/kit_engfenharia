# RC6 • ensaios de integração no Mac

[Roadmap](roadmap-piloto-rc6.md) · [Homologação Windows](homologar-piloto-rc6-windows.md) · [Execuções da branch](https://github.com/LucioFlavioRosa/kit_engfenharia/actions?query=branch%3Arelease%2Fkit-consultoria-0.1.0rc6)

O piloto usa kit-consultoria 0.1.0rc6 com quality-gates 2.1.1rc2. A homologação da RC4 no Windows orientou estes cenários. O resultado de um projeto sintético não atesta o comportamento de uma aplicação de cliente.

| Ensaio | Evidência durante o desenvolvimento |
| --- | --- |
| Script de cobertura em subpasta | npm, pnpm, Yarn e Bun executaram Vitest real com JUnit e LCOV. O teste usou um caso com asserção. O Yarn JavaScript ficou limitado ao ensaio, sem substituir o binário de mesmo nome de outro produto no Mac. |
| Estabilidade em Docker | Uma fixture inicialmente sem política arquitetural foi recusada. Com regra de ciclos declarada, os sete gates passaram em três rodadas seguidas do projeto sintético com pnpm. A imagem já construída foi reutilizada. |
| Falha de coleta | O pytest-xdist recebeu identificadores aleatórios em dois processos. A tentativa registrou zero testes executados e um erro de processo. A rodada em série aprovou o caso válido e reprovou a variante com erro proposital. |
| Playwright | Um caso aprovado em Chrome com serviço HTTP local, E2E_URL e endereço auxiliar. Nenhum pulo ou repetição instável. |
| Descoberta do CI | Em cópia isolada de um backend real, a leitura local reconheceu PostgreSQL, Azurite, driver e referência móvel. Uma referência móvel exige conferir a versão efetiva do CI. |
| Regressões | A suíte inicial da estação expôs uma chamada sem cliente explícito. A correção usa o cliente verificado do ambiente. O caso passou na repetição focada. |

## Limites

A quantidade de processos do front deixa uma CPU disponível para coordenação quando o orçamento permite. Essa é uma mitigação. A causa das duas falhas intermitentes reportadas no front real permanece em investigação. A retomada em série não certifica o paralelo. A aprovação final do piloto depende da matriz de Windows, dos números da revisão do consumidor e de uma preparação oficial sem contorno.
