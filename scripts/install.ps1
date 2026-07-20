[CmdletBinding()]
param(
    [string]$TaskName = 'CHD Grade Notifier'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
$pythonCommand = Get-Command python -ErrorAction Stop
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'

Write-Host '正在创建 Python 虚拟环境...'
& $pythonCommand.Source -m venv (Join-Path $projectRoot '.venv')
if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败。' }

Write-Host '正在安装依赖和 Chromium...'
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw '升级 pip 失败。' }
& $venvPython -m pip install -e $projectRoot
if ($LASTEXITCODE -ne 0) { throw '安装项目依赖失败。' }
& $venvPython -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw '安装 Chromium 失败。' }

Write-Host '开始首次配置。请按提示登录并进入成绩页。'
& $venvPython -m chd_grade_notifier setup
if ($LASTEXITCODE -ne 0) { throw '首次配置未完成。' }

$action = New-ScheduledTaskAction `
    -Execute $venvPython `
    -Argument '-m chd_grade_notifier run' `
    -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(2) `
    -RepetitionInterval (New-TimeSpan -Hours 4) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description '每四小时检查长安大学教务系统成绩并推送企业微信' `
    -Force | Out-Null

Write-Host "安装完成。计划任务：$TaskName"
Write-Host '可运行以下命令立即测试：'
Write-Host "& '$venvPython' -m chd_grade_notifier run"
