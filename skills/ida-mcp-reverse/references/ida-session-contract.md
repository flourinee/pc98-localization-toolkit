# IDA-MCP session contract

Record a session as structured JSON or a table with:

- IDA-MCP server/tool identifiers and successful read-only probe;
- gateway URL, direct instance URL/port, PID, plugin version, observed tool schemas, and unsafe-tool availability;
- instance readiness and effective health state at the successful probe;
- IDB path, input path, input SHA-256, loader, processor, bitness, image base, and IDA version;
- the convention used for every cited address: IDA linear, runtime `segment:offset`, physical linear, or file offset;
- segment/file mappings and relocation assumptions;
- packed-layer snapshots, written memory ranges, entry/exit transfer, and candidate OEP;
- breakpoints/observations with register and segment-register state;
- authorized IDB mutations: timestamp, address, previous value/name/type, new value/name/type, and evidence;
- unresolved hypotheses and the next falsifying test.

Before continuing a saved analysis, hash the input again and prove that the open IDB corresponds to that revision. Do not silently carry symbol names or addresses across a changed dump.

Ports and the gateway-wide selection are not durable database identities. Re-list instances and verify the input/IDB paths before replaying saved calls. Record unavailable metadata as unknown, not as zero or an inferred value. The standalone `get_metadata` hash can be null for unavailable input files or files larger than 32 MiB; compute SHA-256 from the intended file separately when needed.

## MCP capability inventory

Classify discovered operations by capability rather than hard-coded name:

```text
database metadata | bytes/data | functions | disassembly | decompilation
xrefs/call graph | symbols/types | search | debugger | IDB mutation
```

For each capability, record one successful minimal query or the exact failure. Prefer read-only operations until the user authorizes IDB changes.

## Address mapping file

`pc98_address.py file-from-map` accepts:

```json
{
  "segments": [
    {
      "name": "CODE",
      "runtime_segment": "0x2000",
      "runtime_offset": "0x0000",
      "file_offset": "0x0200",
      "size": "0x6000"
    }
  ]
}
```

The mapping must come from loader evidence. DOS `MZ` relocations, overlays, and unpacked buffers can make a naïve header-based conversion wrong.
