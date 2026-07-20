from __future__ import annotations

import argparse

from .core import run_once, setup_interactive


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="长安大学成绩企业微信通知器")
    subparsers = parser.add_subparsers(dest="command", required=True)
    setup_parser = subparsers.add_parser("setup", help="首次登录并记录成绩页")
    setup_parser.add_argument(
        "--webhook",
        help="企业微信机器人 Webhook；省略时安全提示输入",
    )
    subparsers.add_parser("run", help="立即检查并推送一次")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "setup":
        return setup_interactive(args.webhook)
    if args.command == "run":
        return run_once()
    return 2

