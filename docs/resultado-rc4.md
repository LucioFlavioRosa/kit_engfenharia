# Registro de validação local · 2.1.0rc4

**28/12/2026** · macOS arm64 · branch `feat/refinamento-rc4`

A implementação e a Action usam `0518936b0058f409f8cf090484bf4efa7769d8ef`. A integração partiu de `574cf33`. A distribuição inclui `quality-gates 2.1.0rc4` e `kit-consultoria 0.1.0.dev3`. O instalador offline gerado no Mac é específico de macOS arm64 e Python 3.12. No Windows use o ZIP de fontes e o [roteiro de homologação](validacao-rc4.md).

## Evidências

Os recortes se sobrepõem. Os números de execução abaixo não devem ser somados para calcular cobertura.

| Exercício | Resultado observado |
|---|---|
| Suíte de gates com Docker e Python 3.12 | 1.188 aprovados. Apenas o teste do resolvedor nativo de Windows foi pulado. |
| Ambientes de consultoria com Docker | 124 aprovados. A imagem reconstruída com o wheel final passou também nos três testes de execução isolada. |
| Matriz em Python 3.11 | 265 aprovados. Três casos de containers cobertos na suíte Docker de Python 3.12 e um de Windows ficaram fora desta matriz. |
| Recorte final de revisão e plano rápido | 167 aprovados. O caso exclusivo de Windows ficou pendente. |
| Promptfoo local | Seis cenários do protocolo 4, cinco de referência e três de associação do protocolo 3 aprovados, sem chamadas reais aos modelos. |
| Reprodução dos 125 casos | 46 de regressão, 27 de desenvolvimento, 27 de reserva, 12 adicionais e 13 do piloto. A comparação por defeito reproduziu as métricas do piloto em todos os modos. |
| Comparação do Teste 2 | Validação estrutural de 12 novas mudanças, com 20 defeitos e três controles. O ensaio de preços usou respostas simuladas em duas direções e duas rodadas, com interrupção por orçamento, retomada e reprodução sem chamadas. |
| Frontend sintético | Node 22, pnpm, Vitest e CodeGraph 1.6.7. Sem índice ocorreu seleção completa. Com índice, o modo rápido rodou o teste relacionado e preservou o LCOV anterior. Os sete gates completos passaram com 100% de cobertura da linha alterada. |
| Distribuição | `pip check` e adoção fora do checkout em Python 3.11 e 3.12. Instalação repetida, recusa de adulteração, remoção preservando personalização e migração rc3 → rc4 → rc3 em pasta isolada. |
| Integridade | Os 61 arquivos Python do pacote de gates e os 13 do comando de ambientes coincidiram com as fontes. Ruff passou nos arquivos alterados. |

## Limites para liberação

O Claude Code local está sem sessão ativa. A medição autenticada da rc3 continua servindo apenas como referência. Faltam o Windows nativo da rc4, a prova dos dois resultados na mesma leitura real, a medição nas duas direções com os casos inéditos, o CI hospedado e o acompanhamento de 30 dias em projetos autorizados com participantes reais.

O protocolo 3 permanece ativo. Recuperação, seleção progressiva e deduplicação semântica seguem desligadas por padrão. Não há conclusão sobre economia real ou superioridade de um modelo na rc4. A [decisão de adoção](roadmap-refinamento.md) exige evidências separadas.
