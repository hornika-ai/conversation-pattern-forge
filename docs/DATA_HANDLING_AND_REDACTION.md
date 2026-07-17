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
