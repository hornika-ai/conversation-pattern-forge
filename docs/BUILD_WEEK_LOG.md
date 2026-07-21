# Build Week log

## 2026-07-16 — Scaffold

- Created the autonomous repository structure after explicit authorization.
- Added versioned contracts, configuration, static reference profiles, synthetic fixtures, public/private test separation, security scanner, CI policy, and implementation handoff.
- Did not read a private Parser pack, call OpenAI, create a real replay, select personal conversations, publish a repository, choose a license, or submit to Devpost.

Future entries must record user decisions, Codex contributions, real functionality completed, test evidence, fallbacks activated, and any verified GPT-5.6 use.

## 2026-07-16 — Deterministic Corpus Atlas slice

- Implemented canonical contracts and round-trip serialization for `DiscoveryRequest`, `ScanSpec`, and `ScanRun`.
- Implemented an offline reproducible lexical index, guided user-intent and work-signal extraction, `unmapped`, deterministic candidate scores, inspectable reasons/evidence references, and explicit tie-breakers on five synthetic conversations.
- Proved in public tests that assistant-only evidence and isolated keywords cannot establish human intent or a workflow signal.
- Implemented an exploratory `CandidateCluster` (`pattern_claimed: false`), complete drill-down state, four separate `CorpusApproval` permissions, and candidate → cluster → approval lineage.
- Produced and checked in a reproducible five-record synthetic `FrozenEvidenceSlice` with post-fixture hashes and explicit synthetic provenance.
- Added dependency-free representative validation for every project-owned JSON Schema; later-component objects are contract examples only, not implemented results.
- Verified 42 public tests and the anti-leak scanner after implementation. No private pack, personal conversation, identity mapping, secret, live provider, replay, network call, external-system write, commit, push, publication, or submission was used.
- Active model was exposed to the thread only as GPT-5; GPT-5.6 Sol and the reasoning level could not be verified or selected from the available interface, so no GPT-5.6 claim is made.

## 2026-07-16 — Message-bounded Episodes and ComparableOccurrences

- Created checkpoint commit `551ce4c` for the verified deterministic Corpus Atlas milestone after explicit human authorization; the concurrently created `.obsidian/` folder was preserved but excluded.
- Implemented deterministic `Episode` extraction from the checked-in `FrozenEvidenceSlice`, with resolvable message bounds, explicit start/end reasons, configuration version, and input hashes.
- A new explicit user intent closes the preceding episode; context-only or assistant-only evidence does not fabricate an episode.
- Implemented `ComparableOccurrence` normalization independently of any pattern, retaining normalized work gestures, structural counts, observed evidence flags, and episode lineage without a `pattern_id`.
- Produced four episodes and four occurrences from the five approved synthetic conversations. `syn-conv-004` remains an inspectable context-only neighbor because it contains no explicit user intent.
- Added deterministic checked-in artifacts and manifest hashes for episodes, occurrences, and the Core milestone summary.
- Verified 48 public tests after implementation. No private source, provider, API, external write, pattern detection, or later-stage component was used.

## 2026-07-16 — Python 3.12 project environment

- Created the ignored local `.venv` with Python 3.12.4 and installed only the already authorized editable `.[dev]` dependency set.
- Verified direct installed versions: conversation-pattern-forge 0.2.0, pydantic 2.13.4, rapidfuzz 3.14.5, scikit-learn 1.9.0, streamlit 1.59.2, pytest 8.4.2, and pip 24.0.
- `pip check` reported no broken requirements. The `live` extra and OpenAI SDK were not installed.
- Corrected the anti-leak scanner so its symlink pass honors Git exclusions, matching its documented tracked/staged/unignored scope; non-ignored symlinks remain forbidden and covered by tests.
- Revalidated the Public Build Lane under `.venv`: 49 public tests passed, 163 repository files passed the anti-leak scanner, and deterministic Core fixture hashes remained unchanged.

## 2026-07-16 — Deterministic RecurringPattern detection

- Implemented versioned, offline `RecurringPattern` detection over checked-in pattern-independent `ComparableOccurrence` objects.
- Added a lightweight TF-IDF representation with scikit-learn 1.9.0, explicit feature weights, a required shared guided gesture, workflow eligibility gates, the `0.72` policy threshold, minimum shared dimensions, distinct-conversation enforcement, and deterministic ordering.
- Preserved all pairwise component scores, shared dimensions, qualification decisions, exclusion reasons, weights, thresholds, versions, and tie-breakers in inspectable public artifacts.
- The synthetic detector compares three eligible workflow occurrences, excludes the `unmapped` non-workflow neighbor explicitly, and emits one pattern supported by `syn-conv-001` and `syn-conv-003` at score `0.798439`.
- Added negative tests for same-conversation pseudo-recurrence, shared structure without a shared guided gesture, a stricter threshold, input order changes, and ineligible occurrences.
- Revalidated under Python 3.12: 57 public tests passed, 163 repository files passed the anti-leak scanner, all three milestone fixture checks reproduced their expected hashes, and `pip check` reported no broken requirements.
- Stopped before `PatternAssessment`; no LLM, provider, workflow, skill, promotion, or UI behavior was implemented.

