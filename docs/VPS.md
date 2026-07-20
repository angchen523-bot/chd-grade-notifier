# Linux VPS 部署

该方式适用于装有 Docker Engine 和 Docker Compose 插件的 Linux VPS。容器启动后立即检查一次，之后每 4 小时检查一次；电脑关机不影响运行。

## 1. 在 Windows 生成登录状态

先使用本地版本完成一次配置：

```powershell
.\.venv\Scripts\python.exe -m chd_grade_notifier setup
```

成功后会在以下目录生成两个敏感文件：

- `%LOCALAPPDATA%\CHDGradeNotifier\config.json`
- `%LOCALAPPDATA%\CHDGradeNotifier\storage-state.json`

`config.json` 包含企业微信 Webhook，`storage-state.json` 包含教务系统登录会话。不要把它们提交到 GitHub 或发送给他人。

## 2. 在 VPS 准备项目

以下命令仅在目标 Linux VPS 上运行：

```bash
sudo mkdir -p /opt/chd-grade-notifier
sudo chown "$USER":"$USER" /opt/chd-grade-notifier
git clone https://github.com/angchen523-bot/chd-grade-notifier.git /opt/chd-grade-notifier
cd /opt/chd-grade-notifier
mkdir -p data
```

## 3. 从 Windows 安全上传配置

把 `<VPS用户>` 和 `<VPS地址>` 换成实际值，在 Windows PowerShell 中运行：

```powershell
scp "$env:LOCALAPPDATA\CHDGradeNotifier\config.json" '<VPS用户>@<VPS地址>:/opt/chd-grade-notifier/data/config.json'
scp "$env:LOCALAPPDATA\CHDGradeNotifier\storage-state.json" '<VPS用户>@<VPS地址>:/opt/chd-grade-notifier/data/storage-state.json'
```

## 4. 启动常驻服务

以下命令仅在目标 Linux VPS 上运行：

```bash
cd /opt/chd-grade-notifier
chmod 600 data/config.json data/storage-state.json
docker compose up -d --build
docker compose logs --tail=100 notifier
```

查看状态：

```bash
docker compose ps
```

持续查看日志：

```bash
docker compose logs -f --tail=100 notifier
```

停止服务：

```bash
docker compose down
```

## 登录过期

登录过期时，企业微信最多每 24 小时提醒一次。在 Windows 上重新运行 `setup`，再重复上传两个 JSON 文件，然后在 VPS 上执行：

```bash
cd /opt/chd-grade-notifier
docker compose restart notifier
```

## 安全建议

- VPS 防火墙只开放 SSH 所需端口。
- 使用 SSH 密钥登录，关闭密码登录。
- `data` 目录只允许部署用户读取。
- 不要把 `/opt/chd-grade-notifier/data` 纳入 Git。
- 如果服务器不再使用，删除 `data` 目录并重置企业微信机器人 Webhook。

