# GitHub Actions 部署

GitHub Actions 可以在个人电脑关机时每 4 小时检查成绩。它不需要 VPS，但可靠性低于常驻服务器：定时任务可能延迟，教务系统会话过期后需要重新上传登录状态。

## 1. 在 Windows 生成登录状态

使用最新版项目完成一次本地配置：

```powershell
.\.venv\Scripts\python.exe -m chd_grade_notifier setup
```

成功后会生成：

- `%LOCALAPPDATA%\CHDGradeNotifier\config.json`
- `%LOCALAPPDATA%\CHDGradeNotifier\storage-state.json`

这些文件包含企业微信 Webhook 和教务系统登录状态，不能提交到 GitHub。

## 2. 设置 GitHub Actions Secrets

确认 GitHub CLI 当前登录的是仓库所有者：

```powershell
gh auth status
```

在项目目录运行：

```powershell
.\scripts\configure-github-actions.ps1
```

脚本会通过标准输入安全设置三个仓库 Secret，值不会显示在命令行参数或终端输出中：

- `CHD_GRADE_URL`
- `WECOM_WEBHOOK`
- `CHD_STORAGE_STATE_B64`

## 3. 手动测试

工作流合并到 `main` 后：

1. 打开仓库的 **Actions** 页面；
2. 选择 **Check grades**；
3. 点击 **Run workflow**；
4. 等待运行成功，并确认企业微信收到成绩。

也可以在 PowerShell 中运行：

```powershell
gh workflow run 'Check grades' --repo 'angchen523-bot/chd-grade-notifier'
gh run watch --repo 'angchen523-bot/chd-grade-notifier'
```

## 4. 定时规则

工作流使用 `17 */4 * * *`，即 UTC 每 4 小时的第 17 分钟运行。选择第 17 分钟是为了避开整点高峰。GitHub Actions 定时任务不是精确定时器，繁忙时可能延迟或被丢弃。

## 登录过期

登录过期时，程序会尝试发送企业微信提醒。重新运行本地 `setup`，然后再次执行：

```powershell
.\scripts\configure-github-actions.ps1
```

## 公开仓库注意事项

GitHub 会在公开仓库连续 60 天没有仓库活动后自动禁用定时工作流。当前仓库是公开的；建议改为私有仓库，或定期确认 **Check grades** 工作流仍处于启用状态。

## 安全说明

- 不要把 `config.json` 或 `storage-state.json` 提交到仓库。
- 不要在 Issue、PR、聊天或日志中粘贴 Secret 内容。
- Actions 日志不得打印环境变量或 Base64 登录状态。
- 如果仓库成员发生变化，应重新检查 Secrets 访问权限。

