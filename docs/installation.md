# Installation and removal

## Python environment

Create an isolated Python 3.11+ environment. requirements.txt pins runtime/build dependencies; requirements-dev.txt adds the real compressed-audio decoder used by tests. The installer itself uses only the standard library.

The repository is the canonical source. Installing creates deployment copies rather than moving development files into a user profile.

## Targets and selection

install.py uses --target when supplied. Otherwise it reads CODEX_HOME/skills, falling back to the user's .codex/skills directory. It never changes CODEX_HOME or installs Python packages globally.

All eight PC-98 and four shared skills are installed by default. --skill may be repeated; declared code dependencies are added automatically. Consult toolkit.json for the dependency graph. Documentation may describe optional workflows outside a selected subset; install the whole bundle for the complete eight-module flow.

Keep all selected skills as siblings so Python imports and Markdown references resolve. When migrating an older installation split across .codex/skills and .agents/skills, archive duplicate skill names before activating the new flat installation. The installer does not silently modify a second discovery root.

To exercise an installed copy, run the example launcher from the repository and select the installed skills explicitly:

```sh
python scripts/install.py install --target .artifacts/installed-skills
python scripts/run_example.py --skills-dir .artifacts/installed-skills --out .artifacts/installed-example
python scripts/install.py uninstall --target .artifacts/installed-skills
```

The launcher and synthetic source data stay in the checkout; `--skills-dir` selects the deployed tool implementations. Use a new output directory for each run.

## Conflict and recovery behavior

- --dry-run performs validation and reports the selection without creating the target or backups.
- Existing unmanaged skill directories require --replace. Their complete contents are moved to a backup before replacement.
- The receipt .pc98-toolkit-install.json records the installed hashes and any original directories. It contains no executable skill instructions.
- Clean managed installations can be updated. Changed files require --replace; user changes are preserved in the new backup.
- Changing the selected skill set requires uninstalling first.
- Backups live in pc98-toolkit-backups beside the target directory, not within skill discovery.
- verify checks current installed files against the receipt.
- uninstall refuses modified installations by default. --force first preserves those changes in an uninstall backup. Any originally replaced skill directory is restored.
- Unexpected failure during replacement/removal rolls back completed directory moves. Unrelated skills are untouched.
- Missing or modified original backups stop uninstall before removal.

Keep the receipt and backups until you no longer need restoration. Avoid placing an installation target inside the repository's source skills directory.

## Native tool configuration

Copy [config.example.json](../config.example.json) to config.local.json and set your own IDA executable, its IDAPython, the IDA-MCP CLI, DOSBox-X executable/font, and optional FFmpeg. Relative paths resolve beside that config file. The example gateway URL is localhost; no credentials are included.

doctor.py reports configured and missing paths without launching native applications. --require-native requests all IDA/DOSBox-X paths; ordinary offline tools and tests do not need them. A valid file path is not proof of the program version, live connection or correct font.

Each project still supplies its hash-verified inputs, recovered layout and engine adapter.

## Run-option resource

Version 0.2.0 installs pc98-runtime alongside any selected PC-98 skill. It has no SKILL.md and is not an extra entrypoint. The receipt tracks it with the same hashes and backup/restore behavior as skills. Updating a managed 0.1.0 selection adds this resource without changing the selected skills. Keep project configs and confirmation records outside installed directories; see [run options](run-options.md).
