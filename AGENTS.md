# Repository workflow

- Keep toolkit source history in Git. Commit completed changes; use branches and tags when appropriate.
- Do not create persistent backup copies or source archives for routine edits, skill synchronization or version recovery. Installed skills are deployment copies of this repository.
- Source ZIPs are optional release artifacts, created for a requested release or release-tool verification, not routine version management.
- Installation uses temporary staging for transaction rollback and removes it on completion. Record the source commit and installed file hashes in the deployment receipt.
- This rule concerns toolkit source management. Preserve project game-input provenance, immutable originals and native-validation requirements.
