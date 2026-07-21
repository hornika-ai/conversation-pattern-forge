# Architecture

Conversation Pattern Forge is one autonomous lab with three internal components:

1. Corpus Atlas performs an offline, reproducible scan and exposes candidates for human drill-down.
2. Pattern Forge Core currently produces reviewed evidence, comparable occurrences, recurring patterns, deterministic assessments, and configured proposal-only WorkflowCandidates.
3. Promotion Bridge remains an architectural boundary; workflow approval, SkillCandidates, functional promotion, external target writes, providers, and Action Preview are not implemented in the demonstrated path.

The forensic Parser is the only MVP corpus provider. In the public demonstration, CPF validates and reads a public synthetic Parser V1.4 pack. Pattern Forge Core processing begins only after explicit candidate review, local-analysis approval, and creation of a `FrozenEvidenceSlice`. The demonstrated path never accesses a private OpenAI export. External systems remain references or future destinations and are never written by the MVP.

The Public Build Lane currently implements the deterministic Corpus Atlas path
through an explicit candidate review ledger, `CorpusApproval`, current-run
`FrozenEvidenceSlice`, message-bounded `Episode` extraction, and
pattern-independent `ComparableOccurrence` normalization. Historical synthetic
runners separately retain deterministic `RecurringPattern` detection and
offline `PatternAssessment` proposals as regression milestones. The reviewed
Core entrypoint intentionally stops at occurrences; the later canonical
`ReviewDecision`, approved workflows, skills, live/replay providers, UI, and functional
promotion remain unimplemented. A parallel question-free corpus runner now
reaches configured, proposal-only WorkflowCandidates without changing that
human-review boundary. Functional progress is recorded in
`BUILD_WEEK_LOG.md`.

## Question-driven Parser public vertical slice

The readiness work adds a second, deliberately bounded public entry path. A
repository-owned Parser-shaped synthetic pack is validated record by record by a
read-only, fail-closed adapter and converted to source-neutral `CorpusPack`,
`CorpusConversation`, and `CorpusMessage` objects. The human question is compiled
into versioned query terms in `ScanSpec`; those terms contribute a distinct,
inspectable question-relevance score alongside the pre-existing workflow-signal
score. The Atlas indexes every conversation, derives content/spec-based candidate
IDs and hashes, groups candidates by derived signal state, resolves every
candidate evidence reference to one exact source message, and initializes every
cluster at `inspection_required` with no inspected or selected candidate.

This path stops there. It does not invoke the historical synthetic approval,
FrozenEvidenceSlice, Pattern Forge Core, assessment, review, workflow, skill,
provider, UI, or Promotion Bridge runners. Its output directory must be external
to the repository; repository-internal and symlinked destinations fail closed.
Only the `public-fixture` lane is accepted, and a private lane is rejected before
input access.

The public repository does not contain enough authoritative record-level
information to claim exact Parser V5 compatibility. The implemented contract is
therefore named **Parser-shaped public contract** and documented separately in
`PARSER_SHAPED_PUBLIC_CONTRACT.md`. `PRIVATE TEST NOT READY` remains the accurate
readiness status.

## Parsing V1.4 public normalization boundary

CPF additionally pins the complete public consumer bundle for
`openai-obsidian-pack-v1.4` from Parsing commit
`21605d162220d4658b23de30077d52cd79237ffb` at contract-bundle version `1.0.2`.
That producer checkpoint defines conversation-scoped message identity. The bundle is stored under
`contracts/upstream/parser/` and verified from its original manifest SHA-256 and
every declared file hash. Normal tests therefore require no access to a Parsing
checkout. This does not replace or relabel the historical Parser-shaped contract.

`ParserPackV14` is the source-envelope boundary. It resolves a pack root to
`90_Evidence`, checks the contract-required file set, validates the closed record
envelopes, permits only schema-declared open evidence zones, verifies relations
and branch-inclusive counts, and detects concurrent input mutation. It parses
only `pack_manifest.json`, `conversations.jsonl`, `messages.jsonl`, and
`asset_links.jsonl`; no payload under `20_Files` is opened.

