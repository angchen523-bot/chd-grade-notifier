# 长安大学成绩企业微信通知器

这是一个长安大学教务系统成绩通知程序：复用你在浏览器里完成的统一身份认证，每 4 小时读取一次成绩表，并通过企业微信群机器人发送成绩。

支持两种运行方式：

- Windows 计划任务：电脑开机时运行；
- Linux VPS + Docker：服务器常驻，个人电脑关机后仍可运行。
- GitHub Actions：无需 VPS，个人电脑关机后仍可运行，但定时和登录会话可靠性较低。

## 为什么在本机运行

教务系统会跳转到 `ids.chd.edu.cn` 统一身份认证。登录可能包含验证码或二次验证，会话也与登录环境相关，因此不适合把账号密码或 Cookie 放进 GitHub Actions。本项目将浏览器登录资料和企业微信 Webhook 保存在当前 Windows 用户的 `%LOCALAPPDATA%\CHDGradeNotifier`，仓库中不保存这些敏感数据。

## 准备企业微信机器人

1. 在企业微信群中打开“群机器人”。
2. 添加机器人并复制 Webhook 地址。
3. 不要把 Webhook 发到聊天、提交到 GitHub 或写入代码。

## 一键安装

打开 PowerShell 7，进入项目目录后运行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\install.ps1
```

脚本会：

1. 创建 `.venv` 虚拟环境；
2. 安装 Playwright 和 Chromium；
3. 提示你在独立浏览器窗口登录教务系统并进入显示成绩表格的页面；
4. 验证成绩表并可选发送测试消息；
5. 创建每 4 小时执行一次的 Windows 计划任务。

首次配置时，务必在浏览器中进入真正显示成绩表格的页面，再回到 PowerShell 按 Enter。

首次配置还会生成跨平台登录状态文件 `%LOCALAPPDATA%\CHDGradeNotifier\storage-state.json`，供 VPS 使用。它包含登录会话，必须妥善保管。

## Linux VPS 常驻运行

项目包含 `Dockerfile` 和 `docker-compose.yml`。VPS 容器启动后立即检查一次，之后每 4 小时检查；浏览器登录状态和运行记录保存在服务器的 `data` 目录，容器或服务器重启后仍会保留。

完整步骤见 [Linux VPS 部署说明](docs/VPS.md)。

## GitHub Actions 云端运行

仓库包含每 4 小时运行一次的 Actions 工作流，以及将本地登录状态和企业微信 Webhook 安全写入仓库 Secrets 的 PowerShell 脚本。

完整步骤见 [GitHub Actions 部署说明](docs/GITHUB_ACTIONS.md)。

## 常用命令

立即检查并发送一次：

```powershell
.\.venv\Scripts\python.exe -m chd_grade_notifier run
```

登录过期或成绩页地址发生变化时，重新配置：

```powershell
.\.venv\Scripts\python.exe -m chd_grade_notifier setup
```

删除计划任务（不会删除本地配置和登录资料）：

```powershell
.\scripts\uninstall-task.ps1
```

查看日志：

```powershell
Get-Content "$env:LOCALAPPDATA\CHDGradeNotifier\notifier.log" -Tail 100
```

## 发送策略

默认严格按需求，每次运行都发送当前完整成绩。若只希望在新增或成绩变化时发送，请把 `%LOCALAPPDATA%\CHDGradeNotifier\config.json` 中的：

```json
"send_mode": "always"
```

改为：

```json
"send_mode": "changes"
```

## 安全说明

- 不要提交 `%LOCALAPPDATA%\CHDGradeNotifier`。
- 不要提交 VPS 的 `data` 目录。
- 不要把教务系统账号密码写进代码或 GitHub Secrets。
- 企业微信 Webhook 等同于群消息发送权限，泄露后应立即在群机器人设置中重置。
- 登录失效时，程序最多每 24 小时提醒一次，避免刷屏。
- 程序只读取成绩页面，不进行选课、退课或其他写操作。

## 运行测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