## 2026-07-16 — Deterministic synthetic PatternAssessment proposals

- Implemented Pydantic-validated `VersionedPatternAssessment` proposals derived only from versioned patterns and normalized synthetic occurrences.
- Added versioned offline rules for the primary route and facets. The current pattern routes to `workflow` because two distinct conversations retain workflow signals and share `draft_instruction`; no descriptive facet is invented without matching evidence.
- Recorded rule checks, supporting occurrence IDs, an input hash, deterministic rationale, three uncertainty statements, `model: null`, and `provider_call_performed: false`.
- Kept every assessment at `status: proposed`; no ReviewDecision, approval, WorkflowCandidate, provider call, or model output was created.
- Added negative tests for insufficient shared gestures, false model claims, invalid support cardinality/duplicates, mapping-order changes, tampered pattern hashes, and accidental workflow implementation.
- Revalidated under Python 3.12: 65 public tests passed and the assessment artifacts reproduced exactly from the synthetic fixtures.

## 2026-07-17 — Question-driven Parser-shaped public vertical slice

- Added an explicit record-level **Parser-shaped public contract** and a four-conversation/eight-message synthetic pack. The repository still lacks sufficient authoritative information to claim exact Parser V5 compatibility.
- Implemented a read-only, fail-closed public adapter that verifies required files, manifest hashes/counts, line-level JSON records, unique IDs, message-to-conversation relations, roles, and contiguous ordering. The private adapter remains closed.
- Introduced source-neutral corpus objects without forcing synthetic provenance, while preserving the historical synthetic milestone APIs and outputs.
- Compiled the human `DiscoveryRequest` question into deterministic `ScanSpec` query terms. Question relevance now changes candidate ordering and is reported separately from workflow-signal reasons.
- Scanned all four fixture conversations, retained assistant-only/theme-neighbor and `unmapped` negatives, derived content/spec/version-based candidate and cluster IDs/hashes, and grouped candidates only by observed signal state with `pattern_claimed: false`.
- Added exact `evidence://conversation/message` resolution and initialized every drill-down at `inspection_required`, with no inspected or selected candidate.
- Added a `public-fixture` command that requires an external, non-symlink output directory. Private lanes fail before input access; no approval, FrozenEvidenceSlice, Core, pattern, workflow, skill, provider, UI, or promotion artifact is emitted.
- Verified 89 public tests and the anti-leak scanner after implementation. No private pack, personal content, identity map, secret, provider, API, network call, external-system write, WorkflowCandidate branch, stage, commit, push, or publication was used.
- Readiness remains **PRIVATE TEST NOT READY** pending exact V5 contract alignment, private pseudonym handling, deny-by-default approval, and parameterized Core execution through a pattern.

## 2026-07-17 — Parser pack V1.4 public normalization slice

- Imported a byte-identical, self-contained snapshot of the public Parsing
  contract `openai-obsidian-pack-v1.4` from upstream commit
  `2c02382802d093a174735e164a26d54f1f282ff5`. The original contract-manifest
  SHA-256 is
  `0a34477cb5378fe606a412966c6eae9f65ddf59053f191387e01eb9735ec78e2`;
  every declared bundle hash is verified offline.
- Implemented a separate read-only, fail-closed V1.4 reader. It validates the
  complete `90_Evidence` layout, closed record envelopes, open evidence zones,
  duplicate/orphan identities, branch relations, conversation/message/asset
  counts, symlinks, and concurrent mutation. It does not open `20_Files`.
- Implemented `ParserPackV14Normalizer` with deterministic corpus IDs, canonical
  conversation/message ordering, all branch messages, nullable `message_id`
  fallback to `node_id`, open/null roles and content types, empty text, opaque
  non-text/metadata evidence, and structured asset observations.
- Made the identity boundary explicit: source identities are internal, corpus
  IDs are not described as pseudonyms, evidence refs resolve normalized messages,
  and real pseudonymization remains unimplemented.
- Extended the public question-driven runner with explicit format
  `openai-obsidian-pack-v1.4`. It emits only the existing eight Atlas artifacts,
  with every drill-down at `inspection_required` and no automatically inspected
  or selected candidate.
- Verified 109 public tests, including deterministic question-sensitive ranking,
  record/order/mutation failures, branches, open fields, evidence resolution,
  source-identity suppression, and the legacy Parser-shaped regression suite.
  The anti-leak scanner inspected 263 repository files successfully and
  `git diff --check` passed.