`ParserPackV14Normalizer` then maps source records into generic corpus objects.
It retains all branches; nullable timestamps, roles, content types, and message
IDs; opaque non-text and metadata evidence; and structured asset observations.
Parser branch fields are mapping-node references, not guaranteed message-row
foreign keys. Targets present as emitted messages keep the existing
`CorpusMessage` ID; every other target receives a deterministic,
conversation-scoped `corpus-mapping-node-ref-*` identity. CPF neither drops nor
rewrites the reference and cannot claim whether the unseen target is structural
or absent from the complete source mapping. No raw source node ID is serialized
into public artifacts and no phantom message is created. Only non-empty message
`text` is tokenized. Only an `author_role` exactly equal to `user` can establish
human intent. Unknown or null roles remain evidence but cannot silently become
user or assistant.

The identity layers are explicit:

1. `SourceIdentity` exists only inside reader/normalizer objects.
2. `CorpusIdentity` is deterministic working identity, not a privacy claim.
3. `EvidenceRef` addresses one normalized corpus message and fails unless it
   resolves exactly once.
4. `PseudonymousIdentity` has status `not_implemented` in this public slice.

The base V1.4 public scan route enters the same question-driven Atlas and still
terminates at `inspection_required`. A separate resumable reviewed-Core route
may advance only after explicit hash-chained inspection, classification,
selection, and local-analysis approval; it then stops at ComparableOccurrence.

Each `record-event` and `continue` transition now stages a complete replacement
revision of the reviewed-Core run while holding an exclusive lock on the stable
parent directory. The current `run_hash` is revalidated as a compare-and-swap
precondition, the staged revision is fully verified, and the two directories are
exchanged in one filesystem operation. A failure before that commit point leaves
the prior complete revision canonical; concurrent writers serialize and reload
the latest ledger, so an event cannot be silently overwritten. A completed Core
revision remains immutable.

An independent public bridge can now load and verify that completed reviewed-Core
run, consume its existing ComparableOccurrences without recompiling the question,
rescanning, or re-extracting Core objects, and reuse the established
RecurringPattern, PatternAssessment, and WorkflowCandidate derivation. The bridge
emits only configured `proposal_only` workflows. Its `ReviewedWorkflowProposal`
retains question, review/approval lineage, assessment, occurrences, evidence and
message refs, candidate links, and canonical Parser note paths.

Before derivation, the bridge captures the completed reviewed-Core directory and
every declared artifact by `lstat` identity (device, inode, size) and SHA-256,
including the run manifest. It revalidates that snapshot after derivation and
again after the seven output files are complete in the temporary publication
directory. A replacement, symlink, special entry, changed hash, or changed closed
artifact set blocks atomic publication. CPF does not claim continuous monitoring
after a successful publication.

The final bridge publication uses an exclusive no-replace rename. A file,
directory, or symlink created at the destination during the final race window is
preserved and blocks publication; an existing empty directory is never replaced.
Proposal validation compares the complete ordered review provenance against the
completed run, including session/ledger, receipts, approvals, frozen slices, and
review statuses. Recomputing a proposal hash cannot legitimize contradictory
lineage.

The proposal embeds closed copies of the validated DiscoveryRequest, ScanSpec,
and ScanRun provenance. Each evidence link carries the exact frozen-slice,
Episode, and ComparableOccurrence IDs and hashes and resolves through candidate
identity to the existing `CandidateNoteLink`. Ineligible workflow derivations are
serialized as deterministic reports; they never synthesize a missing step.

The bridge also emits logical `cpf-obsidian-note-v1` descriptors for future
Question, Pattern, and Workflow notes. These descriptors are not a vault writer.
Canonical Parser paths remain relative to the Parser pack root; a future writer
must validate authorized roots and calculate the link from each actual CPF note
location rather than reuse the preview link with the wrong base. See
`docs/OBSIDIAN_PATTERN_FORGE_EXPORT.md`.
The base scan still emits the same eight public artifacts and never creates
approval, frozen evidence, Core, pattern, workflow, skill, provider, UI, or
promotion results. The contract alignment decision remains
**B. NORMALIZATION LAYER REQUIRED**, now implemented only for public synthetic
consumer validation. A separate authorized Private Validation Lane has been
executed outside this repository; its source data and results remain private and
are not part of the public demonstration.

## Obsidian candidate review boundary

