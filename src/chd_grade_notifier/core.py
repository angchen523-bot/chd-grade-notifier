from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page


HOME_URL = "http://bkjw.chd.edu.cn/eams/home.action"
AUTH_HOST = "ids.chd.edu.cn"
GRADE_KEYWORDS = ("成绩", "课程", "学分", "绩点", "学期")
COURSE_NAMES = ("课程名称", "课程名", "课程")
SCORE_NAMES = ("最终成绩", "总评成绩", "成绩", "分数")
TERM_NAMES = ("学年学期", "学期")
CREDIT_NAMES = ("学分",)


def data_dir() -> Path:
    override = os.environ.get("CHD_GRADE_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "CHDGradeNotifier"


def paths() -> dict[str, Path]:
    root = data_dir()
    return {
        "root": root,
        "config": root / "config.json",
        "state": root / "state.json",
        "profile": root / "browser-profile",
        "storage_state": root / "storage-state.json",
        "log": root / "notifier.log",
    }


def configure_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
        force=True,
    )


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(path)


def _clean(value: Any) -> str:
    return " ".join(str(value or "").replace("\xa0", " ").split())


def normalize_table(rows: Iterable[Iterable[Any]]) -> dict[str, Any] | None:
    cleaned = [[_clean(cell) for cell in row] for row in rows]
    cleaned = [row for row in cleaned if any(row)]
    if len(cleaned) < 2:
        return None

    width = max(len(row) for row in cleaned)
    cleaned = [row + [""] * (width - len(row)) for row in cleaned]
    first_text = " ".join(cleaned[0])
    first_is_header = sum(keyword in first_text for keyword in GRADE_KEYWORDS) >= 1
    if first_is_header:
        headers, body = cleaned[0], cleaned[1:]
    else:
        headers, body = [f"列{i + 1}" for i in range(width)], cleaned

    unique_headers: list[str] = []
    seen: dict[str, int] = {}
    for index, header in enumerate(headers):
        base = header or f"列{index + 1}"
        seen[base] = seen.get(base, 0) + 1
        unique_headers.append(base if seen[base] == 1 else f"{base}_{seen[base]}")

    records = [dict(zip(unique_headers, row)) for row in body if any(row)]
    if not records:
        return None
    score_text = " ".join(unique_headers + [v for row in body[:3] for v in row])
    score = sum(score_text.count(keyword) for keyword in GRADE_KEYWORDS)
    return {"headers": unique_headers, "rows": records, "score": score}


def _table_script() -> str:
    return """
() => Array.from(document.querySelectorAll('table')).slice(0, 30).map(table =>
  Array.from(table.querySelectorAll('tr')).slice(0, 500).map(row =>
    Array.from(row.querySelectorAll('th,td')).map(cell =>
      (cell.innerText || cell.textContent || '').replace(/\\s+/g, ' ').trim()
    )
  ).filter(row => row.length)
)
"""


def extract_grades(page: "Page") -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    for frame in page.frames:
        try:
            tables = frame.evaluate(_table_script())
        except Exception:
            continue
        for raw_rows in tables:
            normalized = normalize_table(raw_rows)
            if normalized:
                candidates.append(normalized)
    if not candidates:
        raise RuntimeError("成绩页面中没有找到可读取的表格")
    candidates.sort(key=lambda item: (item["score"], len(item["rows"])), reverse=True)
    best = candidates[0]
    if best["score"] < 1:
        raise RuntimeError("找到了表格，但无法确认它是成绩表")
    return {"headers": best["headers"], "rows": best["rows"]}


def find_grade_page(context: "BrowserContext") -> tuple["Page", dict[str, Any]] | None:
    """Return the newest open page containing a recognizable grade table."""
    for candidate in reversed(context.pages):
        if AUTH_HOST in candidate.url:
            continue
        try:
            return candidate, extract_grades(candidate)
        except RuntimeError:
            continue
    return None


