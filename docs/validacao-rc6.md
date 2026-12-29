# Homologação da 2.1.0rc6 no Windows

Use o ZIP de fontes da candidata em pasta nova, com Git, Node 22 e Python 3.11 ou 3.12. O instalador compilado no macOS é específico daquela plataforma. Não abra código de clientes. Confira o SHA-256 do ZIP antes de extrair. Quando houver Git, registre também `git rev-parse HEAD`. O comentário do ZIP de fontes contém o commit de exportação.

## 1. Validar localmente

No PowerShell, a partir da raiz extraída, use uma pasta de laboratório nova. A instalação baixa as dependências declaradas em um ambiente virtual. Os testes usam exemplos sintéticos e dispensam chamadas de modelos.

```powershell
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$lab = Join-Path $env:TEMP ('kit-rc6-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $lab | Out-Null
py -3.12 -m venv "$lab\venv"
if ($LASTEXITCODE) { throw 'Confira a versão do Python. Use py -3.11 se for a versão disponível.' }
$py = "$lab\venv\Scripts\python.exe"
$env:PATH = "$lab\venv\Scripts;$env:PATH"
function Invoke-KitRc6Python {
    & $py @args
    if ($LASTEXITCODE -ne 0) { throw "Falha no processo Python, código $LASTEXITCODE" }
}
Invoke-KitRc6Python -m pip install ./gates ./workstation
Invoke-KitRc6Python -m pip check
Invoke-KitRc6Python -c "from quality_gates import VERSION; from quality_gates.cross_review import Policy; assert VERSION=='2.1.0rc6' and Policy().protocol==3 and not Policy().progressive and not Policy().retry_format"
Invoke-KitRc6Python -m pytest -q -rs gates/tests/test_windows28.py gates/tests/test_judge21.py gates/tests/test_progressive.py gates/tests/test_efficiency.py gates/tests/test_refinement.py gates/tests/test_defects.py gates/tests/test_rc5.py gates/tests/test_rc6.py workstation/tests
Invoke-KitRc6Python gates/tests/ci_adoption.py
Invoke-KitRc6Python evals/progressive/refinement.py --suite all --rounds 2 --save "$lab\plano.json"
Invoke-KitRc6Python workstation/bundle.py "$lab\kit-windows.zip"
Invoke-KitRc6Python workstation/tests/ci_bundle.py "$lab\kit-windows.zip"
Write-Output $lab
```

Exigir o teste nativo `test_real_windows_shim` aprovado. Registrar falhas e testes pulados com seus motivos. A suíte de ambientes pode pular a parte de containers se as imagens de prova não tiverem sido preparadas. A instalação de teste usa um prefixo temporário. Confirmar repetição, recusa da adulteração simulada e preservação de uma personalização. Não substituir uma instalação global.

O plano deve apresentar 25 mudanças, 29 defeitos, sete controles, protocolo 4, pontuação 2 e duas rodadas. O contrato mudou nesta candidata. Não reutilize capturas da rc5. Teste o reconhecimento de `codex.cmd` sem editar o pacote. Verifique também o par `quality-gates 2.1.0rc6` e `kit-consultoria 0.1.0.dev5` com `Invoke-KitRc6Python -m pip show quality-gates kit-consultoria`.

Confira as regressões em `test_rc6.py`. Elas cobrem a separação de funções com os mesmos argumentos, a associação de observações estáticas, a ordem de referências simbólicas e a comparação de achados que compartilham uma linha. Os testes devem recusar tanto a evidência contraditória quanto a atribuição de dois acertos ao mesmo relato.

**O roteiro inicial para Windows termina aqui.** Registre os resultados da seção 1 e pare. Os comandos da seção 2 são opcionais e exigem uma decisão separada sobre o consumo de cota.

## 2. Medir os modelos com autorização

As chamadas reais consomem cota. O comando sem `--live` produz somente o plano. Escolha um teto acordado para cada ensaio, com os dois CLIs autenticados. O teto cobre a soma de rodadas e direções daquele diretório, inclusive tentativas interrompidas. Para retomar use a mesma pasta, as mesmas opções e uma saída que ainda não existe. O diretório registra as tentativas anteriores. Não rode duas instâncias na mesma pasta.

