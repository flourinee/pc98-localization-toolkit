# SPDX-License-Identifier: GPL-2.0-only
"""Build and test the optional C++26 extension outside the flat skills tree."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile

from bundle import ROOT, read_json, sha256, source_files, source_git, write_json
from pc98_toolkit import native
from pc98_toolkit.io import publish_directory

COMPONENT = ROOT / 'components/pc98-native'
OUT = ROOT / '.artifacts/native'


def revision(source):
    state = source_git(source)
    if state is None and (source / 'SOURCE_MANIFEST.json').is_file():
        source_files(source, require_manifest=True)
        state = read_json(source / 'SOURCE_MANIFEST.json').get('source_git')
    return state


def main():
    import pybind11
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args()
    state = revision(ROOT)
    out = args.out.resolve()
    build = out / 'build'
    subprocess.run(['cmake', '-S', str(COMPONENT), '-B', str(build), '-G', 'Ninja',
                    '-DCMAKE_BUILD_TYPE=Release', '-DPython_EXECUTABLE=' + sys.executable,
                    '-Dpybind11_DIR=' + pybind11.get_cmake_dir()], check=True)
    subprocess.run(['cmake', '--build', str(build), '--parallel', '4'], check=True)
    subprocess.run(['ctest', '--test-dir', str(build), '--no-tests=error', '--output-on-failure'], check=True)
    path, compiler, reflection = (build / 'extension.txt').read_text('utf8').splitlines()
    binary = Path(path)
    if binary.name != native.FILENAME:
        raise ValueError(f'expected {native.FILENAME}, got {binary.name}')
    sys.path.insert(0, str(binary.parent))
    import _pc98_native as extension
    if extension.API_VERSION != native.API or Path(extension.__file__).resolve() != binary:
        raise ValueError('incompatible extension')
    if state != revision(ROOT):
        raise ValueError('source changed during native build')
    manifest = dict(format='pc98-native-v1', source_git=state, api=native.API,
                    filename=binary.name, sha256=sha256(binary), platform=sysconfig.get_platform(),
                    compiler=compiler, reflection=reflection == '1', build_type='Release',
                    pybind11=pybind11.__version__, capabilities=native.capabilities(extension))
    with tempfile.TemporaryDirectory(dir=out) as folder:
        stage = Path(folder) / 'package'
        stage.mkdir()
        shutil.copyfile(binary, stage / binary.name)
        write_json(stage / native.MANIFEST, manifest)
        publish_directory(stage, out / 'package', replace=True)
    print(out / 'package' / native.MANIFEST)


if __name__ == '__main__':
    main()