The public review increment treats Obsidian as the intended human review surface
without adding it as a runtime dependency or write target. A `ReviewSession`
binds an immutable scan-result hash, DiscoveryRequest identity, and exact
candidate order. It stores neither the raw question nor a standalone question
fingerprint. Human inspection, classification,
selection, rejection, and explicit reopen corrections are recorded as
hash-chained, append-only `CandidateReviewEvent` objects. An optional bounded
human rationale is hashed with its event; the effective candidate state is
derived by deterministic replay. These events are distinct from the later
canonical `ReviewDecision` for pattern assessments, workflows, skills, and
promotion.

The Markdown projection contains candidate metadata, audit hashes, and links to
Parser-owned notes, plus one explicit display-only question or review label, but
no copied transcript, absolute path, or raw source identity. Display text is
escaped and is not persisted in the audit ledger or approval lineage. The
renderer returns a string only and performs no vault write or reverse sync;
future unvalidated Obsidian edits are `pending`, while only hash-chained ledger
events are `recorded`.

Parser contract `1.0.2` provides the producer-owned record-level
`conversation_id → relative_note_path` relation. The reader validates its
`emitted`/`not_emitted` descriptor, exact conversation coverage, controlled
POSIX paths, target type, uniqueness, and mutation state without scanning note
frontmatter. CPF keeps source identities internal and exposes only a candidate
ID plus controlled relative note path to the review projection. Markdown link
encoding happens at the final renderer boundary; the future Obsidian writer must
still supply the correct path base and synchronization behavior.

Selection is not approval. A separate bridge creates `CorpusApproval` with four
independent permissions and an immutable `ReviewApprovalReceipt` that explicitly
binds the review session and ledger hash, then may create a synthetic
`FrozenEvidenceSlice` only when local analysis is explicitly allowed. A later
reopen changes the ledger hash and requires a new approval lineage without
mutating an earlier receipt or frozen slice. A lineage guard rejects a selected
candidate or review state as direct `WorkflowCandidate` input. The canonical
Core chain through episodes, occurrences, patterns, and assessment remains
mandatory. See `OBSIDIAN_REVIEW_LOOP.md` for the complete contract.

### Public synthetic review preview

The preview entrypoint is a bounded composition of the existing public
components, not a second retrieval engine. It validates one explicit Parser
V1.4 pack, normalizes it once, runs the canonical question-driven Atlas, keeps at
most ten ranked candidates, resolves only those candidates through the official
producer locator, creates an empty `ReviewSession` ledger, and renders one
Markdown preview. Rank, score, scoring reasons, evidence-reference count, and
the initial `inspection_required` state are visible; no message payload or
source identity is copied.

Publication requires a new absolute output directory outside both the repository
and the input pack. Rendering completes before a temporary sibling directory is
atomically renamed to the final destination, whose closed layout contains only
`candidate-review-preview.md`. Identical pack, question, configuration, and
versions produce byte-identical output. Preview generation records no inspection
or human event and creates no receipt, approval, frozen slice, Core, workflow,
skill, provider, or promotion artifact. The resulting pack-relative note links
are navigation references only; a future Obsidian writer still owns path-base
selection, vault writing, and synchronization.

### Resumable public reviewed-Core boundary

`public_reviewed_core_slice` is a closed three-step composition of the existing
public components. `prepare` performs the Parser read, normalization, question
compilation, Atlas ranking/clustering, producer-locator resolution, empty
`ReviewSession`, and preview exactly once. It persists the eight scan artifacts
plus transcript-free note links, the session, empty ledger, and a hash manifest
in a new external directory.

`record-event` verifies the persisted artifact and scan-result hashes before
appending one explicit `inspect`, `classify`, `select`, `reject`, or `reopen`
event through `CandidateReviewLedger`. It regenerates only effective review
state and creates no approval. `continue` revalidates the supplied synthetic
Parser pack against the prepared source and corpus hashes, requires a selected
state and a distinct `approved_for_local_analysis` decision, and then uses the
existing review bridge to create `ReviewApprovalReceipt`, `CorpusApproval`, and
`FrozenEvidenceSlice`.

Frozen records retain the current normalized `CorpusMessage` surface. Episode
extraction accepts that surface directly with resolvable
`evidence://conversation/message` bounds while continuing to accept the old
`fixture_version`/`message_ref` regression fixture. Episodes flow immediately
to `ComparableOccurrence`; no checked-in downstream fixture is reread between
those objects. The run manifest exposes continuous IDs and hashes from
DiscoveryRequest through occurrences. The entrypoint deliberately has no path
to RecurringPattern, PatternAssessment, WorkflowCandidate, ReviewDecision,
Skill, provider, or Obsidian writing.