- No private pack, personal export/content, private path, provider, API, secret,
  live dependency, Parsing worktree file, or asset payload was read. No stage,
  commit, push, external-system write, approval, Core, pattern, workflow, skill,
  provider result, or UI artifact was created. **PRIVATE RETRIEVAL VALIDATION has
  not been executed.**

## 2026-07-17 — Private validation entry boundary on public fixture

- Added a triple opt-in boundary for a future private-validation scan. The
  environment opt-in, explicit lane, and confirmation flag are verified before
  any input path, output path, or manifest access; no implicit private-pack
  environment path is consulted.
- Added external-only path guards, read-only source inventory checks, concurrent
  mutation detection, restrictive output permissions, atomic file writes, and a
  complete-run manifest published last with cleanup on failure.
- Implemented run-scoped HMAC-SHA-256 pseudonymization. The generated secret and
  reversible source mapping remain only in the restricted external `secrets/`
  zone; derived candidates, evidence references, summaries, and console output
  contain no source IDs or raw question.
- Reused the V1.4 reader/normalizer and question-driven Atlas to emit at most ten
  ranked candidates plus an `inspection_required` state. No candidate is
  automatically inspected or selected.
- Added a separately triple-gated resolver that verifies the pack fingerprint,
  artifact hashes, mapping integrity, and exact evidence cardinality before
  revealing only one explicit synthetic candidate. Resolution does not mutate
  inspection state and does not create approval.
- Public tests use only external copies of the checked-in upstream synthetic
  example. They cover missing gates before path access, unsafe paths and
  symlinks, source immutability, collisions, source-ID confinement, deterministic
  ranking under a fixed synthetic secret, alpha/beta ranking reversal, bounded
  evidence resolution, permissions, atomic cleanup, and artifact tampering.
- Revalidated 127 public tests, including 18 boundary-specific tests; the
  anti-leak scanner inspected 266 repository files successfully and
  `git diff --check` passed.
- No private pack, personal content, private path, real secret, provider, API,
  network call, asset payload, approval, Core, pattern, workflow, skill, UI,
  stage, commit, or push was used. **PRIVATE RETRIEVAL VALIDATION remains
  unexecuted.**

## 2026-07-17 — Parser V1.4 public contract V1.0.1 import

- Replaced the rejected local compatibility patch with a byte-identical import
  of the public Parser contract bundle V1.0.1 from committed upstream source
  `13d8d6535edd7e027a3f08fdfc7ceef83d0eeb8d`.
- Pinned the upstream-generated manifest SHA-256
  `ef09538ee06bcae01ec00f6c26047c11ec032c0f24b10e33e42ec85f0fefdeab`
  and verified every declared file hash. The bundle includes the official
  synthetic `00_Home.md` and two generated conversation notes.
- Retained `00_Home.md` only as an optional plain navigation file. Adjacent
  unknown names, directories, and symlinks remain fail-closed; changing its
  bytes leaves evidence fingerprints and all derived Atlas hashes unchanged.
- Added a path-exact Git whitespace attribute for the two byte-identical
  generated conversation notes and tests proving that code and test files do
  not inherit the exception.
- The historical compatibility question for Parser packs lacking
  `payload_dispositions.jsonl` remains a separate decision; no policy or reader
  change for that file was made in this import.
- Revalidated 131 public tests, including 23 targeted contract/reader/slice
  tests; the anti-leak scanner inspected 270 repository files, the independent
  74-file manifest check passed, and `git diff --check` was clean. No private
  pack, personal content, provider, network call, Parser worktree write, stage,
  commit, or push was used.

## 2026-07-17 — Parser V1.4 producer provenance repin

- Re-pinned the active Parser producer provenance from the bundle-publication
  commit to its clean-checkout reproducibility closure at
  `68643fa74a0e824658db66170441ee5be6f3e24f`.
- Verified locally that the new commit directly descends from
  `13d8d6535edd7e027a3f08fdfc7ceef83d0eeb8d`, changes no file in the public
  contract bundle, and produces a bundle byte-identical to the existing CPF
  snapshot.
- The contract remains `openai-obsidian-pack-v1.4`, bundle version `1.0.1`, with
  unchanged manifest SHA-256
  `ef09538ee06bcae01ec00f6c26047c11ec032c0f24b10e33e42ec85f0fefdeab`.
  No snapshot, layout, schema, required-file, `payload_dispositions.jsonl`, or
  private-validation behavior changed.
- Revalidated 131 public tests and 17 targeted reader/snapshot/provenance tests;
  the anti-leak scanner inspected 270 files, all 73 declared hashes remained
  valid across the 74-file snapshot, and `git diff --check` passed.

## 2026-07-17 — Parser V1.4 conversation-scoped message identity

