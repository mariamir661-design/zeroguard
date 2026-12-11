param(
    [string]$KaggleDataset = "hasaber8/cve-fix-pairs",
    [string]$OutputDir = "data/downloads"
)

New-Item -ItemType Directory -Force $OutputDir | Out-Null

Write-Host "Dataset download helper"
Write-Host "1. SARD: download manually from https://samate.nist.gov/SARD/"
Write-Host "2. Kaggle: requires %USERPROFILE%\.kaggle\kaggle.json"
Write-Host "3. Devign/PrimeVul/Big-Vul: download from their official repositories and normalize to JSONL."

$python = "C:\Users\AK\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (Test-Path "$env:USERPROFILE\.kaggle\kaggle.json") {
    & $python -m kaggle datasets download -d $KaggleDataset -p $OutputDir --unzip
} else {
    Write-Host "Kaggle token not found. Add kaggle.json to %USERPROFILE%\.kaggle\ to enable Kaggle downloads."
}
