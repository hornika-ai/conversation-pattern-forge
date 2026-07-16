# Corpus Atlas and determinism

The Atlas starts with a complete local V5 scan before any five-conversation fixture exists. It prioritizes user messages for human intent, then uses assistant messages, tools, files, contexts, artifacts, corrections, and results as work evidence.

Configured inputs include taxonomy, weights, segmentation rules, thresholds, and tie-breakers. Discovered outputs include candidates, exploratory clusters, episodes, comparable occurrences, and recurring patterns.

Key invariants:

- assistant text alone cannot create human intent;
- an isolated keyword cannot establish a workflow;
- a CandidateCluster is exploratory, not a proven pattern;
- ComparableOccurrence is created before and independently of any pattern;
- recurrence requires at least two distinct conversations;
- every run records its ScanSpec, versions, hashes, counts, weights, thresholds, and tie-breakers;
- `unmapped` preserves evidence that does not fit the guided vocabulary.

Embeddings, vector stores, corpus-wide LLM analysis, and universal semantic discovery are outside the MVP.
