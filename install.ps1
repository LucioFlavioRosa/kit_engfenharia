[CmdletBinding()]
param(
    [switch] $Dependencies,
    [switch] $DryRun,
    [ValidateSet("install","rollback","uninstall")][string] $Action = "install",
    [string] $Prefix,
    [string] $Wheelhouse
)
$ErrorActionPreference = "Stop"
# Windows PowerShell 5.1 e PowerShell Core. Nao alterar o perfil do usuario.
$Legacy = $PSVersionTable.PSVersion.Major -lt 7
$Marker = Join-Path $PSScriptRoot 'python-version.txt'
$Required = "any"
$Preferred = "3.12"
if (Test-Path -LiteralPath $Marker -PathType Leaf) {
    $Required = (Get-Content -LiteralPath $Marker -Raw -Encoding ascii).Trim()
    if ($Required -notmatch '^3\.(1[1-9]|[2-9][0-9])$') {
        throw "Versao de Python do pacote invalida."
    }
    $Preferred = $Required
}
$Bootstrap = Join-Path $PSScriptRoot 'workstation/bootstrap.py'
$Options = @("-I", "-X", "utf8", $Bootstrap, "--action", $Action)
if ($DryRun) { $Options += "--dry-run" }
if ($Prefix) { $Options += @("--prefix", $Prefix) }
if ($Wheelhouse) { $Options += @("--wheelhouse", $Wheelhouse) }

$Multi = Test-Path -LiteralPath (Join-Path $PSScriptRoot 'plataformas.json') -PathType Leaf

# Uma sondagem nao pode aguardar o teclado, abrir uma janela ou expor a saida
# de um executavel de terceiros. Cada argumento e passado separadamente.
function Test-KitInterpreter {
    param([string]$File, [string[]]$Selector, [string]$Version)
    $Start = [System.Diagnostics.ProcessStartInfo]::new()
    $Start.FileName = $File
    $Start.UseShellExecute = $false
    $Start.CreateNoWindow = $true
    [void]$Start.EnvironmentVariables.Remove("PYLAUNCHER_ALLOW_INSTALL")
    [void]$Start.EnvironmentVariables.Remove("PYLAUNCHER_ALWAYS_INSTALL")
    $Start.EnvironmentVariables["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "false"
    $Start.RedirectStandardInput = $true
    $Start.RedirectStandardOutput = $true
    $Start.RedirectStandardError = $true
    $ProbeArgs = @($Selector) + @("-I","-X","utf8",$Bootstrap,"--check-runtime",$Version)
    if ($Legacy) {
        # Argumentos fixos e arquivo .py local. Caminhos Win32 nao incluem aspas.
        $Start.Arguments = (($ProbeArgs | ForEach-Object {
            if ($_ -match '^-3(\.\d+)?$') { $_ } else { '"' + $_ + '"' }
        }) -join ' ')
    } else {
        foreach ($Item in $ProbeArgs) { $Start.ArgumentList.Add($Item) }
    }
    $Process = [System.Diagnostics.Process]::new()
    $Process.StartInfo = $Start
    try {
        if (!$Process.Start()) { return "skip" }
        $Process.StandardInput.Close()
        $OutputTask = $Process.StandardOutput.ReadToEndAsync()
        $ErrorsTask = $Process.StandardError.BaseStream.CopyToAsync([System.IO.Stream]::Null)
        if (!$Process.WaitForExit(5000)) {
            try { if ($Legacy) { $Process.Kill() } else { $Process.Kill($true) } } catch [System.InvalidOperationException] {}
            [void]$Process.WaitForExit(1000)
            return "timeout"
        }
        if ($Process.ExitCode -eq 11) { return "corrupt" }
        if ($Process.ExitCode -eq 0 -and $OutputTask.Wait(1000) -and
            $OutputTask.Result.Trim() -eq "kit-runtime-ok") { return "ok" }
        return "skip"
    } catch {
        return "skip"
    } finally {
        $Process.Dispose()
    }
}

function Find-KitPython {
    $Versions = if ($Multi) { @("3.12","3.11") } elseif ($Required -eq "any") { @("3.12","3.11","any") } else { @($Required) }
    $TimedOut = @{}
    foreach ($Wanted in $Versions) {
        $Candidates = @("python","py","python3")
        if ($Wanted -ne "any") { $Candidates = @("python$Wanted") + $Candidates }
        foreach ($Candidate in $Candidates) {
            $Exe = Get-Command $Candidate -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if (-not $Exe) { continue }
            if ($Candidate -ne "py" -and $Exe.Source -like "*\Microsoft\WindowsApps\python*.exe") { continue }
            [string[]]$PythonOptions = @()
            if ($Candidate -eq "py") {
                if ($Wanted -eq "any") { $PythonOptions = @("-3") }
                else { $PythonOptions = @("-$Wanted") }
            }
            $Key = "$($Exe.Source)|$PythonOptions"
            if ($TimedOut.ContainsKey($Key)) { continue }
            $Probe = Test-KitInterpreter -File $Exe.Source -Selector $PythonOptions -Version $Wanted
            if ($Probe -eq "corrupt") {
                [Console]::Error.WriteLine("KIT_PACKAGE_INVALID Pacote incompleto ou alterado. Confira o hash e obtenha a versao aprovada.")
                exit 2
            }
            if ($Probe -eq "timeout") {
                $TimedOut[$Key] = $true
                [Console]::Error.WriteLine("KIT_RUNTIME_TIMEOUT O candidato $Candidate para Python $Wanted nao respondeu em 5 s. Verificando alternativas locais.")
            }
            if ($Probe -ne "ok") { continue }
            & $Exe.Source @PythonOptions @Options
            exit $LASTEXITCODE
        }
    }
    if ($TimedOut.Count) {
        [Console]::Error.WriteLine("KIT_RUNTIME_TIMEOUT Nao foi possivel confirmar o Python. Verifique a execucao local antes de instalar dependencias.")
        exit 2
    }
}

Find-KitPython
if ($Dependencies -and -not $DryRun -and $Action -eq "install") {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id "Python.Python.$Preferred" --exact --scope user
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $env:Path = [Environment]::GetEnvironmentVariable("Path","User") + ";" + $env:Path
        Find-KitPython
    }
}
$Needed = if ($Multi) { "3.12 ou 3.11 x64" } elseif ($Required -eq "any") { "3.11+" } else { $Required }
[Console]::Error.WriteLine("KIT_RUNTIME_MISSING Nenhum Python $Needed com venv foi confirmado. Procure uma instalacao aprovada ou peca autorizacao para instalar a dependencia.")
exit 2
