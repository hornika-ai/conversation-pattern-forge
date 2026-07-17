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