- Re-pinned the public Parser contract authority to
  `427e172a98d97bbb6670e31f0f36c6db123d0ba0` and imported its updated public
  invariant plus manifest hash. The source contract now identifies non-null
  messages by `(conversation_id, message_id)` and nullable messages by the
  `(conversation_id, node_id)` fallback.
- Updated the CPF V1.4 reader and normalizer to allow message and node ID reuse
  across conversations while rejecting duplicates of either scoped identity.
  Asset links now resolve by their conversation/message pair, so a matching ID
  in a different conversation cannot satisfy a relation.
- Added synthetic-only reader coverage for accepted cross-conversation reuse,
  scoped duplicate rejection, null-message fallback identities, valid scoped
  dependent relations, and invalid cross-conversation dependent references.
- No private pack, private path, personal content, provider, API, network call,
  external write, or private validation scan was accessed or run.

## 2026-07-18 — Opaque Parser branch references

- Corrected the CPF-only assumption that Parser `parent_id` and `child_ids`
  must resolve to emitted `messages.jsonl` rows. Reader version
  `parser-pack-v14-reader/1.2.0` now preserves source mapping-node references
  without claiming whether an unseen target is structural or absent.
- Normalizer version `parser-pack-v14-normalizer/1.2.0` keeps existing
  CorpusMessage IDs for emitted targets and derives deterministic,
  conversation-scoped `corpus-mapping-node-ref-*` IDs for all other targets.
  It does not drop or rewrite topology, create phantom messages, expose source
  node IDs, or make opaque targets resolvable as message evidence.
- Added synthetic coverage for parent, child, mixed-chain, same-target,
  cross-conversation scoping, non-collision, source-ID suppression, and
  deterministic double normalization and scan output.
- Verified 42 targeted public tests and 137 complete public tests. The anti-leak
  scanner inspected 270 repository files successfully.
- Parser authority `427e172a98d97bbb6670e31f0f36c6db123d0ba0`, pack schema
  `openai-obsidian-pack-v1.4`, contract bundle `1.0.1`, and manifest SHA-256
  `940320191c48883dd4b167f0b33ff8541fd0fcd71258312b74aad4075804681c`
  remain unchanged. No private input, provider, network call, repository stage,
  commit, or push was used.

## 2026-07-18 — Synthetic Obsidian candidate review loop

- Re-reviewed and adopted a five-file public draft left by an interrupted
  duplicate task in the shared checkout, then continued only in this Public
  Build Lane. The mixed provenance was kept explicit; no pre-existing hunk was
  silently attributed to this task.
- Added deterministic `ReviewSession`, hash-chained append-only
  `CandidateReviewEvent`, and replayed effective states for discovered,
  inspected, classified, selected, and rejected candidates. Inspection,
  classification, and selection remain separate human actions. Optional
  human-authored rationales are bounded to 500 characters, included in event
  hashes, never inferred, and retained with every historical event.
- Added the closed-vocabulary `reopen` correction: only selected or rejected
  candidates may reopen to classified, retaining inspection and classification
  while clearing the effective decision. A later selection or rejection is a
  new append-only event and produces a new ledger hash.
- Added a fail-closed `ParserConversationNoteLocator` and transcript-free
  Obsidian Markdown projection. The V1.4 contract has no published
  `conversation_id → relative_note_path` relation, so the public proof injects
  an explicit relation for the official synthetic notes and never infers a
  filename or scans note frontmatter.
- Added a separate selected-candidate bridge to the existing deny-by-default
  `CorpusApproval` and synthetic `FrozenEvidenceSlice` boundary. An immutable
  `ReviewApprovalReceipt` explicitly binds each approval to its exact review
  session and ledger hash; later corrections leave prior approvals, receipts,
  and frozen slices unchanged. A lineage guard rejects direct
  selected-conversation input to `WorkflowCandidate`; episodes, occurrences,
  recurring patterns, and assessment remain mandatory.
- Separated audit identity from the human display context: `ReviewSession`
  serializes the DiscoveryRequest identity but neither the raw question nor a
  standalone deterministic question fingerprint. The synthetic display
  question or label is accepted only by the escaped in-memory Markdown renderer.
  `pending` Obsidian edits are not yet synchronized;
  `recorded` means a validated event is present in the ledger.
- Verified 14 targeted review-loop tests and 151 complete public tests. The
  anti-leak scanner inspected 276 repository files successfully; `pip check`
  reported no broken requirements and `git diff --check` passed.
- No private pack, private output, real title, real judgment, identity mapping,
  vault access/write, Parser edit, provider, API, network call, stage, commit, or
  push was used.

## 2026-07-18 — Parser V1.4 producer-owned note locator