## Corpus-wide discovery and proposed workflows

`corpus_discovery_pipeline` is parallel to the question-driven review paths. It
requires an explicit `CorpusAnalysisApproval` for `all_conversations`; this
approval is not a `CorpusApproval`, candidate selection, or workflow decision.
Atlas signals, scores, candidates, and `pattern_claimed: false` clusters are
computed over the whole pack for diagnosis, while the complete approved corpus
enters one deterministic `FrozenEvidenceSlice` regardless of rank.

The runner then passes current in-memory objects directly through Episodes,
ComparableOccurrences, recurrence detection, and PatternAssessment. It never
reloads the checked-in milestone replay artifacts. Workflow derivation verifies
the exact assessment, source pattern, and supporting occurrence set, requires at
least two distinct workflow-signal occurrences, recomputes the shared gesture
intersection, and refuses any gesture without a configured template. The only
current template is `draft_instruction`; each generated step reports
`configured_gesture_template` and retains all supporting occurrence IDs.

The closed public CLI writes 13 files atomically to a new external directory.
It requires `safe_demo_mode`, the public fixture lane, the supported synthetic
Parser-shaped format, and explicit local-analysis approval. WorkflowCandidates
remain `proposed`; no `ReviewDecision`, ApprovedWorkflow, skill, provider,
Obsidian write, or promotion path is available from this runner.

### Read-only corpus demo projection

`ui.demo_view_model` is a pure immutable projection of a complete
`CorpusDiscoveryResult`. It owns display joins and preserves exact pattern →
occurrence → assessment → workflow-step evidence lineage. Atlas candidates and
clusters remain explicitly diagnostic and non-filtering; WorkflowCandidates
remain configured, `proposal_only`, and not approved.

`ui.streamlit_app` runs the existing public corpus pipeline only after one
explicit button click and stores the result/view in session state across reruns.
It renders exactly five read-only tabs and performs no output write, provider
call, network call, private access, review decision, or Core mutation.

### Question-reviewed product demonstration

The primary Streamlit mode materializes a deterministic external copy of the
official vendored Parser V1.4 synthetic example only after explicit user
action. A closed, versioned public profile identifies exactly two public
conversation/node/note bindings and declares their synthetic text
transformations. The profile contains no derived candidate, score, rank,
Pattern, Assessment, Workflow, or result identity. The source snapshot is
validated and hashed before copying, the copy is reader-validated after
transformation, and source/copy hashes are rechecked across the run.

The orchestrator delegates discovery and review to the existing reviewed-Core
entrypoints. Preparation is the sole scan boundary; subsequent review events
reuse its candidate identities and the local approval creates the completed
Core run. Pattern/Workflow projection consumes that verified in-memory
`CompletedReviewedCoreRun` directly. It does not compile the question, rebuild
the index, rescore candidates, reread Core fixtures, or publish the bridge's
seven-file output bundle.

The UI keeps question-reviewed and corpus-wide modes separate in session state.
The primary view exposes one compact native navigation control for the five-step
human journey—Question, Candidates, Review, Pattern, and Workflow—with the
current task and human-readable result above the fold. This journey is not the
execution pipeline. A distinct compact analysis status follows the task content;
its closed detail maps the validated Parser pack through DiscoveryRequest,
ScanSpec, canonical ranking, review ledger, local evidence approval,
reviewed-Core, frozen evidence, Episodes, ComparableOccurrences, recurring
pattern, separate assessment, conditional workflow proposal, and read-only
projection. Navigation changes only the current projection; it cannot mutate the append-only ledger. Question changes and confirmed resets
start a distinct synthetic session while retaining the prior run. Canonical
Parser-pack-relative note paths remain confined and revalidated against the
materialized pack, then rendered as copyable references rather than misleading
page-relative hyperlinks. The orchestration layer never removes caller-visible
final paths after a downstream failure. It does not invent a vault base, message
anchor, absolute link, workflow approval, export, or Obsidian writer. The
question-free corpus-wide projection remains available as Advanced diagnostics.

## Private validation entry boundary, public-fixture proof only

