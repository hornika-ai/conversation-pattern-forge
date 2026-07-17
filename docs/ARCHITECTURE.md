# Architecture

Conversation Pattern Forge is one autonomous lab with three internal components:

1. Corpus Atlas performs an offline, reproducible scan and exposes candidates for human drill-down.
2. Pattern Forge Core transforms an approved frozen slice into episodes, comparable occurrences, recurring patterns, assessments, workflows, and optional skill candidates.
3. Promotion Bridge records append-only review decisions and produces preview-only plans, route packets, and target projections.

The forensic Parser is the only MVP corpus provider. Runtime processing begins at `FrozenEvidenceSlice`, never at the raw export. External systems remain references or future destinations and are never written by the MVP.

The Public Build Lane currently implements the deterministic Corpus Atlas path through `FrozenEvidenceSlice`, message-bounded `Episode` extraction, pattern-independent `ComparableOccurrence` normalization, inspectable deterministic `RecurringPattern` detection, and versioned offline synthetic `PatternAssessment` proposals. Human review decisions, workflows, skills, live/replay providers, UI, and functional promotion remain unimplemented. Functional progress is recorded in `BUILD_WEEK_LOG.md`.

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
`2c02382802d093a174735e164a26d54f1f282ff5`. The bundle is stored under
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
Only non-empty message `text` is tokenized. Only an `author_role` exactly equal
to `user` can establish human intent. Unknown or null roles remain evidence but
cannot silently become user or assistant.

The identity layers are explicit:

1. `SourceIdentity` exists only inside reader/normalizer objects.
2. `CorpusIdentity` is deterministic working identity, not a privacy claim.
3. `EvidenceRef` addresses one normalized corpus message and fails unless it
   resolves exactly once.
4. `PseudonymousIdentity` has status `not_implemented` in this public slice.

The V1.4 public route enters the same question-driven Atlas and still terminates
at `inspection_required`. It emits the same eight public artifacts and never
creates approval, frozen evidence, Core, pattern, workflow, skill, provider, UI,
or promotion results. The contract alignment decision remains
**B. NORMALIZATION LAYER REQUIRED**, now implemented only for public synthetic
consumer validation. Private retrieval validation has not been executed.