- Imported the byte-identical public Parser contract bundle `1.0.2` from commit
  `21605d162220d4658b23de30077d52cd79237ffb`, pinned manifest SHA-256
  `94e535b7a6255e531a2cde34bb42eb7c544efa6d0a4e404bbd815525016192bc`.
- Reader `parser-pack-v14-reader/1.3.0` validates the closed
  `pack_manifest.navigation.conversation_note_locator` descriptor and official
  `40_Views/conversation_note_locators.jsonl` relation. Emitted relations must
  exactly cover conversations with unique controlled paths and plain targets;
  `not_emitted` is explicit and fails closed at note resolution.
- Removed the public review test's injected mapping. Candidate links now resolve
  through the reader's producer-owned relation and normalized internal source
  identity without serializing the source conversation ID or full mapping.
- Projection `obsidian-candidate-review/1.1.0` percent-encodes link destinations
  at the final Markdown boundary, preserving producer-valid `[ ] | # ^`
  filename characters in the filesystem contract while preventing renderer
  injection. No note content is opened or copied.
- Verified 75 targeted reader/snapshot/vertical/review/privacy tests and 174
  complete public tests. The anti-leak scanner inspected 278 repository files;
  `pip check` and `git diff --check` passed.
- No private pack, private output, real identity, Parser or vault write,
  provider, network call, stage, commit, or push was used. Obsidian path-base
  selection, writing, and synchronization remain unimplemented.

## 2026-07-18 — Deterministic synthetic review preview

- Added a bounded public command that composes the pinned Parser V1.4 reader,
  normalizer, canonical question-driven Atlas, producer-owned note locator,
  empty `ReviewSession` ledger, and Markdown projection. It does not duplicate
  the ranking or locator algorithms.
- The command accepts one explicit absolute synthetic pack path, exact display
  question, `top-k` from 1 through 10, and a new external output directory. It
  atomically publishes the closed one-file layout
  `candidate-review-preview.md` and refuses repository-internal, overlapping,
  traversing, symlinked, or existing destinations.
- Projection `obsidian-candidate-review/1.2.0` now displays deterministic rank,
  score, scoring reasons, evidence-reference count, controlled Parser-note link,
  and initial `inspection_required` status without copying message payloads or
  source identities.
- Preview generation creates no review event and leaves every candidate
  `discovered`, uninspected, unclassified, unselected, and unapproved. It emits
  no approval, frozen slice, Core, workflow, skill, provider, UI, or promotion
  artifact and performs no Parser or Obsidian write.
- Seven command-specific public tests and 181 complete public tests passed. The
  anti-leak scanner inspected 280 repository files. Two independent synthetic
  runs produced byte-identical Markdown with SHA-256
  `3a5b7d1475811ee63df68e14f6b83677d30b23de1ba1089dfc4741b4149f73f7`.
- No private pack, private output, real question, identity mapping, provider,
  network call, stage, commit, or push was used. Real Obsidian path-base
  selection, writing, synchronization, and private execution remain
  unimplemented and unauthorized in the Public Build Lane.

## 2026-07-19 — Canonical private ranking to review-preview handoff

- Reproduced on an external copy of the public Parser V1.4 synthetic fixture
  that `source_class` is the first intentional divergence between synthetic and
  private-validation `ScanSpec` hashes and candidate identities. Conversation
  order, scores, reasons, and evidence references remained equal; provenance was
  not removed from any hash.
- Added a triple-gated, calculation-free projection of one existing verified
  private-validation run. It preserves the published pseudonymous candidate IDs,
  order, scores, reasons, evidence references, versions, and
  `inspection_required` state instead of recompiling or rescoring the question.
- Bound renderer-only display text to the existing ranking with the run-scoped
  HMAC question commitment before pack access. The verified restricted mapping
  is used only in memory to resolve ranked candidates through the official
  Parser note locator and is never copied into the preview or console.
- Added external three-path guards, verified immutable run artifacts and a
  semantic pack-fingerprint recheck, atomic one-file publication, `0700`/`0600`
  permissions, and state-neutral results with zero review events, no confirmed
  inspection, no selection, no approval, and no provider call.
- Refactored the Markdown layer to accept an already-ranked projection while
  preserving the existing public synthetic preview behavior and deterministic
  output.
- Verified 91 targeted reader/boundary/review/preview tests and 194 complete
  public tests. The anti-leak scanner inspected 282 repository files;
  `pip check` and `git diff --check` passed.
- No private pack, private run, real question, source identity, mapping, message
  payload, Parser or Obsidian write, provider, network call, private test, stage,
  commit, or push was used. Real private retrieval and review remain unexecuted
  and require a fresh separately authorized Private Validation Lane session.

## 2026-07-19 — Contractual run validation separated from filesystem hygiene

- Replaced raw run-directory equality with a metadata-only `lstat` inventory.
  The five declared ranking artifacts, three expected directories, and run root
  retain strict type, permission, hash, manifest-HMAC, identity, ranking-order,
  evidence, and state validation.