The next boundary reuses the pinned V1.4 reader, normalizer, question compiler,
lexical index, signal extractor, and candidate scorer. It does not introduce a
parallel retrieval engine. A future `private-validation` invocation is blocked
before any path access unless its environment opt-in, lane, and confirmation
flag are all present. Valid input and output paths must be absolute, external to
the repository, non-symlinked, disjoint plain directories. The reader still
detects concurrent input mutation and never opens `20_Files`.

After ranking, a fresh run secret keys HMAC-SHA-256 pseudonyms for conversation,
message, and candidate identities. The private store has three zones:

1. `derived/` contains the bounded top-10 candidates, pseudonymous evidence
   references, an uninspected drill-down state, hashes, and an aggregate summary.
2. `secrets/` contains the reversible source-to-pseudonym resolution data and
   run secret, with restrictive permissions.
3. `state/` contains the complete-run manifest and integrity tag.

Every file is written atomically with restrictive permissions, and the complete
manifest is published last. A failed publication removes the partial output.
The scan summary stores a keyed question hash, never the raw question. The
separate inspect operation verifies pack fingerprint and run integrity, resolves
only one explicit candidate, and never changes `inspected_candidate_ids`, selects
a candidate, confirms human inspection, or creates approval.

Verification separates contractual integrity from filesystem hygiene. The five
declared files remain strict by exact path, regular-file type, permissions,
declared hash, manifest HMAC, candidate lineage, order, and evidence coherence;
the run root and three declared directories remain private and non-symlinked.
An `lstat`-only inventory never opens other regular files and reports them solely
as aggregate macOS-metadata, hidden-regular, or undeclared-regular warnings.
Symlinks, special files, unknown directories, contractual-path replacements,
and exact residual names from CPF's atomic writer remain blocking. These ambient
warnings do not affect run identity, ranking bytes, or preview bytes, and CPF
does not claim that the entire external directory is pristine.

The canonical private review-preview handoff consumes that same completed run.
It does not compile the question, derive candidates, build an index, or invoke a
scan runner. The already published candidate artifact is the sole ranking
authority, so pseudonymous candidate IDs, ordering, scores, reasons, and evidence
references remain unchanged. Distinct scans with different `source_class`
provenance intentionally retain distinct `ScanSpec` and candidate identities.

Projection repeats the triple opt-in, verifies the complete run and pack
fingerprint, and compares a run-scoped HMAC of the display question with the
question binding in the run before reading the pack. Only then may the restricted
mapping bind ranked pseudonyms to source conversations for the producer-owned
note locator. The mapping and source identities never enter the Markdown or
console report. A new external, closed, atomic `0700`/`0600` output contains only
`candidate-review-preview.md`. The completed ranking run and its artifacts are
verified and remain unchanged; CPF rechecks the Parser pack semantic fingerprint,
resolves required locators at projection time, and does not mutate the pack. It
does not guarantee detection of every later external modification to
navigation-only notes; that concurrency monitoring is outside this vertical
slice. The projection begins no review ledger and leaves every candidate
`inspection_required`, uninspected, unclassified, unselected, and unapproved.

This boundary is validated only against external copies of the upstream public
synthetic example. It proves controls and data flow, not relevance on a personal
corpus. `PseudonymousIdentity` in the generic public corpus API remains the
historical placeholder; real run-scoped pseudonymization is isolated in the
private-validation boundary. **PRIVATE RETRIEVAL VALIDATION remains unexecuted.**

The subsequent `private_reviewed_core` boundary preserves the same authority:
the ranking run supplies immutable candidate IDs and order, while a separate
external review store supplies only hash-chained human events. Because that run
has no CandidateCluster artifact, the bridge uses a selection-set-specific
`ReviewedSelectionApproval` instead of manufacturing a cluster or weakening the
public cluster-based `CorpusApproval` contract.

Only after explicit inspection, classification, selection, and local-analysis
approval does the bridge reopen the original pack and restricted mapping. It
materializes only selected conversations with run-keyed conversation, message,
evidence, and branch identities, constructs one generic `FrozenEvidenceSlice`,
and passes it directly to Episode extraction and ComparableOccurrence
normalization. Ranking, mapping, pack, and non-selected conversations remain
unchanged. The boundary has no path to Pattern, Assessment, Workflow, Skill,
provider execution, or Obsidian mutation.
