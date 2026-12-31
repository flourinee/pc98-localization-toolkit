# SPDX-License-Identifier: GPL-2.0-only
"""Build the optional Windows archive readers from the pinned, verified GARbro sources."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import sysconfig
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from bundle import inventory, read_json, sha256

SUPPORTED = sys.platform == "win32"
SKILL = "rebuild-pc98-images"
MODULE = "components/garbro"
LOCK = Path(__file__).with_name("garbro.lock.json")
PYTHON_LOCK = LOCK.with_name("garbro-python.lock")
PROJECTS = ("GameRes", "ArcFormats", "Legacy", "Net20")
LIBRARIES = ("GameRes.dll", "ArcFormats.dll", "ArcLegacy.dll", "Net20.dll")
BUILD_ERRORS = (
    OSError,
    ValueError,
    subprocess.SubprocessError,
    zipfile.BadZipFile,
    ET.ParseError,
    http.client.HTTPException,
)


def _command(args: list[str | Path], cwd: Path, timeout: int = 120) -> bytes:
    result = subprocess.run(
        args,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        message = (result.stderr or result.stdout).decode("utf-8", errors="replace").strip()
        raise ValueError(f"{Path(args[0]).name} 执行失败，{message[-900:]}")
    return result.stdout


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("依赖下载必须使用 HTTPS")
        raw: bytes = response.read(16 * 1024 * 1024 + 1)
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("下载内容超出预期大小")
    return raw


def _compiler() -> tuple[Path, str]:
    tools = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    base = tools / "Reference Assemblies/Microsoft/Framework/.NETFramework"
    version = next(
        (v for v in ("v4.8.1", "v4.8", "v4.7.2", "v4.7.1", "v4.7") if (base / v / "PresentationCore.dll").is_file()),
        None,
    )
    if version is None:
        raise ValueError("未找到 .NET Framework 4.7 至 4.8.1 的开发包，请安装 .NET 桌面生成工具")
    where = tools / "Microsoft Visual Studio/Installer/vswhere.exe"
    if where.is_file():
        locations = _command(
            [
                where,
                "-latest",
                "-products",
                "*",
                "-requires",
                "Microsoft.Component.MSBuild",
                "-find",
                r"MSBuild\**\Bin\MSBuild.exe",
                "-utf8",
            ],
            where.parent,
            15,
        )
        for name in locations.decode("utf-8-sig").splitlines():
            if Path(name).is_file():
                return Path(name), version
    executable = shutil.which("MSBuild.exe")
    if executable:
        return Path(executable).resolve(), version
    raise ValueError("未找到 MSBuild，请安装 Visual Studio 的 .NET 桌面生成工具")


def _has_revision(module: Path, revision: str) -> bool:
    try:
        _command(["git", "cat-file", "-e", revision + "^{commit}"], module, 15)
    except ValueError:
        return False
    return True


def _sources(source: Path, revision: str) -> tuple[bytes, str, str]:
    module = source / MODULE
    if (source / ".git").exists():
        actual = _command(["git", "rev-parse", "HEAD:" + MODULE], source, 15).decode("ascii").strip()
    elif (source / "SOURCE_MANIFEST.json").is_file():
        actual = read_json(source / "SOURCE_MANIFEST.json").get("gitlinks", {}).get(MODULE)
    else:
        # GitHub's automatically generated source archives omit the Git index.
        actual = revision
    if actual != revision:
        raise ValueError("GARbro 子模块版本与构建清单不一致，请核对源码版本")
    if (module / ".git").exists() and shutil.which("git") and _has_revision(module, revision):
        # Read committed blobs only. Do not run a build in the user's checkout.
        data = _command(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "-c",
                "core.eol=lf",
                "archive",
                "--format=zip",
                revision,
                "--",
                *PROJECTS,
                "LICENSE",
            ],
            module,
            45,
        )
        return data, "", "submodule"
    data = _fetch(f"https://codeload.github.com/morkt/GARbro/zip/{revision}")
    return data, f"GARbro-{revision}/", "github"


def _extract_sources(raw: bytes, prefix: str, root: Path, expected: str) -> None:
    files: dict[str, bytes] = {}
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for item in archive.infolist():
            if item.is_dir() or not item.filename.startswith(prefix):
                continue
            name = item.filename[len(prefix) :]
            if name != "LICENSE" and name.split("/")[0] not in PROJECTS:
                continue
            total += item.file_size
            if total > 32 * 1024 * 1024 or name in files or not (root / name).resolve().is_relative_to(root):
                raise ValueError("GARbro 源码清单异常")
            files[name] = archive.read(item)
    # Hash the same source files in Git and codeload, independent of ZIP metadata.
    digest = hashlib.sha256()
    for name, content in sorted(files.items()):
        digest.update(name.encode() + b"\0" + hashlib.sha256(content).digest())
    if digest.hexdigest() != expected:
        raise ValueError("GARbro 源码哈希不符，已停止编译")
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(content)


def _package(spec: dict[str, str], root: Path, notices: Path) -> None:
    name, version = spec["id"], spec["version"]
    key = f"{name.lower()}/{version}/{name.lower()}.{version}.nupkg"
    cache = Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget/packages") / key
    raw = cache.read_bytes() if cache.is_file() else _fetch("https://api.nuget.org/v3-flatcontainer/" + key)
    if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
        raise ValueError(f"{name} {version} 的 NuGet 包哈希不符")
    with zipfile.ZipFile(io.BytesIO(raw)) as package:
        member = spec["member"]
        if member not in package.namelist():
            raise ValueError(f"{name} 缺少 {member}")
        path = root / "packages" / f"{name}.{version}" / member
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(package.read(member))
        for entry in package.namelist():
            if entry.casefold() in ("license", "license.txt", "third-party-notices.txt", name.casefold() + ".nuspec"):
                (notices / f"{name}-{entry}").write_bytes(package.read(entry))


def _adapt_projects(root: Path) -> None:
    # These edits apply only to the locked revision in an empty temporary directory.
    ET.register_namespace("", "http://schemas.microsoft.com/developer/msbuild/2003")
    for name in PROJECTS:
        path = root / name / (name + ".csproj")
        tree = ET.parse(path)
        for parent in tree.iter():
            for child in list(parent):
                tag = child.tag.rsplit("}", 1)[-1]
                if tag in ("PreBuildEvent", "PostBuildEvent", "RestorePackages"):
                    parent.remove(child)
                elif tag == "Import" and "NuGet.targets" in child.get("Project", ""):
                    parent.remove(child)
                elif tag == "Target" and child.get("Name") == "EnsureNuGetPackageBuildImports":
                    parent.remove(child)
                elif tag == "HintPath" and child.text:
                    child.text = child.text.replace("NAudio.1.7.3", "NAudio.1.10.0")
                elif name == "Legacy" and tag == "Compile" and child.get("Include") == r"Nanami\ArcBMM.cs":
                    # No such source exists in the pinned upstream tree.
                    parent.remove(child)
        tree.write(path, encoding="utf-8", xml_declaration=True)


def _compile(root: Path, compiler: Path, framework: str) -> None:
    _adapt_projects(root)
    _command(
        [
            compiler,
            root / "Legacy/Legacy.csproj",
            "/nologo",
            "/m:2",
            "/nr:false",
            "/v:q",
            "/p:Configuration=Release",
            "/p:Platform=AnyCPU",
            f"/p:TargetFrameworkVersion={framework}",
            "/p:UseSharedCompilation=false",
            "/p:ImportDirectoryBuildProps=false",
            "/p:ImportDirectoryBuildTargets=false",
            "/p:Deterministic=true",
            "/p:DebugType=None",
            "/p:DebugSymbols=false",
        ],
        root,
        180,
    )


def probe(skills: Path, directory: Path) -> None:
    """Exercise a real ALD entry without requiring a game, Pillow or a GUI."""
    with tempfile.TemporaryDirectory(prefix="pc98-garbro-probe-") as temp:
        work = Path(temp)
        archive = work / "probe.ald"
        header = b"".join(i.to_bytes(3, "little") for i in (1, 2, 3)).ljust(256, b"\0")
        link = b"\x01\x01\x00".ljust(256, b"\0")
        entry = struct.pack("<IIQ", 32, 2, 0) + b"probe.bin".ljust(16, b"\0") + b"OK"
        archive.write_bytes(header + link + entry.ljust(256, b"\0") + struct.pack("<IIBH5x", 0x014C4E, 16, 1, 1))
        result = _command(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                skills / SKILL / "scripts/garbro.py",
                "verify-ald",
                archive,
                "--garbro-dir",
                directory,
                "--out-dir",
                work / "checked",
            ],
            work,
            60,
        )
        if json.loads(result).get("verification", {}).get("checked") != 1:
            raise ValueError("GARbro 读取自检未通过")


def _install_worker_packages(work: Path, payload: Path) -> None:
    # Keep interop wheels private. Never install packages into the calling environment.
    packages = work / "packages-python"
    _command(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "install",
            "--no-input",
            "--no-cache-dir",
            "--no-compile",
            "--only-binary=:all:",
            "--no-deps",
            "--require-hashes",
            "--target",
            packages,
            "-r",
            PYTHON_LOCK,
        ],
        work,
        180,
    )
    shutil.copytree(
        packages, payload / "python", ignore=shutil.ignore_patterns("Scripts", "bin", "__pycache__", "*.pyc")
    )
    shutil.copyfile(PYTHON_LOCK, payload / PYTHON_LOCK.name)


def build(source: Path, work: Path, lock: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    compiler, framework = _compiler()
    root = work / "source"
    payload = work / "garbro"
    notices = payload / "licenses"
    notices.mkdir(parents=True)
    raw, prefix, origin = _sources(source, lock["revision"])
    _extract_sources(raw, prefix, root, lock["source_sha256"])
    shutil.copyfile(root / "LICENSE", notices / "GARbro-LICENSE.txt")
    with ThreadPoolExecutor(max_workers=4) as pool:
        for job in [pool.submit(_package, spec, root, notices) for spec in lock["packages"]]:
            job.result()
    _compile(root, compiler, framework)
    for dll in LIBRARIES:
        shutil.copyfile(root / "bin/Release" / dll, payload / dll)
    for spec in lock["packages"]:
        item = Path(spec["member"])
        shutil.copyfile(root / "packages" / (spec["id"] + "." + spec["version"]) / item, payload / item.name)
    shutil.copyfile(LOCK, payload / LOCK.name)
    _install_worker_packages(work, payload)
    probe(source / "skills", payload)
    return payload, {"source": origin, "framework": framework, "compiler": str(compiler)}


def recipe() -> str:
    key = (
        sha256(Path(__file__)),
        sha256(LOCK),
        sha256(PYTHON_LOCK),
        sys.implementation.cache_tag,
        sysconfig.get_platform(),
    )
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()


def prepare(
    source: Path, target: Path, work: Path | None, receipt: dict[str, Any] | None, mode: str
) -> tuple[Path | None, dict[str, Any]]:
    """A dry run has no work folder and never downloads, builds or runs a probe."""
    if mode == "off" or not SUPPORTED:
        return None, {"status": "disabled" if mode == "off" else "unsupported"}
    lock = read_json(LOCK)
    identity = {"revision": lock["revision"], "recipe": recipe()}
    prior = (receipt or {}).get("garbro", {})
    installed = target / SKILL / "garbro"
    previous = {
        k.removeprefix("garbro/"): v
        for k, v in (receipt or {}).get("installed", {}).get(SKILL, {}).items()
        if k.startswith("garbro/")
    }
    if (
        all(prior.get(k) == v for k, v in identity.items())
        and set(LIBRARIES) <= previous.keys()
        and installed.is_dir()
        and inventory(installed) == previous
    ):
        return installed, {**prior, "status": "reused"}
    if work is None:
        return None, {**identity, "status": "planned"}
    try:
        payload, details = build(source, work, lock)
    except BUILD_ERRORS as error:
        if mode == "required":
            raise ValueError(f"GARbro 编译或自检失败，{error}") from error
        return None, {**identity, "status": "unavailable", "warning": f"GARbro 不可用，基础技能仍会安装。{error}"}
    return payload, {**identity, **details, "status": "built"}
