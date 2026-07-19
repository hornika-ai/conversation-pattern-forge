# Data handling and redaction

The project promises minimization, pseudonymization, redaction, private/public separation, human approval, and anti-leak controls. It does not promise absolute anonymization.

Real data follows this sequence:

```text
private source → minimization → pseudonymization → identifier removal
→ sensitive path and URL removal → excerpt reduction → automated check
→ human review → explicit approval → optional approved_public copy
```

Approvals are separate:

- `approved_for_local_analysis`;
- `approved_for_model_processing`;
- `approved_for_public_demo`;
- `approved_for_repository`.

Approval for analysis never implies permission to publish. Public hashes are computed only after redaction. The identity mapping remains external and private.

## Entry-boundary storage contract

The private-validation entry boundary has been validated only with an external
copy of public synthetic contract data. It creates no repository artifact. A
future authorized run separates its explicit external output into:

- `derived/`: top-10 scores, inspectable reasons, pseudonymous evidence
  references, hashes, and an `inspection_required` state;
- `secrets/`: the restrictive reversible identity-resolution mapping and run
  secret;
- `state/`: the complete-run manifest and integrity information.

The raw question is used in memory for ranking and is retained only as a keyed
hash in the run metadata. Message content is not copied into the ranking store.
Only a second triple-gated command may resolve the evidence of one chosen
candidate, and it does not mutate inspection state or infer approval. Removing
the external mapping prevents resolution but does not turn the pseudonyms into
an anonymization guarantee.

A separate triple-gated review projection may consume the same verified run.
It compares the renderer-only display question with the existing run-scoped HMAC
binding, then uses the restricted mapping only in memory to resolve official
Parser note locations for the ranked candidates. The output is a new external
`0700` directory containing one `0600` Markdown file. It does not copy the
mapping, source IDs, message content, run secret, keyed question digest, or
absolute paths, and it creates no review event or approval state. The ranking
artifact remains authoritative; projection never performs a second scan.

The five declared files under `derived/`, `secrets/`, and `state/` remain the
strict canonical-run contract. Ambient undeclared regular files do not enter
semantic validation, ranking identity, hashes, or Markdown output and are not
opened. They contribute only the aggregate counters
`ignored_regular_artifact_count`, `macos_metadata_count`,
`hidden_regular_count`, and `undeclared_regular_count`. Required artifacts and
directories retain strict type, permission, hash, and integrity checks.
Unexpected directories, symlinks, special entries, contractual collisions, and
exact CPF atomic-publication residue names remain fail-closed. This boundary
does not claim that the complete external run directory is pristine.

## Reviewed-Core materialization

The private reviewed-Core contract creates a separate external review store;
it never mutates the canonical ranking run. Before approval, that store contains
only a session bound to the ranking hashes and an append-only ledger using
`pcandidate-*` identities. It does not copy the question commitment, source
mapping, source IDs, or message content.

After explicit `inspect → classify → select` events and a separate
`approved_for_local_analysis` decision, the bridge may read the restricted
mapping in memory and materialize only the selected conversations. The frozen
records contain run-keyed `pconv-*`, `pmsg-*`, and domain-separated `pnode-*`
identities plus the minimum normalized text/role/order surface needed by Episode
extraction. Assets, raw metadata, non-text payloads, titles, and all unselected
conversations remain outside the reviewed-Core store. This is reversible
pseudonymization via the original restricted mapping, not anonymization.
