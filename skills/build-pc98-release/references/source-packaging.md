# Source packaging

Default --skill-root resolves to sibling build-pc98-fonts; explicit overrides remain supported.

```powershell
python scripts/package_gpl_release.py verify
python scripts/package_gpl_release.py package --out work/wqy-source.zip
python scripts/package_gpl_release.py verify --profile work/font-sources.json
python scripts/package_gpl_release.py package --profile work/font-sources.json --map work/font-map.json --interchange-dir work/glyphs --out work/multi-font-source.zip
```

The WQY preset retains its sources and GPL/exception rules. Multi-source profiles collect each font, corresponding sources, license texts and notice separately. Tools remain GPL-2.0-only; the WQY exception never relicenses other fonts. Unknown license metadata, missing texts and mismatched source hashes fail.

Multi-source archives contain portable source paths, scripts/common code, pinned requirements, optional explicit map and source-derived component. A v2 component requires --map and matching profile/map/binary identities; portable rebuilding must match supplied pixels/atlas before packaging. Only explicitly requested project maps are included; generic WQY packages still omit game-specific character sets.

No mixed original-game template is a neutral component. Preserve the local/distributable boundaries in [the source guide](font-source-and-release.md).

ZIPs use fixed timestamps, modes and ordering, with SHA256SUMS. Two clean builds must match. Extracted sources rebuild the component through source/scripts/build_font_interchange.py and source/font-sources.json. Repack verified unchanged contents with:

```powershell
python source/package_gpl_release.py package --release-root . --out ../repacked.zip
```

The inventory/hash check excludes local Python caches. Game build/install/disk tools remain project inputs; verify the final extracted archive, supported baselines, repeat application, unknown-version rejection and recovery while preserving saves/configuration.
