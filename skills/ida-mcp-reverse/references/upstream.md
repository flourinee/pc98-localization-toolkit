# Upstream IDA-MCP

The optional [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) submodule points to [v5.2.0](https://github.com/Captain-AI-Hub/IDA-MCP/tree/c532f26f9d2fa2fc386ba0d746f73bfb5ab04c94). The shared skill works with a separately configured server. Use the matching [upstream setup instructions](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/README.md) for IDA, idalib and the optional GUI bridge.

## Connect to the intended database

1. Configure the MCP client to run `idamcp-hub stdio`. With a Git checkout, the pinned source can also be used through `uv run --project components/ida-mcp idamcp-hub stdio` from the toolkit root.
2. Inspect the advertised tools and call `list_databases`. The CLI equivalent for inspecting active instances is `idamcp-hub instances list --json`. Listing instances needs no database selection.
3. Match the project input and database paths to the requested revision. When an authorized task requires opening a database, `open_database` can attach to an existing instance or start a headless worker. Record the resulting `instance_id`.
4. Use `instance_id` explicitly for every operation on a database. Multiple live instances require a target. For the CLI, supply `--id` to the database-specific commands that accept it. Inspect the installed command help for its arguments.
5. Re-list and recheck after a disconnect or database change. Keep the initial query read-only. Record any authorized changes and preserve other users' sessions.

The upstream CLI defaults to the most recently started instance when its ID is omitted. For a read-only metadata check, use `idamcp-hub tool call get_metadata --id INSTANCE_ID --params '{}'` with a freshly listed ID. In a toolkit checkout, `python scripts/doctor.py --check-ida` lists instances and requires an explicit choice when several are live. Add `--instance-id ID --ida-input FILE` to check the file path and SHA-256.

See the [upstream API](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/API.md) and [session record](ida-session-contract.md). For an offline task, use evidence already tied to the source hash and the local address helper.
