#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""用本地 GARbro 读取封包、导出图片，或与工具链交叉核对 ALD。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))

from pc98_toolkit import garbro
from pc98_toolkit.io import CLI_ERRORS
from pc98_toolkit.options import ConfiguredParser, configured_args


def main() -> int:
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("list", "extract", "image", "verify-ald"),
        help="列目录、导出封包条目、单图转 PNG 或核对 ALD",
    )
    parser.add_argument("source", type=Path)
    parser.add_argument("--garbro-dir", type=Path, help="含 GameRes.dll 和插件的可信目录，默认使用安装器准备的 DLL")
    parser.add_argument("--out-dir", type=Path, required=True, help="新目录，存放 manifest.json 和导出文件")
    select = parser.add_mutually_exclusive_group()
    select.add_argument("--index", type=int, action="append", help="从 0 开始的条目编号，可重复指定")
    select.add_argument("--all", action="store_true", help="明确导出全部条目")
    parser.add_argument("--png", action="store_true", help="把选中的封包图片解码为 PNG")
    parser.add_argument("--disk", type=int, default=1, help="核对 ALD 逻辑编号时使用的盘号")
    parser.add_argument("--max-bytes", type=int, default=garbro.LIMIT, help="导出或核对的总字节上限")
    parser.add_argument("--timeout", type=int, default=180, help="读取超时秒数")
    args = configured_args(parser, "rebuild-pc98-images", "garbro.py")
    if args.png and args.command != "extract":
        parser.error("--png 仅与 extract 一起使用")
    try:
        result = garbro.read(
            args.source,
            args.out_dir,
            args.garbro_dir or Path(__file__).resolve().parents[1] / "garbro",
            Path(__file__).with_name("garbro_reader.py"),
            mode="png" if args.png else args.command,
            indices=args.index or (),
            all_entries=args.all,
            max_bytes=args.max_bytes,
            disk=args.disk,
            timeout=args.timeout,
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": result["mode"],
                    "tag": result.get("tag") or result.get("image", {}).get("format"),
                    "entries": len(result.get("entries", [])),
                    "exported": len(result["outputs"]),
                    "verification": result.get("verification"),
                    "manifest": str(args.out_dir / "manifest.json"),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except CLI_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
