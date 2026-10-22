# Third-party sources

The exact checked file inventory and SHA-256 values are in [third_party.json](third_party.json).

| Component | Location | Terms and provenance |
|---|---|---|
| WenQuanYi Bitmap Song converted TTF and corresponding PCF | skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/ | GPL-2.0-only WITH Font-exception-2.0. Original AUTHORS, GPL text, exception and conversion notes are bundled unchanged. |
| BoutiqueBitmap9x9 1.93, unmodified test font | tests/fixtures/fonts/boutique9/ | Complete upstream composite notice retained, including BoutiqueBitmap, M+ / BestTen and the OFL-1.1 Fusion Pixel component. Identified as LicenseRef-BoutiqueBitmap9x9-Upstream to avoid relabeling the whole notice as a single different license. |
| IDA-MCP 0.8.1 with local modifications | components/ida-mcp/ | Independent GPL-3.0-only program, based on Captain-AI-Hub/IDA-MCP commit 51537db72f5f792c57983ff4badae58f63a8e06a. Original authors/license remain; UPSTREAM.json and LOCAL_CHANGES.md describe provenance and modifications. |

WQY sources: [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF). The original WenQuanYi authors and conversion provenance are recorded in the bundled upstream documents.

BoutiqueBitmap9x9 source: [release 1.93](https://github.com/scott0107000/BoutiqueBitmap9x9/releases/tag/1.93). Its source font and the complete license/copyright notice are copied without modification. The filename containing “OFL” is preserved from the local upstream source; it does not remove the other notices inside that file.

The licensed test font is required by the repository regression suite. Tests fail if it or its license is missing. No PC-88 skill installation or private font directory is required.

Runtime Python libraries are installed from the pinned requirement files and are not vendored. imageio-ffmpeg is a test dependency providing an independently installed decoder; the project does not include its executable in the source archive. Review that package's own notices if redistributing a runtime environment.

IDA and DOSBox-X are optional external tools for native project work. They are neither relicensed nor bundled here.

The IDA-MCP plugin source is included separately from IDA itself. Its own dependency declarations and GPLv3 license remain in that component. Runtime dependencies are installed into an independent environment, not copied into this repository; see [IDA-MCP setup and verification](docs/ida-mcp.md).