- Tolerated only undeclared regular files outside contractual paths without
  opening or parsing them. Preview and inspection reports expose four aggregate
  counts for ignored, macOS metadata, hidden, and other undeclared regular files;
  no ambient filename, path, or content is reported.
- Kept unexpected directories, symlinks, special files, contractual collisions,
  and exact `.<artifact>.tmp-<16 lowercase hex>` residues from the committed
  atomic writer fail-closed. `.DS_Store` is tolerated only as a regular file.
- Proved on public synthetic inputs that ambient regular files leave the run
  unchanged and produce byte-identical previews, while missing, replaced,
  hash-divergent, HMAC-invalid, reordered, identity-incoherent, and
  evidence-incoherent contractual content still blocks.
- Verified 17 new hygiene regressions, 48 focused boundary/preview tests, and
  211 complete public tests. The anti-leak scanner inspected 283 repository
  files; `pip check` and `git diff --check` passed.
- No private pack, run, question, candidate, identity, mapping, message, path,
  Parser or Obsidian access, provider, network call, stage, commit, or push was
  used. No artifact schema, contract bundle, component version, scoring, review,
  Core, Workflow, or Skill behavior changed.

## 2026-07-19 — Public reviewed Core slice

- Added one resumable public/synthetic entrypoint with bounded `prepare`,
  `record-event`, and `continue` commands. It performs the committed Parser V1.4
  reader/normalizer and question-driven Atlas once, persists a closed external
  review run, and infers no human action.
- `record-event` reloads and verifies the scan, session, ledger, candidates,
  clusters, locator links, and artifact hashes before appending exactly one
  event through the existing hash-chained `CandidateReviewLedger`. It creates no
  implicit approval.
- `continue` requires an effective selected state and a separate explicit
  local-analysis approval, revalidates the same synthetic pack against the
  prepared scan, and creates `ReviewApprovalReceipt`, `CorpusApproval`, and the
  current-run `FrozenEvidenceSlice` through the existing review bridge.
- Reconciled Episode extraction with current normalized `CorpusMessage` records.
  Generic messages no longer require historical `fixture_version`,
  `message_ref`, or `text` fields; episode bounds use resolvable `evidence://`
  references. The historical frozen-slice fixture remains a green compatibility
  regression.
- Passed the FrozenEvidenceSlice directly to Episode extraction and then to
  ComparableOccurrence normalization. The new orchestration has no read path to
  checked-in frozen, episode, occurrence, recurring-pattern, or assessment
  replay fixtures and no path to Pattern, Assessment, Workflow, Skill, provider,
  or promotion output.
- Verified 27 focused reviewed-Core/Episode/review tests and 221 complete public
  tests before documentation. Final scanner and complete-suite counts are
  recorded by the validation report for this uncommitted review unit.

## 2026-07-19 — Canonical private ranking to pseudonymous reviewed Core

- Added a triple-gated, resumable `private_reviewed_core` boundary that consumes
  the completed canonical private ranking without compiling the question,
  rebuilding an index, rescoring, or invoking a second scan.
- Added an immutable private review session bound to the ranking manifest,
  candidate artifact, pack fingerprint, and exact ordered `pcandidate-*` IDs.
  The existing hash-chained action vocabulary and transition rules are reused;
  no inspection, classification, selection, or approval is inferred.
- Added `ReviewedSelectionApproval` and a receipt that bind the exact ranking,
  session, ledger, selected pseudonyms, and local-analysis permission. No
  CandidateCluster is fabricated and the public cluster-based `CorpusApproval`
  remains unchanged.
- Materialized only selected conversations into one restricted
  `FrozenEvidenceSlice`, translating conversation, message, evidence, and
  non-message branch references to run-keyed `pconv-*`, `pmsg-*`, and `pnode-*`
  identities. The source mapping and secret remain only in the canonical run's
  restricted store; unselected conversations, assets, raw metadata, and
  non-text payloads are not copied.
- Passed the current-run slice directly to Episode extraction and
  ComparableOccurrence normalization, with a closed external `0700`/`0600`
  review store and no output beyond ComparableOccurrence.
- Verified 15 new boundary tests, 73 focused boundary/review/Core tests, and 236
  complete public tests. The anti-leak scanner inspected 287 repository files;
  `pip check` and `git diff --check` passed during the implementation gates.
- Used only external copies of the public synthetic Parser fixture and a fixed
  synthetic test secret. No private pack, real question, identity, mapping,
  provider, network call, Parser or Obsidian write, stage, commit, or push was
  used. A real invocation remains separately authorized Private Validation Lane
  work and has not been executed.

## 2026-07-19 — Corpus-wide pattern discovery to proposed workflows

