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
