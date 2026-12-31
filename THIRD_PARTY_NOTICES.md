# Third-party sources

The exact checked file inventory and SHA-256 values are in [third_party.json](third_party.json).

| Component | Location | Terms and provenance |
|---|---|---|
| WenQuanYi Bitmap Song converted TTF and corresponding PCF | skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/ | GPL-2.0-only WITH Font-exception-2.0. Original AUTHORS, GPL text, exception and conversion notes are bundled unchanged. |
| BoutiqueBitmap9x9 1.93, unmodified test font | tests/fixtures/fonts/boutique9/ | Complete upstream composite notice retained, including BoutiqueBitmap, M+ / BestTen and the OFL-1.1 Fusion Pixel component. Identified as LicenseRef-BoutiqueBitmap9x9-Upstream to avoid relabeling the whole notice as a single different license. |

WQY sources: [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF). The original WenQuanYi authors and conversion provenance are recorded in the bundled upstream documents.

BoutiqueBitmap9x9 source: [release 1.93](https://github.com/scott0107000/BoutiqueBitmap9x9/releases/tag/1.93). Its source font and the complete license/copyright notice are copied without modification. The filename containing “OFL” is preserved from the local upstream source; it does not remove the other notices inside that file.

The licensed test font is required by the repository regression suite. Tests fail if it or its license is missing. No PC-88 skill installation or private font directory is required.

Runtime Python libraries are installed from the pinned requirement files and are not vendored. imageio-ffmpeg is a test dependency providing an independently installed decoder; the project does not include its executable in the source archive. Review that package's own notices if redistributing a runtime environment.

IDA and DOSBox-X are optional external tools for native project work. They are neither relicensed nor bundled here.

The [IDA-MCP integration](docs/ida-mcp.md) uses an optional Git submodule pointing to [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP). Its source, dependencies and [GPL-3.0-only license](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/LICENSE) stay with upstream. Toolkit source archives omit the submodule contents.

The optional [GARbro submodule](https://github.com/morkt/GARbro) at `components/garbro` points to the upstream [MIT-licensed source](https://github.com/morkt/GARbro/blob/b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0/LICENSE). Source ZIPs exclude the checkout and its binaries. The Windows installer can build the libraries locally and retrieve pinned dependencies. It places the upstream license and available package notices under the deployed image skill’s `garbro/licenses` directory. See the [reader instructions](skills/rebuild-pc98-images/references/garbro.md) for setup.
