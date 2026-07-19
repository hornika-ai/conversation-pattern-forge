# Obsidian candidate review loop

## Scope

This public contract defines the smallest human review loop between immutable
Corpus Atlas results and the existing `CorpusApproval` boundary. Parser remains
the evidence producer and owner of conversation Markdown notes. CPF records
review metadata and lineage. Obsidian is the intended human surface, but this
repository renders Markdown in memory only and never writes to a vault.

The implemented proof is synthetic-only. It does not consume a private pack,
reuse a private classification, duplicate a transcript, or create a workflow,
skill, provider result, promotion plan, or external-system mutation.

## Separated contracts

1. `ReviewSession` binds one immutable `ScanRun.result_hash`, the originating
   `DiscoveryRequest` identity, and the exact ranked candidate order to a
   deterministic review-session identity. It stores neither the raw discovery
   question nor a standalone deterministic fingerprint of it.
2. `CandidateReviewEvent` is one human action in a contiguous, hash-chained,
   append-only ledger. An optional, human-authored `human_rationale` is part of
   the canonical event hash; it is never inferred from Atlas reasons or evidence.
   It is an Atlas-stage event, not the later canonical `ReviewDecision` used for
   assessments, workflows, skills, and promotion.
3. `CandidateEffectiveReviewState` is derived by replaying the verified event
   chain. It is never stored as an authoritative replacement for the events.
4. `ParserConversationNoteLocator` consumes the relation emitted by the pinned
   Parser reader and resolves only controlled relative paths below
   `10_Conversations/`.
5. The Markdown projection contains candidate IDs, scores, reasons, relative
   Parser-note links, classifications, human rationales, effective states,
   decisions, audit hashes, and one explicit display-only question or review
   label. It contains no transcript copy or absolute path and performs no write.
6. `approve_selected_candidates` is a separate action. Selection alone creates
   neither a `CorpusApproval` nor downstream state. A
   `ReviewApprovalReceipt` binds the resulting immutable approval to the exact
   `review_session_id` and `review_ledger_hash` used to create it.

## Classification and state machine

Allowed classifications are:

- `relevant`;
- `partially_relevant`;
- `not_relevant`;
- `false_positive`.

Effective states have these meanings:

| State | Meaning |
| --- | --- |
| `discovered` | The immutable scan emitted the candidate; no human inspection is recorded. |
| `inspected` | A human inspection event is recorded; no classification is implied. |
| `classified` | The inspected candidate has an explicit classification; no selection is implied. |
| `selected` | A separate selection event followed an eligible `relevant` or `partially_relevant` classification. |
| `rejected` | A separate rejection event followed classification. |

Inspection must precede classification. Classification may be superseded by a
later classification while all earlier events remain present. Selection and
rejection remain effective terminal decisions until an explicit `reopen` event.
`reopen` is accepted only from `selected` or `rejected`, returns the effective
state to `classified`, retains inspection and the latest classification, and
clears the effective decision. A new `select` or `reject` event is then required.
Reopening never edits an earlier event.

`human_rationale` is optional, exact, limited to 500 characters, and rejects
blank-only text and control characters. When supplied on a later event it becomes
the effective display rationale while every earlier rationale remains present in
the ledger. Replaying identical valid events produces identical effective states
and ledger hashes. A broken sequence, hash link, event hash, candidate identity,
action, classification, rationale, or transition fails closed.

## Display and synchronization semantics

The renderer requires one explicit `display_question` or `review_label`. That
value is validated and Markdown-escaped, then used only to render the in-memory
review note. The raw display value is not serialized in `ReviewSession`, review
events, the ledger, approval receipts, or frozen evidence. The audit surface
retains the DiscoveryRequest identity but no raw question, question tokens, or
standalone deterministic question fingerprint.

`pending` means a future human edit made in Obsidian that CPF has not yet
validated and appended. `recorded` means a validated `CandidateReviewEvent`
present in the hash chain. This increment renders Markdown in memory only: it
does not read edits back from Obsidian, synchronize a vault, or convert pending
edits into recorded events.

## Parser note-locator contract

The pinned `openai-obsidian-pack-v1.4` contract bundle `1.0.2` publishes a
record-level `conversation_id → relative_note_path` relation at
`40_Views/conversation_note_locators.jsonl`. CPF reads it through the V1.4
reader; tests no longer inject a parallel mapping. Parser owns note emission and
pairwise frontmatter validation. CPF does not derive filenames, scan frontmatter,
rename notes, or become a second parser.

The locator relation remains internal. Public review and audit objects contain
only the candidate ID and controlled relative path; they do not serialize the
source conversation identity or the relation mapping. Paths must be POSIX
relative Markdown paths below `10_Conversations/`; absolute paths, traversal,
normalization tricks, control characters, duplicates, missing files, and
symlinks fail closed. Producer-valid filesystem characters such as `[ ] | # ^`
remain unchanged in `CandidateNoteLink`; the Markdown renderer percent-encodes
them only in the final link destination. The future Obsidian writer is
responsible for selecting the correct relative/vault path base and for
synchronization, neither of which is implemented here.

## Deterministic public preview command

