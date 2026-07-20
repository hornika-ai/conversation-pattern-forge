# CPF Obsidian Pattern Forge export contract

## Status and scope

`cpf-obsidian-note-v1` is the first canonical, testable logical-note contract
for a future CPF Obsidian writer. The current bridge emits validated
`ObsidianNoteDescriptor` JSONL records only. It creates no Markdown note, no
`50_Pattern_Forge` directory, and performs no Parser or Obsidian write.

The contract covers three linked note templates:

1. Question;
2. Recurring Pattern;
3. Workflow Candidate with `execution_mode: proposal_only`.

The three files in `fixtures/synthetic/obsidian_note_vectors/` are canonical
golden vectors for one synthetic case containing one note of each type. They do
not limit the general JSONL cardinality.

## Typed descriptor

`ObsidianNoteDescriptor` is a frozen Pydantic model with `extra="forbid"`.
It validates the following common fields:

- `contract_version`: exactly `cpf-obsidian-note-v1`;
- `note_type`: `question`, `recurring_pattern`, or `workflow_candidate`;
- `note_id`, `note_version: 1`, and a controlled
  `target_relative_path` under `50_Pattern_Forge/`;
- generated immutable `source_class` and `data_lane` provenance. This public
  bridge accepts only `source_class: public-fixture` and `data_lane: public`;
- `artifact_status`, `human_review_status`, and the generated/editable split;
- exact request, scan, review-session, review-ledger, and provenance hashes;
- ordered relations, supporting occurrences, evidence refs, message refs,
  canonical Parser note paths, required section descriptors, and editable
  field names;
- `generated_content_hash`.

`source_class: private-validation` and `data_lane: private_validation` are
reserved vocabulary for a separately authorized private boundary. They are not
accepted by this public bridge.

The allowed `artifact_status` values and their note types are closed:

| Note type | `artifact_status` |
| --- | --- |
| Question | `reviewed_core_complete` |
| Recurring Pattern | `detected` |
| Workflow Candidate | `proposed` |

The allowed human-review statuses are `not_started`, `in_review`,
`needs_revision`, `accepted_for_followup`, and `rejected`. A descriptor with
`not_started` must omit `reviewed_at`; later statuses require it. Review status
does not approve or execute a workflow.

### Absent, null, and empty collections

- Explicit JSON `null` is invalid everywhere in a descriptor.
- A type-specific field that does not apply to the current note type is absent,
  not null.
- A type-specific required field is always present.
- A valid collection with no members is an empty JSON list. For example, a
  Question with no detected result has empty `derived_pattern_ids` and
  `derived_workflow_ids`.
- `review_labels` is an empty list before human review.
- Pattern and Workflow descriptors require at least two supporting occurrences;
  a Question may describe an explicit non-result.

## Canonicalization and identity

Canonical JSON uses the repository serializer: UTF-8, recursively sorted object
keys, compact separators, preserved list order, and a trailing newline only at
the JSONL file boundary. `generated_content_hash` is the namespaced SHA-256 of
the canonical descriptor after excluding:

- `generated_content_hash` itself;
- `human_review_status`;
- `reviewed_at`;
- `review_labels`.

This makes generated content independently reproducible while keeping later
human review fields outside the generated-content commitment. Provenance hashes
remain part of the commitment.

Ordering is also contractual:

- note descriptors: Question, then Pattern by `pattern_id`, then Workflow by
  `workflow_id`;
- relations: `source_question`, `derived_pattern`, `source_pattern`,
  `derived_workflow`, then `parser_conversation_note`, with `target_id` as the
  tie-breaker;
- supporting occurrences: the existing pattern/workflow lineage order;
- evidence refs, message refs, and Parser note paths: first occurrence in the
  canonical supporting-occurrence order, with stable de-duplication.

Cardinality is one Question descriptor per `DiscoveryRequest`, one Pattern
descriptor per `RecurringPattern`, and one Workflow descriptor per proposed
`WorkflowCandidate`. A JSONL file may therefore contain one Question and any
number of Pattern and Workflow records, including zero.

## Template: Question

Required type-specific frontmatter data:

- `question_text`;
- `derived_pattern_ids`;
- `derived_workflow_ids`.

Required Markdown sections, in order:

1. `# Question`;
2. `## Review status`;
3. `## Derived patterns`;
4. `## Proposed workflows`;
5. `## Provenance`;
6. `## Human review notes`.

## Template: Recurring Pattern

Required type-specific frontmatter data:

