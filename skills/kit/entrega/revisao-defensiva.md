# Revisão defensiva de mudanças sensíveis

Quando o diff tocar autorização, isolamento de dados, segredos, dependências sensíveis ou
execução de comandos, confira o comportamento esperado na interface usada pelo consumidor.
Use testes com dados fictícios para verificar operações permitidas, recusas e efeitos
observáveis, conforme o contrato do projeto. Registre regra, evidência do check ou teste e
SHA verificado. Trate resultados inconclusivos como pendências. Mantenha os responsáveis pela
política no fluxo quando a mudança exigir aprovação de uma exceção.

Roda no nível crítico ([nivel-de-risco.md](nivel-de-risco.md)), uma vez por entrega, junto com a revisão cruzada; não se repete depois de uma correção.
