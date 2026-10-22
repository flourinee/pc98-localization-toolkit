# Standalone IDA-MCP gateway

## Environment profile

This document records the standalone IDA-MCP 0.8.1 API profile with local fixes. Revalidate live schemas, readiness and input identity when using another version. The toolkit repository includes this local variant's source in components/ida-mcp, with separate GPL-3.0-only licensing and provenance. IDA itself remains external; the skill installer does not install or restart the gateway plugin.

From that component directory, scripts/package_hcli.py builds a local HCLI package and scripts/hcli_install.py installs it for the selected IDA. The local package carries its modification notices. run_offline_tests.py runs an explicit offline test list in a temporary copy; its success does not prove a real IDA database was analyzed. Resolve the source checkout or installed CLI through the current project configuration rather than assuming this component exists beside an installed skill.

Resolve the IDA executable, its own Python interpreter and gateway CLI from the user's configuration. In the repository, config.example.json documents ida.executable, ida.python, ida.cli and ida.gateway_url; scripts/doctor.py can check supplied paths without launching them. Installed skills should use the corresponding project configuration instead of assuming a repository path.

The example gateway URL is http://127.0.0.1:11338/mcp. The older http://127.0.0.1:13337/mcp belongs to a different implementation. An existing process or client may still use an older implementation; do not hot-reload incompatible packages into an active database.

Use loopback listeners by default. Keep any remote gateway token in local configuration or the client's secret facility, never in committed examples or evidence. Do not assume automatic startup or unsafe tools are enabled.

Use the IDAPython interpreter that belongs to the selected IDA installation. Launch IDA with its installation directory as the working directory when required by its Python DLL configuration. Check that interpreter's dependency consistency after changes; machine-specific pins are not universal requirements.

## Connection and selection

1. Call `check_connection` and then `list_instances`. A reachable gateway with zero instances is not a broken MCP connection.
2. Match `input_file` and `idb`, and inspect `pid`, `port`, `ready`, `effective_state`, and `main_thread_stale`. Use ready instances for normal analysis.
3. Call `get_metadata` with an explicit `port`, then fetch `get_entry_points` or `get_cursor`. Check the returned identity and architecture against the intended binary.
4. Continue specifying `port`. `select_instance` changes a gateway-wide default shared with other clients; it is not a per-chat selection.

Forwarded backend tools accept additional `port` and `timeout` parameters at the gateway. Direct instance tools do not accept these proxy-only parameters. Lifecycle tools have their own schemas; inspect them separately.

`starting` and `analyzing` instances can exist before their listener is ready. The gateway's pending-instance TTL is 180 seconds. A ready instance can be `unresponsive` because its main-thread heartbeat is stale, even while TCP is reachable. Preserve the exact error, wait or reduce the operation appropriately, and do not repeatedly launch replacement IDAs.

## Current query shapes

These are backend argument examples; add the verified `port` when using the gateway.

Replace example addresses and `main` with a function actually returned by `list_functions`; stripped binaries may not contain a `main` symbol.

| Capability | Tool and arguments |
| --- | --- |
| Metadata | `get_metadata {}` |
| Functions | `list_functions {"offset":0,"count":20,"pattern":"main"}` |
| Small instruction range | `linear_disasm {"start_address":"0x401000","count":16}` |
| Whole-function disassembly | `disasm {"addr":"main"}` |
| Pseudocode | `decompile {"addr":"main"}` |
| Callers / callees | `get_callers {"addr":"main"}` / `get_callees {"addr":"main"}` |
| Xrefs | `xrefs_to {"addr":"0x401000"}` / `xrefs_from {"addr":"0x401000"}` |
| CFG | `get_basic_blocks {"addr":"main"}` |
| Raw bytes | `get_bytes {"addr":"0x401000","size":16}` |
| Integer | `read_scalar {"addr":"0x401000","width":4,"signed":false}` |
| String | `get_string {"addr":"0x404000","max_len":128}` |
| String search | `list_strings {"offset":0,"count":20,"pattern":"error","regex":false}` |
| Name regex search | `find_regex {"pattern":"^sub_40","limit":20,"offset":0}` |
| Listing text | `search_text {"query":"CreateFile","regex":false,"limit":20}` |
| Byte search | `find_bytes {"pattern":"48 8B ??","limit":20}` |
| Call graph | `callgraph {"roots":"main","max_depth":2,"max_nodes":100}` |

