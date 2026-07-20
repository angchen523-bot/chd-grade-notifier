[CmdletBinding()]
param(
    [string]$Repository = 'angchen523-bot/chd-grade-notifier'
)

$ErrorActionPreference = 'Stop'
$dataRoot = Join-Path $env:LOCALAPPDATA 'CHDGradeNotifier'
$configPath = Join-Path $dataRoot 'config.json'
$storageStatePath = Join-Path $dataRoot 'storage-state.json'

$ghCommand = Get-Command gh -ErrorAction SilentlyContinue
if ($null -ne $ghCommand) {
    $ghPath = $ghCommand.Source
} elseif (Test-Path -LiteralPath 'C:\Program Files\GitHub CLI\gh.exe') {
    $ghPath = 'C:\Program Files\GitHub CLI\gh.exe'
} else {
    throw '未找到 GitHub CLI。请先安装 gh 并完成 gh auth login。'
}

if (-not (Test-Path -LiteralPath $configPath)) {
    throw "缺少 $configPath。请先运行 chd-grade-notifier setup。"
}
if (-not (Test-Path -LiteralPath $storageStatePath)) {
    throw "缺少 $storageStatePath。请用最新版程序重新运行 setup。"
}

$config = Get-Content -Raw -LiteralPath $configPath | ConvertFrom-Json
if ([string]::IsNullOrWhiteSpace($config.grade_url)) {
    throw 'config.json 中缺少 grade_url。'
}
if ([string]::IsNullOrWhiteSpace($config.wecom_webhook)) {
    throw 'config.json 中缺少 wecom_webhook。'
}

$storageBytes = [IO.File]::ReadAllBytes($storageStatePath)
$storageBase64 = [Convert]::ToBase64String($storageBytes)
if ([Text.Encoding]::UTF8.GetByteCount($storageBase64) -gt 48000) {
    throw '登录状态超过 GitHub Secret 的 48 KB 限制。'
}

function Set-RepositorySecret {
    param(
        [Parameter(Mandatory)] [string]$Name,
        [Parameter(Mandatory)] [string]$Value
    )

    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $ghPath
    $startInfo.UseShellExecute = $false
    $startInfo.RedirectStandardInput = $true
    $startInfo.ArgumentList.Add('secret')
    $startInfo.ArgumentList.Add('set')
    $startInfo.ArgumentList.Add($Name)
    $startInfo.ArgumentList.Add('--repo')
    $startInfo.ArgumentList.Add($Repository)

    $process = [Diagnostics.Process]::Start($startInfo)
    $process.StandardInput.Write($Value)
    $process.StandardInput.Close()
    $process.WaitForExit()
    if ($process.ExitCode -ne 0) {
        throw "设置 GitHub Secret $Name 失败。"
    }
}

Write-Host '正在设置 GitHub Actions Secrets（值不会显示）...'
Set-RepositorySecret -Name 'CHD_GRADE_URL' -Value ([string]$config.grade_url)
Set-RepositorySecret -Name 'WECOM_WEBHOOK' -Value ([string]$config.wecom_webhook)
Set-RepositorySecret -Name 'CHD_STORAGE_STATE_B64' -Value $storageBase64

Write-Host 'Secrets 已设置：'
& $ghPath secret list --repo $Repository
if ($LASTEXITCODE -ne 0) {
    throw '无法读取 Secret 名称列表。'
}

Write-Host '配置完成。工作流合并到 main 后，可在 GitHub Actions 页面手动运行一次。'

