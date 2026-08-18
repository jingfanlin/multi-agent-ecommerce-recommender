"""多 Agent 电商推荐系统 CLI 入口。

用法:
    python main.py --mode consumer --user-id U001
    python main.py --mode operator --date 2026-08-19
    python main.py --mode auto --query "帮我看看今天店铺哪里有问题"
    python main.py --export-graph
"""

import argparse
import json
import sys
from datetime import datetime

from config import OUTPUT_DIR
from src.graph import build_graph, export_mermaid
from src.llm import is_mock_mode
from src.render import print_terminal, render_markdown


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="多 Agent 电商推荐系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mode",
        default="auto",
        choices=["consumer", "operator", "both", "auto"],
        help="运行模式;auto 时由 Router Agent 判断意图",
    )
    parser.add_argument("--user-id", default="U001", help="买家 ID(consumer 链路需要)")
    parser.add_argument("--date", help="目标日期 YYYY-MM-DD,默认取最近一天")
    parser.add_argument("--query", default="", help="自然语言请求,配合 --mode auto")
    parser.add_argument("--no-save", action="store_true", help="不写出结果文件")
    parser.add_argument(
        "--export-graph", action="store_true", help="打印 Mermaid 图结构后退出"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.export_graph:
        print(export_mermaid())
        return 0

    if is_mock_mode():
        print("[提示] 未检测到 DEEPSEEK_API_KEY,以 mock 模式运行(流程完整,文案为兜底内容)")

    initial = {
        "mode": args.mode,
        "query": args.query,
        "user_id": args.user_id,
        "trace": [],
    }
    if args.date:
        initial["target_date"] = args.date

    try:
        result = build_graph().invoke(initial)
    except (KeyError, ValueError, FileNotFoundError) as exc:
        # KeyError 的 str() 会给消息套一层引号,取 args[0] 拿到干净文本
        message = exc.args[0] if exc.args else exc
        print(f"[错误] {message}", file=sys.stderr)
        return 1

    print_terminal(result)

    if not args.no_save:
        _save(result)
    return 0


def _save(state: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    route = state.get("route", "unknown")

    json_path = OUTPUT_DIR / f"{stamp}_{route}.json"
    json_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md_path = OUTPUT_DIR / f"{stamp}_{route}.md"
    md_path.write_text(render_markdown(state), encoding="utf-8")

    print(f"\n结果已保存:\n  {json_path}\n  {md_path}")


if __name__ == "__main__":
    sys.exit(main())