Important differences from the previous implementation:

- `list_funcs`, `server_health`, `imports`, `get_int`, and `open_file` are not the new gateway names. Use the discovered catalog; likely counterparts are `list_functions`, `get_metadata` plus instance state, `list_imports`, `read_scalar`, and `open_in_ida`.
- A shared name does not imply a shared schema. New `get_bytes` takes `addr` and `size`, not a `regions` list. `find_bytes` takes one `pattern`. The supported bulk address form is generally a comma-separated string, not an arbitrary list; inspect each schema.
- `find_regex` searches names. Use `list_strings` with `regex=true` for string-content regex searches.
- `decompile` returns plain C text, including comment-form errors. Do not require a `pseudocode` property. `disasm` returns per-function objects and can be large; prefer `linear_disasm` for bounded reads.
- The repository's text-result wrapper emits one text content block. JSON-decode that block when it is JSON; retain plain text otherwise. Do not assume `structuredContent` or `response.data` exists, and do not recursively decode string values that happen to look like JSON.
- Inspect both top-level errors and per-item errors. An HTTP 200 can contain an application error; a tool rejection is not proof of failed transport. Paginated results may contain only `total` and `items`; advance by the number of returned items and honor truncation flags.

## CLI fallback and resources

When this chat has stale or missing MCP tool bindings, the installed CLI can access the new gateway without guessing old schemas. In PowerShell, set PC98_IDA_PYTHON and PC98_IDA_CLI to the verified local paths:

```powershell
$idaPython = $env:PC98_IDA_PYTHON
$idaCli = $env:PC98_IDA_CLI
& $idaPython $idaCli gateway status --json
& $idaPython $idaCli ida list --json
& $idaPython $idaCli tool call get_metadata --port 10000 --params '{}'
& $idaPython $idaCli tool call list_functions --port 10000 --params '{"offset":0,"count":5}'
& $idaPython $idaCli resource read 'ida://idb/metadata' --port 10000 --json
```

Replace `10000` with the verified registered port. The gateway MCP surface exposes tools, not `ida://` resources. Use the CLI resource commands or a direct instance MCP client for resources; an empty gateway resource list does not prove resources are unsupported. Read resource discovery results before constructing an unfamiliar URI.

Only when starting the gateway is authorized and needed:

```powershell
& $idaPython $idaCli gateway start --timeout 30
```

Starting a gateway does not start an IDA instance. `open_in_ida` launches IDA, prefers a companion IDB, and uses a timestamped copy when a staging directory is configured. A staging failure now fails closed instead of opening the original. Never treat a launch request as successful analysis until the correct ready instance appears.

## Mutation and recovery boundaries

- `enable_unsafe=false` hides `py_eval`, `py_exec_file`, binary-patching tools, and debugger operations. Missing tools can reflect policy rather than installation failure. The remaining tools still include IDB mutations and lifecycle commands.
- Authorization for analysis alone does not authorize renaming, typing, comments, modeling, saving, closing IDA, or enabling unsafe tools. Record every authorized mutation.
- `py_eval`, when explicitly enabled, uses one script namespace so functions can read earlier variables. Calls do not share script-local variables. It executes on IDA's main thread; long scripts can block the UI and outlive a client timeout. Do not blindly retry a timed-out mutation.
- A cancelled main-thread callback is now an error, not a successful `None` return. Confirm actual state before retrying a write.
- Keep the current IDB intact during plugin migration. Use a copied sample for installation smoke tests. Restart a user-owned active IDA only with permission, and refresh the client's tool inventory after endpoint changes.