- Added a question-free public runner over a validated synthetic `CorpusPack`.
  Its `ScanSpec` explicitly records `discovery_mode=corpus_wide`,
  `question_required=false`, and no question terms. Atlas candidates and
  `pattern_claimed: false` clusters are diagnostics only and never filter the
  approved evidence scope.
- Added `CorpusAnalysisApproval`, distinct from candidate selection and
  `CorpusApproval`, with explicit `all_conversations` scope, exact pack/content
  lineage, canonical self-excluding hash, local-analysis permission, and all
  model/public/repository permissions denied.
- Froze every normalized conversation in deterministic order and passed the
  current in-memory slice directly through Episodes, ComparableOccurrences,
  RecurringPatterns, and PatternAssessments without reading checked-in
  downstream milestone artifacts.
- Added deterministic proposal-only WorkflowCandidate derivation with exact
  assessment → pattern → occurrence lineage. Every supporting occurrence must
  resolve, carry a workflow signal, and share the exact gestures declared by
  the assessment. Missing templates fail closed. The sole current
  `draft_instruction` step is explicitly marked as coming from a configured
  gesture template and retains all supporting occurrence IDs.
- Added a compact public Parser-shaped fixture that naturally yields three
  approved conversations, two Episodes/Occurrences, one RecurringPattern, one
  workflow-routed assessment, and one proposed WorkflowCandidate. The CLI
  publishes exactly 13 deterministic files atomically to a new external
  directory and performs no provider or external-system write.
- Verified 30 targeted approval/pipeline/workflow/schema tests and 253 complete
  public tests. The anti-leak scanner inspected 297 repository files;
  `pip check`, `git diff --check`, and the cached diff check passed.
- No private pack, export, conversation, identifier, mapping, credential,
  provider, network call, Parser/Obsidian/prototype worktree write, stage,
  commit, or push was used. Workflow human review, approval, skills, and
  promotion remain unimplemented.

## 2026-07-19 — Read-only corpus-wide Streamlit demo

- Added a pure immutable view model over the complete public
  `CorpusDiscoveryResult`, including exact pattern/occurrence/assessment/workflow
  lineage, synthetic excerpts, counters, versions, hashes, and explicit empty
  states.
- Added a read-only Streamlit projection with one execution button and five
  tabs. Import and initial render do not read the fixture or run the pipeline;
  the result/view persist in session state so ordinary reruns do not recalculate.
- The UI labels Atlas diagnostics as non-filtering and workflow steps as
  configured, `proposal_only`, and not approved. It exposes no upload, question,
  mutation, approval, provider, network, output writer, or Obsidian action.
- Public AppTest, full-suite, scanner, version, diff, and Core-integrity results
  are reported by the implementation validation handoff.

## 2026-07-20 — Question-reviewed Pattern/Workflow bridge

- Added a public bridge that verifies one completed question-driven reviewed-Core
  run and consumes its committed ComparableOccurrences directly. It does not
  compile the question, rebuild the index, rescan, re-extract Episodes, or
  renormalize occurrences.
- Reused the existing recurrence detector, versioned assessment, and configured
  WorkflowCandidate derivation. Missing recurrence, non-workflow routing, or an
  untemplated shared gesture remains an explicit non-result; no workflow step is
  invented.
- Added export-ready `ReviewedWorkflowProposal` objects retaining source question,
  complete DiscoveryRequest/ScanSpec/ScanRun provenance, review and approval
  lineage, complete assessment, supporting occurrences, frozen-slice/Episode/
  Occurrence hashes, evidence/message refs, candidate links, and canonical Parser
  note paths.
- Closed the source-substitution window with a pre-derivation `lstat` snapshot of
  the reviewed-Core directory and every declared artifact, followed by identity
  and hash revalidation after derivation and after temporary output completion.
  Byte-identical replacement and symlink substitution both fail before atomic
  publication, with temporary output removed.
- Serialized every workflow derivation report in canonical assessment order.
  Non-workflow and unknown routes, missing gesture templates, and the no-pattern
  case are therefore inspectable non-results; no workflow step is invented.
- Defined and validated `cpf-obsidian-note-v1` logical descriptors for Question,
  Recurring Pattern, and proposal-only Workflow notes, with three deterministic
  public golden vectors. No note, vault directory, Parser artifact, or Obsidian
  link is written. Future rendering must recalculate links from the actual CPF
  note base to the canonical Parser-pack-relative path.
- Exact focused/full-suite/scanner results are recorded in the final remediation
  report for this unstaged implementation unit. No private data, provider,
  network, Parser/Obsidian write, stage, commit, or push was used.
- Remediated reviewed-Core publication so `record-event` and `continue` commit a
  fully verified directory revision under a stable parent lock and `run_hash`
  compare-and-swap. Injected pre-commit failures preserve the previous complete
  run, concurrent event writers serialize without loss, and `core_complete`
  remains immutable.
