# Homologação da 2.1.0rc7 no Windows

## O que este ensaio verifica

A [rc7](roadmap-rc7.md) corrige a leitura do JSON, a conferência de origens Git e os testes em perfis acentuados. O ensaio usa o Python e o resolvedor de processos da máquina. Ele não abre sessões de revisão, não precisa de login nos modelos, não clona projetos de clientes e não publica nada. Use uma pasta de laboratório nova. A instalação das dependências e a construção do ZIP podem acessar o índice de pacotes Python.

O pacote de transferência contém o ZIP de fontes, o prompt para o Claude Code, este roteiro e os hashes. Use apenas a cópia extraída dos fontes. O instalador de macOS não serve no Windows. A pasta de saída, o ambiente Python e o ZIP offline criado no Windows pertencem ao laboratório.

## 1. Preparação

- Prefira Python 3.11 para repetir o ambiente da rc6. Python 3.12 também faz parte da matriz. Use Git, Node 22 e PowerShell 7 ou superior (`pwsh`). A versão portátil em uma pasta aprovada é suficiente. Não é necessário remover o Windows PowerShell 5.1.
- Abra o `pwsh` na pasta em que extraiu o pacote de transferência. Se o comando ainda não estiver no PATH, abra o executável portátil e inclua a pasta dele no PATH desta sessão. Use o mesmo procedimento para um Node 22 portátil se necessário. Não altere configurações permanentes.
- Confira a origem do pacote externo pelo canal de entrega. Verifique o ZIP interno antes de extraí-lo. O comentário do ZIP de fontes registra o commit de exportação. Guarde o ZIP original.

```powershell
$ErrorActionPreference = "Stop"
if ($PSVersionTable.PSVersion.Major -lt 7) { throw "Abra o PowerShell 7 (pwsh)." }
$env:PATH = "$PSHOME;$env:PATH"
$env:PYTHONUTF8 = "1"
$zip = "kit-2.1.0rc7-fontes.zip"
$entry = @(Get-Content -LiteralPath .\SHA256SUMS.txt | Where-Object { $_.EndsWith("  $zip") })
if ($entry.Count -ne 1 -or (Get-FileHash -Algorithm SHA256 $zip).Hash -ne ($entry[0] -split '  ')[0]) {
    throw "O hash do ZIP de fontes diverge ou não foi encontrado."
}
$lab = Join-Path $env:TEMP ("kit7-" + [guid]::NewGuid().ToString("N").Substring(0,8))
New-Item -ItemType Directory -Path $lab -ErrorAction Stop | Out-Null
Expand-Archive -LiteralPath $zip -DestinationPath "$lab\src"
Set-Location "$lab\src"
Write-Output $lab
git --version
node --version
if ($LASTEXITCODE -or (node -p "process.versions.node.split('.')[0]") -ne '22') {
    throw "Selecione o Node 22 para esta sessão."
}
py -3.11 -m venv "$lab\venv"
if ($LASTEXITCODE) { throw "Confira a versão do Python. Para 3.12 use py -3.12." }
$py = "$lab\venv\Scripts\python.exe"
$env:PATH = "$lab\venv\Scripts;$env:PATH"
& $py -m pip install ./gates ./workstation
if ($LASTEXITCODE) { throw "Falha na instalação local." }
```

## 2. Executar a homologação

Com o ambiente preparado, o comando a seguir executa a mesma sequência usada pelo CI. Mantenha as variáveis da seção anterior.

```powershell
& $py workstation/tests/ci_compatibility.py "$lab\resultado"
if ($LASTEXITCODE) { throw "Falha na homologação. Guarde a saída e os arquivos parciais." }
Get-Content -Raw "$lab\resultado\resumo.json"
```

O ZIP offline contém `python-version.txt`. A versão indicada deve coincidir com a do ambiente usado para montar o ZIP. O roteiro verifica dependências e política, executa o pytest em pasta acentuada, exige o teste nativo do Windows, confere adoção e plano sem chamadas e monta o instalador offline. O ensaio `ci_bundle.py` usa o `install.ps1` real, prefixo `Área de teste`, repetição, leitura estrita de JSON do `kit.cmd`, adulteração simulada e preservação da personalização. Não adaptar o leitor para ANSI nem executar uma cópia editada dos testes.

O diretório de resultado deve ser novo. Para repetir, troque apenas o último nome da pasta. O roteiro grava `pytest.xml`, `plano.json` e `kit.zip` à medida que avança. O `resumo.json` só é emitido ao completar todos os passos. Em caso de falha posterior ao pytest, preserve também a saída do terminal. A pasta temporária acentuada é deliberada.

## 3. Critérios de aceite

| Indicador | Critério |
|---|---|
| Pacotes | `quality-gates 2.1.0rc7` e `kit-consultoria 0.1.0.dev6` |
| Suíte | 344 testes coletados nesta revisão. Esperados 341 aprovados no Windows se os três testes opcionais de Docker forem pulados. Registrar nomes e motivos. Nenhuma falha. |
| Windows | `test_real_windows_shim` executado e aprovado, 43 testes de `test_rc7.py` aprovados, instalação e leitura dos bytes de JSON válidas. |
| Plano | 25 mudanças, 29 defeitos, sete controles, duas rodadas, protocolo experimental 4, pontuação 2 e zero chamadas. A seleção progressiva tem versão 3 e a seleção base tem versão 2. |
| Uso diário | Protocolo 3. Seleção progressiva e repetição de formato desativadas por padrão. |
| Docker | Os três testes opcionais dependem de imagens de prova. Só os habilite em ambiente autorizado e preparado. Os testes pulados não entram nas aprovações. |

Registre o resultado em `RESUMO-RC7-WINDOWS.md` com versões, contagens, testes pulados, etapa de eventual falha e mensagens sanitizadas. O XML e o log local podem conter caminhos pessoais. Não compartilhe credenciais, caminhos privados, arquivos de clientes ou saídas brutas. A medição com modelos e a publicação de uma versão continuam fora deste roteiro.