def wait_for_grade_page(
    context: "BrowserContext", timeout_seconds: float = 600, poll_seconds: float = 1
) -> tuple["Page", dict[str, Any]] | None:
    """Wait until a recognizable grade table appears in any open page."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        result = find_grade_page(context)
        if result is not None:
            return result
        if time.monotonic() >= deadline:
            return None
        time.sleep(poll_seconds)


def launch_context(playwright: Any, profile: Path, headless: bool) -> "BrowserContext":
    profile.mkdir(parents=True, exist_ok=True)
    return playwright.chromium.launch_persistent_context(
        user_data_dir=str(profile),
        headless=headless,
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        viewport={"width": 1440, "height": 1000},
    )


def launch_run_context(
    playwright: Any, profile: Path
) -> tuple["BrowserContext", Path | None]:
    state_value = os.environ.get("CHD_GRADE_STATE_FILE")
    if not state_value:
        return launch_context(playwright, profile, headless=True), None

    state_path = Path(state_value).expanduser().resolve()
    if not state_path.is_file():
        raise RuntimeError(f"登录状态文件不存在：{state_path}")
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(
        storage_state=str(state_path),
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        viewport={"width": 1440, "height": 1000},
    )
    return context, state_path


def _index(headers: list[str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        for header in headers:
            if candidate == header or candidate in header:
                return header
    return None


def row_key(row: dict[str, str], headers: list[str]) -> str:
    course = _index(headers, COURSE_NAMES)
    term = _index(headers, TERM_NAMES)
    identity = [row.get(name, "") for name in (term, course) if name]
    if not any(identity):
        identity = [row.get(header, "") for header in headers[:3]]
    return "|".join(identity)


def grades_digest(rows: list[dict[str, str]]) -> str:
    canonical = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def changed_rows(
    old_rows: list[dict[str, str]], new_rows: list[dict[str, str]], headers: list[str]
) -> list[dict[str, str]]:
    old = {row_key(row, headers): row for row in old_rows}
    return [row for row in new_rows if old.get(row_key(row, headers)) != row]


def format_rows(headers: list[str], rows: list[dict[str, str]]) -> list[str]:
    course_header = _index(headers, COURSE_NAMES)
    score_header = _index(headers, SCORE_NAMES)
    term_header = _index(headers, TERM_NAMES)
    credit_header = _index(headers, CREDIT_NAMES)
    lines: list[str] = []
    for row in rows:
        course = row.get(course_header, "") if course_header else ""
        score = row.get(score_header, "") if score_header else ""
        if course:
            line = f"- **{course}**：{score or '—'}"
            extras = []
            if credit_header and row.get(credit_header):
                extras.append(f"{row[credit_header]} 学分")
            if term_header and row.get(term_header):
                extras.append(row[term_header])
            if extras:
                line += "（" + "，".join(extras) + "）"
        else:
            values = [row.get(header, "") for header in headers]
            line = "- " + " | ".join(value for value in values if value)
        lines.append(line)
    return lines


def _split_utf8(text: str, max_bytes: int) -> list[str]:
    parts: list[str] = []
    current = ""
    for character in text:
        if current and len((current + character).encode("utf-8")) > max_bytes:
            parts.append(current)
            current = character
        else:
            current += character
    if current:
        parts.append(current)
    return parts or [""]


def chunk_markdown(title: str, lines: list[str], limit: int = 3200) -> list[str]:
    chunks: list[str] = []
    current = title
    continuation = title + "（续）"
    content_limit = max(1, limit - len((continuation + "\n").encode("utf-8")))
    for line in lines:
        for part in _split_utf8(line, content_limit):
            addition = "\n" + part
            if len((current + addition).encode("utf-8")) > limit and current != title:
                chunks.append(current)
                current = continuation + addition
            else:
                current += addition
    chunks.append(current)
    return chunks


def send_wecom(webhook: str, markdown: str) -> None:
    payload = json.dumps(
        {"msgtype": "markdown", "markdown": {"content": markdown}},
        ensure_ascii=False,
    ).encode("utf-8")
    request = Request(
        webhook,
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"企业微信请求失败：{exc}") from exc
    if result.get("errcode") != 0:
        raise RuntimeError(f"企业微信返回错误：{result.get('errmsg', result)}")


def notify(webhook: str, title: str, lines: list[str]) -> None:
    for chunk in chunk_markdown(title, lines):
        send_wecom(webhook, chunk)


def setup_interactive(webhook: str | None = None) -> int:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    p = paths()
    configure_logging(p["log"])
    p["root"].mkdir(parents=True, exist_ok=True)
    current = read_json(p["config"], {})
    webhook = webhook or current.get("wecom_webhook")
    if not webhook:
        from getpass import getpass

        webhook = getpass("企业微信机器人 Webhook（输入不回显）: ").strip()
    if not webhook.startswith("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key="):
        print("Webhook 格式不正确，应以企业微信机器人地址开头。")
        return 2

    # Save the validated webhook before opening the browser so a failed or
    # incomplete login can be retried without asking for the secret again.
    current["wecom_webhook"] = webhook
    write_json(p["config"], current)

    with sync_playwright() as playwright:
        context = launch_context(playwright, p["profile"], headless=False)
        page = context.pages[0] if context.pages else context.new_page()
        print("浏览器已打开：请登录教务系统，并进入显示成绩表格的页面。")
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60_000)
        except PlaywrightTimeoutError:
            logging.warning("首页加载超时，保留浏览器供手动继续")
        page.bring_to_front()
        print(
            "请在专用 Chromium 中完成登录并进入成绩表；"
            "检测成功后程序会自动继续，无需在此窗口按 Enter。"
        )
        result = wait_for_grade_page(context)
        if result is None:
            has_auth_page = any(AUTH_HOST in candidate.url for candidate in context.pages)
            context.close()
            if has_auth_page:
                print(
                    "等待 10 分钟后仍没有找到成绩表页面，且至少一个标签页仍停留在"
                    "统一身份认证页面；请重新运行 setup。"
                )
            else:
                print(
                    "等待 10 分钟后，所有已打开标签页中仍无法识别成绩表；"
                    "请进入成绩查询页面后重试。"
                )
            return 2
        page, grades = result
        config = {
            "grade_url": page.url,
            "wecom_webhook": webhook,
            "send_mode": current.get("send_mode", "always"),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json(p["config"], config)
        context.storage_state(path=str(p["storage_state"]))
        context.close()

    print(f"已识别 {len(grades['rows'])} 条成绩，配置保存在：{p['config']}")
    answer = input("现在向企业微信群发送一条测试消息？[Y/n] ").strip().lower()
    if answer not in {"n", "no"}:
        notify(webhook, "# 长安大学成绩通知器\n配置成功", ["- 每 4 小时检查一次成绩"])
        print("测试消息已发送。")
    return 0


def _should_send_auth_alert(state: dict[str, Any]) -> bool:
    value = state.get("last_auth_alert")
    if not value:
        return True
    try:
        previous = datetime.fromisoformat(value)
    except ValueError:
        return True
    return datetime.now(timezone.utc) - previous > timedelta(hours=24)


def run_once() -> int:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    p = paths()
    configure_logging(p["log"])
    config = read_json(p["config"], {})
    config["grade_url"] = os.environ.get("CHD_GRADE_URL", config.get("grade_url"))
    config["wecom_webhook"] = os.environ.get(
        "WECOM_WEBHOOK", config.get("wecom_webhook")
    )
    config["send_mode"] = os.environ.get(
        "CHD_GRADE_SEND_MODE", config.get("send_mode", "always")
    )
    if not config.get("grade_url") or not config.get("wecom_webhook"):
        logging.error("尚未完成配置，请先运行：chd-grade-notifier setup")
        return 2
    state = read_json(p["state"], {})
    webhook = config["wecom_webhook"]

    try:
        with sync_playwright() as playwright:
            context, storage_state_path = launch_run_context(playwright, p["profile"])
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto(config["grade_url"], wait_until="domcontentloaded", timeout=60_000)
            except PlaywrightTimeoutError as exc:
                raise RuntimeError("教务系统页面加载超时") from exc
            if AUTH_HOST in page.url:
                context.close()
                if _should_send_auth_alert(state):
                    recovery = (
                        "请在本地重新运行 `chd-grade-notifier setup`，"
                        "再上传新的 `storage-state.json`。"
                        if storage_state_path
                        else "请在电脑上重新运行 `chd-grade-notifier setup`。"
                    )
                    notify(
                        webhook,
                        "# 成绩检查失败",
                        [f"- 教务系统登录已过期，{recovery}"],
                    )
                    state["last_auth_alert"] = datetime.now(timezone.utc).isoformat()
                    write_json(p["state"], state)
                logging.error("登录会话已过期")
                return 3
            grades = extract_grades(page)
            if storage_state_path:
                context.storage_state(path=str(storage_state_path))
            context.close()

        headers = grades["headers"]
        rows = grades["rows"]
        digest = grades_digest(rows)
        old_rows = state.get("rows", [])
        mode = config.get("send_mode", "always")
        selected = rows if mode == "always" else changed_rows(old_rows, rows, headers)
        if selected:
            now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
            title = f"# 长安大学成绩\n> {now}，共 {len(rows)} 条"
            if mode != "always":
                title += f"，本次变化 {len(selected)} 条"
            notify(webhook, title, format_rows(headers, selected))
        elif mode != "always":
            logging.info("成绩无变化，不发送消息")

        state.update(
            {
                "digest": digest,
                "headers": headers,
                "rows": rows,
                "last_success": datetime.now(timezone.utc).isoformat(),
            }
        )
        write_json(p["state"], state)
        logging.info("检查成功，共 %s 条成绩", len(rows))
        return 0
    except Exception as exc:
        logging.exception("成绩检查失败")
        try:
            notify(webhook, "# 成绩检查失败", [f"- {type(exc).__name__}：{exc}"])
        except Exception:
            logging.exception("发送错误通知也失败了")
        return 1


def run_forever(interval_hours: float = 4) -> int:
    if interval_hours <= 0:
        raise ValueError("检查间隔必须大于 0 小时")
    interval_seconds = interval_hours * 60 * 60
    while True:
        result = run_once()
        logging.info(
            "本轮检查退出码 %s；%.2f 小时后再次检查", result, interval_hours
        )
        try:
            time.sleep(interval_seconds)
        except KeyboardInterrupt:
            logging.info("收到停止信号，服务退出")
            return 0