`python -m conversation_pattern_forge.review_preview` provides the first bounded
synthetic end-to-end projection. It requires explicit absolute `--input` and
`--output` directories, an exact `--question`, and `--top-k` between 1 and 10.
The output must be new, outside the repository, and disjoint from the Parser
pack; symlinked or traversing paths fail closed.

The command reuses the pinned reader and normalizer, canonical Atlas scan,
producer locator, `ReviewSession`, empty `CandidateReviewLedger`, and Markdown
renderer. It writes exactly `candidate-review-preview.md` through a temporary
sibling directory and final atomic rename. The preview displays rank, score,
scoring reasons, evidence-reference count, controlled note link, and the
initial `inspection_required`/`discovered` state. The display question enters
the renderer only; the session and ledger retain no raw question or autonomous
question fingerprint.

Generating the file does not append an inspection event, classification,
selection, rejection, or reopen event. It creates no approval receipt,
`CorpusApproval`, `FrozenEvidenceSlice`, Core artifact, workflow, skill, or
provider result. The external preview is not an Obsidian write or synchronization
surface. Its pack-relative links still require a future writer to choose the
correct vault-relative base.

## Canonical private-ranking projection boundary

`python -m conversation_pattern_forge.private_review_preview` is a separately
triple-gated projection entrypoint for an already completed private-validation
run. It is implemented and tested only with an external copy of the public
synthetic Parser V1.4 fixture. It accepts the same explicit pack, the existing
run directory, a new external output directory, and the exact question as
renderer-only display text.

The run's pseudonymous candidate artifact is the sole ranking source. The
projection does not call the question compiler, Atlas candidate derivation, or
either public or private scan runner. It preserves candidate IDs, order, scores,
reasons, evidence references, and `inspection_required` state exactly. Separate
scans keep separate identities when their `source_class` provenance differs.

Before pack access, the projection verifies the complete run and compares the
display question's run-scoped HMAC with the existing keyed run binding. The
restricted mapping is then used only in memory to connect each ranked candidate
to the official Parser note locator. No mapping, source identity, message
payload, absolute path, secret, or keyed question digest is rendered. Output is
published atomically as the single external file
`candidate-review-preview.md`, with `0700` directory and `0600` file modes.

This projection starts no `CandidateReviewLedger`, creates no event, and records
no inspection, classification, selection, rejection, receipt, approval, or
frozen evidence. It is a presentation of one immutable ranking, not a second
scan and not Obsidian synchronization.

## Canonical Core lineage

The review loop preserves the existing product chain:

```text
Parser evidence
→ Atlas candidate and cluster
→ ReviewSession + append-only CandidateReviewEvent
→ derived effective state
→ explicit selection
→ separate CorpusApproval + ReviewApprovalReceipt
→ FrozenEvidenceSlice
→ Episode
→ ComparableOccurrence
→ RecurringPattern
→ PatternAssessment
→ WorkflowCandidate
→ append-only ReviewDecision
→ ApprovedWorkflow
→ SkillEligibility
→ OptionalSkillCandidate
→ separate review
→ preview-only promotion
```

The public guard in `core/workflow.py` rejects a selected candidate or review
state as a `WorkflowCandidate` input. Workflow lineage must begin from a
workflow-routed `VersionedPatternAssessment`; this increment does not implement
`WorkflowCandidate` itself.

The synthetic bridge freezes evidence only after a distinct `CorpusApproval`
whose four permissions remain independently deny-by-default. Its immutable
`ReviewApprovalReceipt` records the exact review session and ledger hash; those
lineage fields are also copied into each synthetic frozen record. Later review
events cannot mutate an existing approval, receipt, or `FrozenEvidenceSlice`.
Approving after a correction creates a new ledger hash and distinct approval
lineage. Local-analysis permission is required to create the synthetic
`FrozenEvidenceSlice`. Selection does not imply model processing, public demo,
repository permission, workflow approval, skill eligibility, or promotion.

The public synthetic `public_reviewed_core_slice` now executes this contract
through `ComparableOccurrence` with three resumable commands. `prepare` starts
with a ledger containing zero events; `record-event` appends only the explicit
human action supplied by the caller; and `continue` refuses any state without a
valid selection or without a separate `approved_for_local_analysis` flag. The
resulting receipt binds the exact session and ledger hash, and the frozen slice
is passed directly to Episode extraction. This executable boundary does not
turn a rendered or linked candidate into an inspected candidate and does not
implement Obsidian synchronization.

The private-compatible reviewed-Core boundary follows the same review semantics
but starts from the already published pseudonymous ranking. Its `prepare` step
does not read the pack or question and starts a separate ledger with zero
events. `record-event` accepts only explicit pseudonymous human actions.
`continue` requires a selected state and a separate local-analysis approval,
then materializes only the selected conversations through a restricted
`FrozenEvidenceSlice`, Episodes, and ComparableOccurrences.

The canonical private ranking has no cluster artifact, so this boundary records
an explicit reviewed selection scope instead of inventing a CandidateCluster.
The original source mapping stays in the ranking run's private `secrets/` zone;
neither review events nor Core lineage expose it. This is still not an Obsidian
writer or synchronization loop, and a real invocation remains a distinct,
one-shot Private Validation Lane task.
