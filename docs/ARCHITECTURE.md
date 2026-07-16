# Architecture

Conversation Pattern Forge is one autonomous lab with three internal components:

1. Corpus Atlas performs an offline, reproducible scan and exposes candidates for human drill-down.
2. Pattern Forge Core transforms an approved frozen slice into episodes, comparable occurrences, recurring patterns, assessments, workflows, and optional skill candidates.
3. Promotion Bridge records append-only review decisions and produces preview-only plans, route packets, and target projections.

The forensic Parser is the only MVP corpus provider. Runtime processing begins at `FrozenEvidenceSlice`, never at the raw export. External systems remain references or future destinations and are never written by the MVP.

The Public Build Lane currently implements the deterministic Corpus Atlas path through `FrozenEvidenceSlice`, message-bounded `Episode` extraction, pattern-independent `ComparableOccurrence` normalization, inspectable deterministic `RecurringPattern` detection, and versioned offline synthetic `PatternAssessment` proposals. Human review decisions, workflows, skills, live/replay providers, UI, and functional promotion remain unimplemented. Functional progress is recorded in `BUILD_WEEK_LOG.md`.