- `pattern_id` and `pattern_input_hash`;
- `assessment_id` and `assessment_status`;
- `related_workflow_ids`;
- supporting occurrences, evidence/message refs, and Parser note paths.

Required Markdown sections, in order:

1. `# Recurring Pattern`;
2. `## Assessment`;
3. `## Supporting occurrences`;
4. `## Parser conversation notes`;
5. `## Related question`;
6. `## Proposed workflows`;
7. `## Provenance`;
8. `## Human review notes`.

## Template: Workflow Candidate

Required type-specific frontmatter data:

- `workflow_id`, `workflow_version`, and `workflow_input_hash`;
- `source_pattern_id`;
- `assessment_id` and `assessment_status`;
- `execution_mode: proposal_only`;
- supporting occurrences, evidence/message refs, and Parser note paths.

The associated `ReviewedWorkflowProposal` is the export-ready aggregate. It
retains closed copies of the exact DiscoveryRequest, ScanSpec (including
dimensions, weights/taxonomy versions, constraints, and spec hash), and ScanRun
(including versions, hashes, counts, thresholds, and tie-breakers). It also
retains the reviewed-Core run hash, review provenance and status, complete
assessment, configured proposal-only workflow, supporting occurrences,
candidate IDs, pseudonymous conversations, evidence refs, message refs, and
canonical Parser note paths.

Each workflow evidence link records the exact `frozen_slice_id` and
`frozen_slice_hash`, `episode_id` and `episode_input_hash`, and `occurrence_id`
and `occurrence_input_hash`. Proposal validation resolves these references back
through the verified reviewed-Core run to the selected candidate and its
producer-owned `CandidateNoteLink`. The proposal copies no transcript, source
Parser identity, title, or mapping.

Required Markdown sections, in order:

1. `# Workflow Candidate`;
2. `## Status`;
3. `## Assessment`;
4. `## Steps`;
5. `## Inputs`;
6. `## Outputs`;
7. `## Constraints`;
8. `## Supporting evidence`;
9. `## Parser conversation notes`;
10. `## Related question and pattern`;
11. `## Provenance`;
12. `## Human review notes`.

Only `human_review_status`, `reviewed_at`, `review_labels`, and the content below
`Human review notes` are human-editable. Generated provenance, relations,
evidence, hashes, and configured workflow content are immutable.

## Relations and future wikilinks

CPF-internal Question → Pattern → Workflow relations target the future vault
structure:

- `50_Pattern_Forge/Questions/`;
- `50_Pattern_Forge/Patterns/`;
- `50_Pattern_Forge/Workflows/`.

A future writer may render these internal relations as Obsidian wikilinks after
validating their allowed root and actual note location.

Parser note paths are different. `CandidateNoteLink.relative_note_path` is a
canonical target relative to the Parser pack root, such as
`10_Conversations/...md`. The descriptor preserves that exact path; it does not
store a pre-rendered Markdown link. The future writer must calculate a link from
the actual CPF note location to the Parser note using explicitly authorized
roots. It must not copy the literal link from `candidate-review-preview`, whose
relative base differs.

At render time the writer must reject:

- absolute Parser paths;
- empty, dot, or `..` segments;
- backslashes, control characters, or non-Markdown targets;
- a path base or resolved target outside the explicitly allowed CPF and Parser
  roots;
- literal link reuse when the originating and destination note bases differ.

CPF already preserves exact `message_refs` separately. They remain traceable
evidence identities even when Parser conversation Markdown does not guarantee a
stable anchor for deep linking to an individual message. The writer must not
invent such anchors.

## Versioning and compatibility

- `contract_version` changes only for a logical compatibility break.
- Additive fields require a new contract version unless every v1 reader can
  safely reject or ignore them according to an explicitly published rule;
  current v1 models are closed and reject extras.
- Section removal/reordering, relation vocabulary changes, hash-payload changes,
  path-base changes, or changed absent/null semantics require a new version.
- Human edits never rewrite `generated_content_hash`; regeneration verifies the
  generated fields and preserves human-editable fields through a future,
  separately specified merge contract.
- A future writer must validate the descriptor contract and generated hash
  before producing Markdown.

The export writer, vault path-base configuration, physical note creation,
Obsidian synchronization, message anchors, and review round-trip are deliberately
outside this bridge tranche.

The bridge protects its own publication with a source snapshot before derivation
and two pre-publication revalidations. This is a bounded run-consistency check,
not a claim that CPF continuously monitors the reviewed-Core directory after the
bridge output has been published.