- Strengthened proposal validation to resolve the exact ordered review session,
  ledger, receipt, approval, frozen-slice, and status provenance against the
  completed run even when a contradictory proposal hash is recomputed.
- Replaced the bridge's final overwrite-capable directory rename with exclusive
  no-clobber publication. A last-window file, directory, or symlink collision is
  retained and blocks all seven output files from publication.

## 2026-07-20 — Question-reviewed public product demonstration

- Added a closed public profile that materializes two compatible workflow
  gestures into an external deterministic copy of the official vendored Parser
  V1.4 synthetic snapshot. The source snapshot stays byte-identical; both
  transformed messages, their visible Parser notes, and the producer locators
  are validated before the copy enters the scan.
- Added a bounded orchestrator over the existing reviewed-Core and
  Pattern/Workflow bridge. It performs one question-driven ranking, records only
  explicit review events, requires a distinct local-analysis approval, and
  projects the verified `CompletedReviewedCoreRun` without a second scan or Core
  replay. Two selected conversations produce one configured `proposal_only`
  workflow; one selection remains an explicit no-pattern/no-workflow result.
- Extended the read-only Streamlit app with a default five-step product journey:
  Question, Candidates, Review, Pattern, and Workflow. Human-readable summaries
  and decisions lead each screen; IDs, raw scoring reasons, evidence references,
  hashes, versions, and canonical Parser targets remain available in closed
  traceability panels. The separate five-tab corpus-wide implementation is
  preserved as **Advanced diagnostics**.
- Added view-only step navigation, safe new-session question changes and reset
  confirmation, plus explicit append-only reopen/removal. Visual back-navigation
  never mutates the review ledger. A single approved conversation is presented
  as a normal no-recurrence result rather than a technical error.
- Verified 171 focused Parser/review/Core/product/UI regressions, including 17
  focused Streamlit/view-model tests, and 343 complete public tests. The
  anti-leak scanner inspected 312 repository files; `pip check` and both Git
  diff checks passed.
- Two complete independent synthetic runs produced identical materialized-pack,
  reviewed-run, and Pattern/Workflow result hashes. No private data, network,
  provider, stage, commit, push, Parser write, or Obsidian write was used.
- Closed the product-demo question input to two declared public-synthetic choices
  and reject all other text before profile, snapshot, workspace, or scan access.
- Revalidated every displayed Parser note target against the materialized pack
  and replaced misleading Streamlit hyperlinks with copyable canonical relative
  references; no absolute path, `file://`, Obsidian URI, or inferred inspection
  is introduced.
- Removed orchestration cleanup of caller-visible final paths after downstream
  failure. Concurrent review entries and replaced or mutated published
  workspaces remain untouched; only the materializer's owned unpublished
  temporary directory is cleaned.

## 2026-07-21 — Question-reviewed product journey clarification

- Reframed the five Streamlit steps as the human review journey rather than the
  complete execution pipeline. A separate read-only **Analysis lineage** status
  now exposes the completed and pending boundaries from the validated Parser
  pack, DiscoveryRequest, ScanSpec, and one canonical ranking through the
  append-only ledger, explicit local evidence approval, verified reviewed-Core,
  FrozenEvidenceSlice, Episodes, ComparableOccurrences, RecurringPattern,
  separate PatternAssessment, conditional proposal-only WorkflowCandidate, and
  the final read-only projection.
- Candidate navigation is now non-mutating. Only **Read evidence** records the
  explicit `inspect` event; classification, inclusion in the comparison set,
  and local evidence approval remain distinct append-only actions. A confirmed
  one-conversation set remains a valid explicit no-pattern/no-workflow result.
- Reorganized the outcome screens around human-readable pattern and workflow
  conclusions while preserving traceability, hashes, evidence references, and
  the completed run's read-only state. Review uses native responsive containers:
  an approximately 8/12 + 4/12 split at 1440 px and a vertical stack at 1024 px.
- Replaced the redundant journey display with one compact native navigation
  control. The active task or result stays above the analysis status at both
  1440 px and 1024 px; the full execution lineage remains closed by default.
- Added truthful source context without reading the fixture before user action.
  After materialization, the displayed conversation count comes from the
  verified `ScanRun`; invalid or missing counts fail closed. Workflow inputs,
  outputs, controls, and step labels are humanized in the primary surface while
  exact contract tokens remain available in traceability.
- Verified 32 focused product/view-model tests, 13 focused Streamlit AppTests,
  134 relevant Parser/review/Core/bridge/UI regressions, and 356 complete public
  tests. The anti-leak scanner inspected 312 repository files; `pip check`, both
  Git diff checks, responsive browser inspection at 1440 × 900 and 1024 × 900,
  and deterministic materialization comparisons passed.
