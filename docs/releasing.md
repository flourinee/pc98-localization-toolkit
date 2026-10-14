# Source release procedure

1. Update VERSION, toolkit.json and CHANGELOG.md together.
2. Install requirements-dev.txt in a clean environment.
3. Run python scripts/check.py. Required font fixtures must not be missing or skipped.
4. Run python scripts/run_example.py with a new output directory.
5. Build two archives into separate directories and compare their SHA-256 values.
6. Verify the final ZIP, extract it into a path containing spaces/non-ASCII characters, and run its checks/example/installer with a new target.
7. Review the tracked files and third_party.json, commit the source, and create the intended Git tag.
8. Push to your GitHub repository and attach the ZIP and SHA256SUMS to a release when ready.

```sh
python scripts/build_release.py --out .artifacts/release-a
python scripts/build_release.py --out .artifacts/release-b
python scripts/build_release.py --out dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.1.0.zip
```

build_release.py accepts only the public source layout, validates skill metadata/links and third-party hashes, excludes development outputs, and creates a SOURCE_MANIFEST.json listing every source member. The external SHA256SUMS identifies the finished ZIP. Stored ZIP members, fixed order, timestamps and permissions make archives independent of zlib version.

CI runs the same checks on Windows/Linux, checks repeated archive builds and uploads build artifacts. The workflow uses read-only repository permissions and does not create a GitHub release or push commits automatically.

Before the first push, set your own remote URL. The repository has no embedded owner URL or authentication token. Local preparation does not require publishing to GitHub.

Do not commit config.local.json, .env, virtual environments, local backups, IDBs, game inputs or run outputs. Licensed fonts and the original synthetic binary fixture are deliberate source inputs; their provenance is documented.

Native IDA/emulator/game validation remains a separate project activity. Public CI does not include proprietary native applications or real game data.
