# PC-98 toolkit local IDA-MCP variant

Imported and marked modified on 2026-10-22. This component is based on Captain-AI-Hub/IDA-MCP 0.8.1, commit `51537db72f5f792c57983ff4badae58f63a8e06a`. It is maintained here as a separate **GPL-3.0-only** program; see [LICENSE](LICENSE) and [UPSTREAM.json](UPSTREAM.json). The surrounding toolkit's GPL-2.0-only notice does not relicense this component.

## Local runtime changes included

- Keep instance PID/port/database identity stable across queued gateway calls, serialize calls per instance, and reject changed or conflicting targets.
- Preserve pending-instance readiness and health state; validate gateway JSON objects, identifiers, tool names and timeouts before dispatch.
- Keep Python execution in one namespace per call so definitions can read earlier script variables.
- Report cancelled IDA main-thread callbacks as errors, preserve address zero, and tighten identifier/pattern handling.
- Fail closed when requested launch staging fails, use the selected executable's working directory, and avoid inheriting CLI pipes in detached processes.
- Avoid plugin entry-class collisions with a legacy MCP plugin.

The imported test additions cover those behaviors using fake IDA modules and simulated gateway backends. UPSTREAM.json lists the exact locally modified and added files at import. Future changes are managed through this repository's Git history.

The toolkit also retains ordinal-only imports in `list_imports` and measures pending-instance expiry from the last heartbeat.

## Repository packaging adjustments

- Keep direct dependency ranges in requirements.in and install the reviewed universal requirements.lock through requirements.txt. The lock includes transitive versions, platform markers and distribution hashes; it is regenerated separately from the surrounding toolkit environment.

- Normalize source text to LF while retaining the upstream license bytes.
- Replace personal machine paths in the Chinese usage guide and synthetic user-home paths in test fixtures with portable examples.
- Include this notice, provenance and Chinese usage in HCLI packages, so the local variant is identifiable after installation.
- Provide run_offline_tests.py in the full source checkout with an explicit test selection. It works on a temporary source copy and never selects tests requiring a live IDA gateway or database. Development tests are available in the source checkout, not the installed HCLI plugin payload.
- Isolate proxy-selection HTTP requests and gateway health probes in registry unit tests. Reject unmocked gateway networking and daemon launches so offline tests cannot leave a process holding the temporary source directory open on Windows.
- Keep the C sample sources and compiler flags; omit their generated EXE files. The optional live integration tests require samples built by the user and a disposable, explicitly selected IDA environment.

IDA, IDAPython, game inputs, IDBs, real tokens, machine settings and execution logs are not part of this source component. Native installation is a separate operation from installing the toolkit's skills. Installing or updating skill instructions does not update or restart an existing IDA plugin.