```powershell
$limit = [int](Read-Host 'Teto total autorizado para o ensaio de preços')
Invoke-KitRc6Python evals/progressive/refinement.py --live --suite price --work "$lab\private-price" --max-calls $limit --save "$lab\price.json"
```

Primeiro, verificar `price_multi_value_observations` maior que zero nas duas direções, confirmar `price-1/d1` e manter `price-2` limpo. O indicador conta leituras que trouxeram **as duas** associações em uma só resposta. Resultado zero mantém a prova pendente. Se a etapa for satisfatória, repetir a medição dos 13 casos e decidir sobre o orçamento do conjunto ampliado.

```powershell
$limit = [int](Read-Host 'Teto total autorizado para os 13 casos')
Invoke-KitRc6Python evals/progressive/refinement.py --live --suite pilot --work "$lab\private-pilot" --max-calls $limit --save "$lab\pilot.json"
```

No piloto, examine `pilot-05` nas duas direções. O revisor deve identificar o defeito. O juiz e a leitura independente devem concordar com a chamada sem argumentos e com o retorno simulado de `get_label`. Confira se o identificador aparece em `confirmed.hits`. Uma resposta inconclusiva deve permanecer no relatório, mesmo se outra configuração recuperar o caso. Para os quatro controles, verifique os candidatos antes do julgamento e os alertas finais.

Antes da medição, congele a configuração. Os 25 casos já são conhecidos. `development` seleciona as oito mudanças de desenvolvimento, `reserve` quatro da antiga reserva, `multi` as doze do Teste 2. `all` reúne as doze com os treze casos da primeira rodada. O ensaio completo a seguir faz duas rodadas independentes, cada uma com duas direções e cinco modos. O teto é global para esta execução.

```powershell
$limit = [int](Read-Host 'Teto autorizado para duas rodadas do conjunto completo')
Invoke-KitRc6Python evals/progressive/refinement.py --live --suite all --rounds 2 --work "$lab\private-all" --max-calls $limit --save "$lab\all.json"
Invoke-KitRc6Python evals/progressive/refinement.py --replay --suite all --rounds 2 --work "$lab\private-all" --save "$lab\replay.json"
```

Em `multi-07`, verifique a permissão separadamente da formatação do título. Em `multi-09`, separe a ordem de gravação do cálculo. Anote os identificadores de defeito em `confirmed.hits` e as omissões críticas por direção e rodada. Compare também as ambiguidades e repetições em `multi-01`, `multi-03`, `multi-06` e `multi-08`.

O replay deve registrar `new_attempts = 0` e reproduzir as estatísticas de `runs`. Uma medição com `--retry-format` usa outra pasta, orçamento separado e o mesmo conjunto de comparação. Só iniciar esse experimento se for necessário medir recuperação.

## 3. Interpretar e compartilhar

- Examinar `total`, `groups` e `variation` por direção. Os grupos de risco e os de origem se sobrepõem. Contar cada caso uma vez no total. `new_candidates` mede detecção adicional e `recovered_confirmations` mede recuperação de achados já presentes no generalista.
- `attempts_total` contabiliza as reservas de chamada. `distinct_responses` considera respostas capturadas. Os modos compartilham respostas idênticas dentro de uma rodada. Seus totais de uso não são somáveis. `elapsed_this_invocation_ms` mede só a execução atual, sem tempos de retomadas anteriores.
- Verificar `inconclusive_by_case`, `lost_after_vote`, omissões críticas, ambiguidades, controles, supressões, tempos e duplicatas. Usar `token_breakdown` para entrada sem sobreposição de cache. Sem tarifas completas, o preço permanece desconhecido.
- Entregar somente versão, ambiente, estado das suítes e JSONs agregados sanitizados. Preservar os diretórios `private-*` no laboratório. Deixar fora do relatório credenciais, conteúdo das respostas e caminhos pessoais.
- A validação técnica não encerra a etapa 29. Acompanhar a janela de 30 dias e os testes de usabilidade conforme o [roadmap de refinamento](roadmap-rc6.md).
