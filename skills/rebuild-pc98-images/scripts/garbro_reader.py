# SPDX-License-Identifier: GPL-2.0-only
"""Isolated Python worker for GARbro. Only the coordinator publishes files."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from importlib import import_module
from pathlib import Path
from typing import Any, TextIO


@contextmanager
def managed(resource: Any) -> Iterator[Any]:
    try:
        yield resource
    finally:
        resource.Dispose()


class Reader:
    def __init__(self, limit: int):
        # Import CLR namespaces only inside the disposable worker.
        try:
            pythonnet = import_module("pythonnet")
        except ModuleNotFoundError as exc:
            raise RuntimeError("请在运行此命令的 Python 环境中安装可选依赖 pythonnet") from exc
        pythonnet.load("netfx")
        clr = import_module("clr")
        runtime = import_module("System.Runtime.InteropServices").RuntimeEnvironment
        wpf = Path(runtime.GetRuntimeDirectory()) / "WPF"
        for library in (wpf / "WindowsBase.dll", wpf / "PresentationCore.dll", Path(__file__).with_name("GameRes.dll")):
            clr.AddReference(str(library))
        self.game = import_module("GameRes")
        self.imaging = import_module("System.Windows.Media.Imaging")
        self.io = import_module("System.IO")
        system = import_module("System")
        self.buffer = system.Array.CreateInstance(system.Byte, 65536)
        self.remaining = limit

    def spend(self, size: int) -> None:
        if not 0 <= size <= self.remaining:
            raise ValueError("导出或核对的总量超过 --max-bytes")
        self.remaining -= size

    def read_entry(self, archive: Any, entry: Any, destination: Path | None) -> str:
        # OpenEntry can decompress data. Only ALD verification assumes the stored size.
        digest = hashlib.sha256()
        size = 0
        with (
            managed(archive.OpenEntry(entry)) as source,
            destination.open("xb") if destination else nullcontext() as output,
            memoryview(self.buffer) as buffer,
        ):
            while count := source.Read(self.buffer, 0, len(buffer)):
                self.spend(count)
                size += count
                if destination is None and size > entry.Size:
                    raise ValueError("ALD 条目超出声明长度")
                block = buffer[:count]
                digest.update(block)
                if output is not None:
                    output.write(block)
        if destination is None and size != entry.Size:
            raise ValueError("ALD 条目内容不完整")
        return digest.hexdigest()

    def preview(self, decoder: Any, destination: Path) -> dict[str, Any]:
        with managed(decoder):
            info = decoder.Info
            if info is None or not 0 < info.Width * info.Height <= 16_777_216:
                raise ValueError("图像尺寸无效或超过 16,777,216 像素")
            image = decoder.Image
            encoder = self.imaging.PngBitmapEncoder()
            encoder.Frames.Add(self.imaging.BitmapFrame.Create(image.Bitmap))
            with managed(
                self.io.FileStream(str(destination), self.io.FileMode.CreateNew, self.io.FileAccess.Write)
            ) as output:
                encoder.Save(output)
                self.spend(output.Length)
            return {
                "width": image.Width,
                "height": image.Height,
                "x": image.OffsetX,
                "y": image.OffsetY,
                "depth": image.BPP,
                "format": decoder.SourceFormat.Tag if decoder.SourceFormat is not None else "",
            }

    def run(self, mode: str, path: str, writer: TextIO) -> None:
        if mode == "image":
            decoder = self.game.ImageFormatDecoder.Create(self.game.VFS.OpenBinaryStream(path))
            write_json(writer, self.preview(decoder, Path("data/image.png")))
            return
        selected = set(map(int, Path("indices.txt").read_text(encoding="ascii").splitlines()))
        archive = self.game.ArcFile.TryOpen(path)
        if archive is None:
            raise ValueError("无法识别封包，请核对格式和所需插件")
        with managed(archive):
            if mode == "verify-ald" and archive.Tag != "ALD":
                raise ValueError("此检查只接受 ALD 封包")
            if archive.Dir.Count > 100_000:
                raise ValueError("封包超过 100,000 个条目")
            write_json(writer, {"tag": archive.Tag, "count": archive.Dir.Count})
            for index, entry in enumerate(archive.Dir):
                name = Path("data") / f"{index:06d}"
                row = {
                    "index": index,
                    "name": entry.Name,
                    "type": entry.Type,
                    "offset": entry.Offset,
                    "size": entry.Size,
                    "sha256": None,
                    "image": None,
                }
                if mode == "verify-ald":
                    row["sha256"] = self.read_entry(archive, entry, None)
                elif not selected or index in selected:
                    if mode == "extract":
                        row["sha256"] = self.read_entry(archive, entry, name.with_suffix(".bin"))
                    elif mode == "png":
                        row["image"] = self.preview(archive.OpenImage(entry), name.with_suffix(".png"))
                write_json(writer, row)


def write_json(writer: TextIO, row: dict[str, Any]) -> None:
    writer.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        mode, source, budget, private = sys.argv[1:]
        if private:
            sys.path.insert(0, private)
        reader = Reader(int(budget))
        with Path("result.jsonl").open("x", encoding="utf8") as writer:
            reader.run(mode, source, writer)
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
