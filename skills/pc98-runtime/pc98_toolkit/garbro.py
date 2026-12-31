# SPDX-License-Identifier: GPL-2.0-only
"""Optional local GARbro reader. Never publish a plugin's paths as output names."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import native
from .errors import ToolkitError, require
from .formats.archives import read_ald
from .io import digest, json_bytes, protect_inputs, publish_directory, sha256_file

LIMIT = 512 * 1024 * 1024
MAX_ENTRIES = 100_000


def _run(command: list[str], cwd: Path, timeout: int) -> None:
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolkitError(f"GARbro 处理超过 {timeout} 秒，已停止") from exc
    if result.returncode:
        reason = (result.stderr or result.stdout).decode("utf8", errors="replace").strip()
        raise ToolkitError(f"GARbro 读取失败，{reason[:800] or result.returncode}")


def _prepare(directory: Path, reader: Path, work: Path) -> dict[str, str]:
    require(os.name == "nt", "GARbro 读取器需要 Windows 和 .NET Framework")
    base = Path(os.environ["SystemRoot"]) / "Microsoft.NET"
    compilers = [base / arch / "v4.0.30319/csc.exe" for arch in ("Framework64", "Framework")]
    compiler = next((p for p in compilers if p.is_file()), None)
    if compiler is None:
        raise ToolkitError("找不到 .NET Framework 的 csc.exe，请检查本机 .NET Framework 安装")
    require((directory / "GameRes.dll").is_file(), "请用 --garbro-dir 指定含 GameRes.dll 的可信目录")
    # MEF discovers Arc*.dll next to GameRes. Keep input data out of this directory.
    binary = work / "bin"
    binary.mkdir()
    for dll in sorted(directory.glob("*.dll")):
        require(dll.is_file() and not dll.is_symlink(), f"插件文件无效 {dll.name}")
        shutil.copyfile(dll, binary / dll.name)
    shutil.copyfile(reader, binary / "GarbroReader.cs")
    hashes = {p.name: sha256_file(p) for p in sorted(binary.iterdir())}
    _run(
        [
            str(compiler),
            "/nologo",
            "/noconfig",
            "/utf8output",
            "/out:GarbroReader.exe",
            "/r:GameRes.dll",
            "/r:System.dll",
            "/r:System.Core.dll",
            "/r:System.Web.Extensions.dll",
            "/r:System.Xaml.dll",
            *[f"/r:{compiler.parent / 'WPF' / dll}" for dll in ("PresentationCore.dll", "WindowsBase.dll")],
            "GarbroReader.cs",
        ],
        binary,
        60,
    )
    return hashes


def _image(info: dict[str, Any], path: Path) -> None:
    require(
        isinstance(info, dict) and all(type(info.get(k)) is int for k in ("width", "height", "x", "y", "depth")),
        "图像信息不完整",
    )
    width, height = info["width"], info["height"]
    require(width > 0 and height > 0 and width * height <= 16_777_216, "图像尺寸超出范围")
    from PIL import Image

    with Image.open(path, formats=["PNG"]) as decoded:
        require(decoded.size == (width, height), "PNG 尺寸与解码结果不一致")
        decoded.verify()


def _catalog(path: Path, size: int) -> tuple[str, list[dict[str, Any]]]:
    with path.open(encoding="utf8") as stream:
        header = json.loads(stream.readline())
        require(
            isinstance(header, dict)
            and isinstance(header.get("tag"), str)
            and bool(header["tag"])
            and type(header.get("count")) is int
            and 0 <= header["count"] <= MAX_ENTRIES,
            "GARbro 返回的目录头无效",
        )
        entries = []
        for index, line in enumerate(stream):
            entry = json.loads(line)
            require(
                isinstance(entry, dict)
                and isinstance(entry.get("name"), str)
                and all(type(entry.get(k)) is int for k in ("index", "offset", "size"))
                and entry["index"] == index < header["count"]
                and 0 <= entry["offset"] <= size
                and 0 <= entry["size"] <= size - entry["offset"],
                f"目录第 {index} 项不属于当前单文件范围",
            )
            entries.append(entry)
        require(len(entries) == header["count"], "GARbro 返回的目录不完整")
    return header["tag"], entries


def verify_ald(raw: bytes, entries: list[dict[str, Any]], disk: int) -> dict[str, Any]:
    archive = read_ald(raw, disk=disk)
    require(len(archive.entries) == len(entries), "两套 ALD 读取器得到的条目数不同")
    compare = native.resolve("compare_garbro", native.PACKAGE.parents[1], automatic=False)
    if compare is not None:
        compare(archive.entries, entries)
    for i, (expected, other) in enumerate(zip(archive.entries, entries, strict=True)):
        if compare is None:
            for key in ("name", "offset", "size"):
                require(other.get(key) == getattr(expected, key), f"ALD 第 {i} 项的 {key} 不一致")
        require(
            other.get("sha256") == digest(archive.payload(i)),
            f"ALD 第 {i} 项内容不一致",
        )
        other["logical_ids"] = list(expected.logical_ids)
    return {
        "checked": len(entries),
        "disk": disk,
        "scope": "physical-entries",
        "directory_validator": "cpp26-reflection" if compare is not None else "python",
        "logical_ids_from": "toolkit",
    }


def _output(file: Path, image: dict[str, Any] | None = None) -> dict[str, Any]:
    require(file.is_file() and file.resolve() == file, f"导出文件缺失或为链接 {file.name}")
    if image is not None:
        _image(image, file)
    return {"file": file.name, "bytes": file.stat().st_size, "sha256": sha256_file(file)}


def _collect(work: Path, snapshot: Path, mode: str, indices: Sequence[int], disk: int) -> dict[str, Any]:
    result = work / "result.jsonl"
    if mode == "image":
        image = json.loads(result.read_bytes())
        require(isinstance(image, dict), "没有可读的图片")
        return {"image": image, "outputs": [_output(work / "data/image.png", image)]}
    tag, entries = _catalog(result, snapshot.stat().st_size)
    report: dict[str, Any] = {"tag": tag, "entries": entries, "outputs": []}
    if mode == "verify-ald":
        require(tag == "ALD", "此检查只接受 ALD 封包")
        report["verification"] = verify_ald(snapshot.read_bytes(), entries, disk)
    elif mode in ("extract", "png"):
        ext = "png" if mode == "png" else "bin"
        for index in indices or range(len(entries)):
            require(0 <= index < len(entries), f"封包中没有编号 {index}")
            image = entries[index].get("image")
            require((mode == "png") == isinstance(image, dict), "图像导出状态异常")
            item = _output(work / "data" / f"{index:06d}.{ext}", image)
            if mode == "extract":
                require(item["sha256"] == entries[index].get("sha256"), f"第 {index} 项导出后读回的内容不一致")
            report["outputs"].append({"index": index, **item})
    return report


def read(
    source: Path,
    out_dir: Path,
    directory: Path,
    reader: Path,
    *,
    mode: str,
    indices: Sequence[int] = (),
    all_entries: bool = False,
    disk: int = 1,
    max_bytes: int = LIMIT,
    timeout: int = 180,
) -> dict[str, Any]:
    require(mode in ("list", "extract", "image", "png", "verify-ald"), "未知的读取方式")
    if mode in ("extract", "png"):
        require(bool(indices) != all_entries, "请选择 --index 或 --all，两者不能同时使用")
    else:
        require(not indices and not all_entries, "只有导出封包条目时才需要选择编号")
    require(
        len(indices) == len(set(indices)) and all(type(i) is int and 0 <= i < MAX_ENTRIES for i in indices),
        "条目编号重复或超出范围",
    )
    require(0 < max_bytes <= 2**63 - 1 and 0 < timeout <= 86400, "请设置有效的字节上限和超时秒数")
    source, out_dir, directory = source.resolve(), out_dir.resolve(), directory.resolve()
    require(source.is_file(), "找不到输入文件")
    require(mode != "verify-ald" or 1 <= disk <= 255, "ALD 盘号必须在 1 到 255 之间")
    protect_inputs(out_dir, [source, directory, reader])
    require(not out_dir.exists() and not out_dir.is_relative_to(directory), "请使用 GARbro 目录以外的新输出目录")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-garbro-", dir=out_dir.parent) as temp:
        work = Path(temp).resolve()
        tools = _prepare(directory, reader, work)
        snapshot = work / "input" / source.name
        snapshot.parent.mkdir()
        shutil.copyfile(source, snapshot)
        original = sha256_file(snapshot)
        data = work / "data"
        data.mkdir()
        (work / "indices.txt").write_text("".join(f"{i}\n" for i in indices), encoding="ascii")
        _run([str(work / "bin/GarbroReader.exe"), mode, str(snapshot), str(max_bytes)], work, timeout)
        result = _collect(work, snapshot, mode, indices, disk)
        require(sha256_file(source) == original == sha256_file(snapshot), "读取期间输入文件发生变化")
        require(sum(item["bytes"] for item in result["outputs"]) <= max_bytes, "输出超过字节上限")
        result.update(
            format="pc98-garbro-read-v1",
            mode=mode,
            source=source.name,
            source_sha256=original,
            source_bytes=snapshot.stat().st_size,
            tools=tools,
            ok=True,
        )
        # Publish only our own explicitly verified files, never plugin side effects.
        staged = work / "publish"
        staged.mkdir()
        for item in result["outputs"]:
            (data / item["file"]).rename(staged / item["file"])
        (staged / "manifest.json").write_bytes(json_bytes(result))
        publish_directory(staged, out_dir)
    return result
