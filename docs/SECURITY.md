# Security and conversational data safety

Private OpenAI exports, Parser packs, identity mappings, and unapproved provider captures remain physically outside the repository. There are no symlinks to those systems.

## Execution lanes

The Public Build Lane uses synthetic or explicitly approved data and is the only lane permitted in the Codex `/feedback` session, public CI, repository examples, and video.

The Private Validation Lane is opt-in, uses an external path, emits aggregate counts and pseudonymous IDs only, and runs in a separate private session. It never feeds the public demo directly.

The implemented entry boundary has been tested only with an external copy of the
public Parser V1.4 synthetic contract example. Before any input, output, or
manifest access it requires all three controls:

- `CPF_PRIVATE_VALIDATION=1`;
- `--lane private-validation`;
- `--confirm-private-validation`.

The boundary never consults `PRIVATE_PARSER_PACK_PATH`. Input and output must be
explicit absolute paths outside the repository, must be disjoint plain
directories, and must contain no symlink component. Output directories use mode
`0700`; output files use mode `0600`; files are replaced atomically and the
complete-run manifest is written last. A failed publication is removed rather
than presented as a successful run.

Run-scoped identities are HMAC-SHA-256 pseudonyms keyed by a generated secret.
This is reversible pseudonymization, not anonymization. Source IDs and the secret
remain only in the restricted external resolution file. Derived ranking
artifacts contain pseudonyms; their summary contains a keyed question hash, not
the question. The scan console is aggregate-only and excludes message text,
source IDs, mappings, questions, and absolute paths. The separately gated
inspection command intentionally reveals only the evidence messages of one
chosen candidate in the private terminal and does not confirm inspection.

## Required controls

- deny-by-default `.gitignore`;
- public dataset manifests with post-redaction hashes;
- `safe_demo_mode` enabled by default;
- provider payload approval gate;
- logs limited to pseudonymous IDs, versions, counts, statuses, and post-redaction hashes;
- `scripts/check_no_private_data.py` before commit, publication, video capture, and submission;
- public CI runs only `tests/public`.

The boundary does not create `CorpusApproval`, `FrozenEvidenceSlice`, Episodes,
Occurrences, Patterns, Assessments, Workflows, Skills, provider artifacts, or UI
state. A real private retrieval run remains subject to a separate human
authorization and separate session.

## Public synthetic review preview

The public review-preview command accepts only the pinned Parser V1.4 contract
surface under `safe_demo_mode`. Its explicit input is read-only; its explicit
output must be a new absolute plain directory outside the repository and
disjoint from the input. Symlink components, traversal, existing destinations,
and repository-internal outputs fail closed. Rendering finishes before the
single-file output is published through a temporary sibling directory.

The preview contains no message payload, source conversation identity, identity
mapping, absolute path, provider result, or standalone deterministic question
fingerprint. The question is displayed only in the Markdown renderer. Previewing
does not record human inspection, mutate a review ledger, approve a corpus, or
write to Parser or Obsidian. This public command is not authorized for a private
pack and does not replace the separately gated Private Validation Lane.

## Incident response

If private data is staged or committed:

1. stop immediately and do not push;
2. remove it from Git tracking without treating deletion from the working tree as sufficient;
3. audit the complete repository history;
4. rewrite history or recreate the repository if the data entered history;
5. rotate any exposed secret immediately;
6. rerun the full anti-leak scanner and security tests;
7. resume only after human review confirms the incident is contained.

Before `/feedback`, inspect the transcript and tool outputs for names, paths, secrets, excerpts, identifiers, and private pack content. Submit the session only if the Public Build Lane remained clean.
