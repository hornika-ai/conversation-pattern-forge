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

## Canonical private-ranking review projection

The private review-preview boundary projects one already verified ranking and
never rescans the pack. It repeats all three private-validation opt-ins before
path access. Input pack, completed run, and new output must be absolute external
plain directories, mutually distinct and non-overlapping, with no symlink
component. Publication is atomic and closed to one `0600` Markdown file inside a
new `0700` directory.

The display question is accepted by the renderer only after its run-scoped HMAC
matches the keyed question binding in the verified run. The keyed digest itself
is not rendered. The restricted mapping is used only after verification to bind
ranked pseudonyms to the official Parser note locator; it is never copied or
printed. The preview and console contain no mapping, source identity, message
payload, absolute path, secret, provider result, or standalone deterministic
question fingerprint.

Projection preserves the exact published pseudonymous ranking and starts no
review ledger. It cannot confirm inspection, classify, select, reject, approve,
freeze, or promote a candidate. The implementation has been exercised only on
external copies of the public synthetic contract fixture; real use still
requires a separately authorized Private Validation Lane session.

Run verification treats the five declared ranking artifacts as the complete
semantic contract: their exact paths, types, permissions, hashes, manifest HMAC,
identities, ordering, evidence relations, and review state remain fail-closed.
The run root and the declared `derived/`, `secrets/`, and `state/` directories
must also remain private plain directories. Other regular files are never opened
or parsed; a metadata-only `lstat` inventory classifies them into safe aggregate
counts for macOS metadata, other hidden files, and other undeclared regular
files. Their names, paths, and contents are not reported.

This tolerance does not extend to symlinks, special files, unexpected
directories, collisions with contractual paths, or narrowly recognized
leftovers from CPF's own atomic writer. Those entries remain blocking even when
named `.DS_Store`. CPF therefore guarantees strict contractual-run integrity,
not that the surrounding raw directory is byte-identical or pristine.

## Pseudonymous reviewed-Core boundary

The reviewed-Core boundary consumes the verified private ranking without any
question compilation, indexing, scoring, or second scan. Triple opt-in and
`safe_demo_mode` are checked before path access. Its separate external review
store contains only pseudonymous candidate events and lineage hashes until a
human explicitly selects a candidate and grants local-analysis permission.

The original restricted mapping is then read only in memory to materialize the
selected conversations. Conversation, message, evidence, and non-message branch
references use run-keyed pseudonyms; source and corpus identities are never
copied to the review/Core store. Message text exists only in the restricted
`0600` frozen slice because local Episode extraction requires it. Non-selected
messages, assets, opaque metadata, titles, mapping rows, and the secret are not
materialized. Console reports remain aggregate-only.

This boundary uses a selection-set approval because the canonical private
ranking does not publish CandidateClusters. It does not weaken or reinterpret
the cluster-based public `CorpusApproval`. The resulting lineage ends at
`ComparableOccurrence`; later Core, provider, promotion, and Obsidian surfaces
remain unavailable. Only public synthetic fixtures have exercised this code.

## Public corpus-wide analysis boundary

The corpus-wide runner accepts only the repository's supported synthetic
Parser-shaped contract under `safe_demo_mode`. Its explicit
`CorpusAnalysisApproval` grants local deterministic analysis of all
conversations and keeps model-processing, public-demo, and repository
permissions false. Diagnostic candidate rank and clusters do not reduce the
approved evidence scope.

The runner reads no private pack and invokes no provider. It keeps the complete
pipeline in memory and atomically publishes only its closed 13-file layout to a
new absolute directory outside the repository. Symlinked paths, existing
destinations, internal outputs, unsupported lanes/formats, and missing local
approval fail closed. WorkflowCandidates are configured proposals only; they
are neither reviewed nor approved and cannot produce skills or external writes.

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
