param(
    [string]$Part = "xc7a100tcsg324-1",
    [double]$PeriodNs = 10.0,
    [string]$Vivado = "C:\Xilinx\2025.1\Vivado\bin\vivado.bat"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Output = Join-Path $Root "build\vivado_$($PeriodNs)ns"
$Tcl = Join-Path $PSScriptRoot "vivado_impl.tcl"

if (-not (Test-Path -LiteralPath $Vivado)) {
    throw "Vivado was not found at $Vivado"
}

& $Vivado -mode batch -nolog -nojournal -source $Tcl -tclargs `
    $Part $PeriodNs $Output
if ($LASTEXITCODE -ne 0) {
    throw "Vivado implementation failed with exit code $LASTEXITCODE"
}
