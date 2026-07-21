# Implementation handoff

## Current state

The repository now contains deterministic public Atlas/Core milestones, the reviewed-Core boundaries, and both corpus-wide and question-reviewed synthetic paths through proposed WorkflowCandidates. The primary read-only Streamlit demonstration presents **Question → Candidates → Review → Pattern → Workflow** as the human review journey, not as the complete execution pipeline. One compact native navigation control leads with the current task. A separate compact analysis status, placed after that content and expanded only on demand, exposes the real boundaries from the validated Parser pack through canonical ranking, append-only review, explicit local evidence approval, reviewed-Core, Core derivation, separate assessment, conditional workflow proposal, and read-only projection. The source label is truthful before materialization and reports the verified run conversation count afterward. The demo materializes an external deterministic copy of the official Parser V1.4 public snapshot only after user action, accepts only a closed public-synthetic question choice, executes one question-driven ranking, records explicit review actions, and passes the verified completed reviewed-Core run directly into the existing Pattern/Assessment/Workflow bridge. Human-readable summaries lead each screen; exact tokens and technical provenance are retained in closed traceability panels. View navigation does not mutate the ledger, and changing/resetting the question starts a distinct synthetic session without rewriting the prior one. Parser targets are validated against the materialized pack and displayed as copyable relative references, not page-relative hyperlinks. The secondary **Advanced diagnostics** mode remains the same question-free corpus-wide projection. Reviewed-Core mutations retain their transaction, lock, hash-chain, and compare-and-swap guarantees. The bridge still emits logical `cpf-obsidian-note-v1` descriptors but the demo performs no bridge file publication or vault write. Providers, workflow approval, skills, functional promotion, the Obsidian writer, and Action Preview remain unimplemented.

## Canonical product chain

```text
ForensicEvidence → local corpus scan → work signals → ConversationCandidate
→ CandidateCluster → human drill-down → CorpusApproval → FrozenEvidenceSlice
→ Episode → ComparableOccurrence → RecurringPattern
→ VersionedPatternAssessment → conditional WorkflowCandidate
→ ReviewDecision → ApprovedWorkflow → SkillEligibilityCheck
→ OptionalSkillCandidate → separate ReviewDecision → NeutralExport
→ PromotionPlan + RoutePacket + TargetProjection → PromotionPreview
→ bounded ActionPreview only if stable
```

## Non-negotiable decisions

- V5 is the only MVP Parser boundary; do not import Parser code or read private data in the public thread.
- Corpus Atlas is a lightweight hybrid scan: guided taxonomy, lexical index, structural signals, cooccurrences, distinctive terms, and `unmapped`.
- User messages define Intent Atlas; assistant text alone cannot establish human intent.
- ComparableOccurrence is independent of any pattern.
- Recurrence requires at least two distinct conversations and exports weights, thresholds, versions, and tie-breakers.
- Primary routes are `workflow`, `non_workflow`, and `unknown`; facets are descriptive only.
- ReviewDecision is append-only and version-targeted.
- SkillCandidate requires an approved workflow and positive eligibility check, then receives a distinct review.
- Promotion is preview-only and cannot write to another system.
- Provider labels are live, authentic captured replay, and synthetic fixture. Never blur them.
- `safe_demo_mode` stays on by default.

## First implementation slice

1. Validate all schemas against representative synthetic objects.
2. Implement ScanSpec and ScanRun serialization.
3. Implement deterministic indexing and candidate scoring on `fixtures/synthetic`.
4. Prove user-intent weighting and keyword-only rejection in tests.
5. Add CandidateCluster, drill-down state, and CorpusApproval.
6. Freeze a synthetic evidence slice before implementing episode extraction.

Do not start with Streamlit or the live provider. The first milestone is a deterministic CLI-level path that passes public tests and the anti-leak scanner.

## Corpus-wide public runner

The added parallel entrypoint is
`conversation_pattern_forge.corpus_discovery_pipeline`. It consumes only the
supported synthetic Parser-shaped pack, requires `CorpusAnalysisApproval` for
all conversations, and derives diagnostic Atlas candidates/clusters without a
question. The entire approved pack—not a top-ranked subset—flows in memory
through freeze, Episodes, Occurrences, Patterns, Assessments, and configured
proposal-only WorkflowCandidates. The next product boundary is a distinct
version-targeted human `ReviewDecision`; do not infer approval or continue into
SkillCandidate.

## Thread and provenance discipline

Develop most functional core work in one identifiable safe Public Build Lane Codex thread. Update `BUILD_WEEK_LOG.md` after each verified milestone. Do not invent the `/feedback` Session ID. Use a separate private session for any later V5 validation.

## Deadline

Feature freeze is the evening of 19 July 2026. The final video is produced on 20 July. No new features on 21 July. Consult `DEADLINE_AND_FALLBACKS.md` before expanding scope.

## Required checks before handoff completion

```bash
python3 scripts/check_no_private_data.py
PYTHONPATH=src pytest -q tests/public
git diff --check
git status --short --branch
```

---

## Post-scaffold addendum — confirmed operational decisions

This addendum completes the original handoff without replacing its architecture or expanding the first implementation slice.

### Verified scaffold snapshot

At scaffold completion:

- the local repository existed on branch `main`;
- no commit, staged file, remote, push, or Devpost project existed;
- 31 public tests passed;
- the private opt-in test was skipped by default;
- the anti-leak scanner passed on 138 files;
- no private pack, personal data, network call, OpenAI call, or external-system write occurred;
- `openai_live` remained deliberately non-executable.

Re-run the required checks before assuming that this snapshot is still current. Do not present scaffold placeholders as implemented product features.

### Dedicated Codex project and model

- Open the new implementation thread directly at the root of the `conversation-pattern-forge` lab.
- Read `AGENTS.md` and this handoff; do not reconstruct the architecture from old conversation history.
- Use **GPT-5.6 Sol** with **High** reasoning for the main implementation thread.
- Verify the active model and repository with `/status` before starting.
- Keep the majority of core implementation in this identifiable thread so it can later provide the required `/feedback` Session ID.
- Terra may be used later for narrow mechanical tasks, but do not fragment the core build across many sessions.
- The Codex model used to build the project is distinct from the optional application runtime provider.

### Public Build Lane and private validation

The main implementation thread is the safe **Public Build Lane**. It may use only:

- synthetic fixtures;
- explicitly approved public fixtures;
- fictitious identifiers and paths;
- approved, redacted provider fixtures with preserved provenance.

It must never read, display, copy, summarize, or log:

- the raw OpenAI export;
- a personal Parser pack;
- private conversation text or titles;
- real conversation or message identifiers;
- pseudonym mapping tables;
- private approval manifests;
- personal absolute paths;
- secrets, credentials, or unapproved provider captures.

Any later V5 validation belongs to a separate **Private Validation Lane** session. That session:

- is explicitly opt-in;
- is never attached to `/feedback`;
- is never required by public CI;
- receives its input path from outside the repository;
- never publishes raw material to Git, a provider, the public demo, or the video.

Do not claim irreversible anonymization. Apply minimization, pseudonymization, redaction, approval, and private/public separation.

Keep these approvals distinct:

- `approved_for_local_analysis`;
- `approved_for_model_processing`;
- `approved_for_public_demo`;
- `approved_for_repository`.

Approval for local analysis does not imply approval for model processing, publication, or repository use.

### Git, logs, providers, and feedback safety

- Keep every private source and derived private output physically outside the repository.
- Do not create symlinks to private data.
- Do not weaken `.gitignore`, the anti-leak scanner, CI collection rules, or fixture boundaries.
- Compute public hashes only after redaction, not directly from raw personal text.
- Logs may contain safe metadata, counters, versions, statuses, and post-redaction hashes only.
- If private data is staged or committed, stop immediately, do not push, and follow `docs/SECURITY.md`.
- Do not inspect or request `OPENAI_API_KEY` during the first milestone.
- `openai_live` requires a separate authorization for credentials, model access, cost, and provider-safe inputs.
- Build Week Codex credits are not an application API budget.
- Keep `synthetic_fixture`, authentic `captured_openai_replay`, and `openai_live` visibly distinct.
- Do not run `/feedback` yet. Near completion, audit the transcript and tool output before attaching the session.

### Clarification of the first milestone

The six steps in the original First implementation slice remain the complete scope of the next turn.

The milestone must prove that:

- identical synthetic inputs and versioned configuration produce identical outputs and hashes;
- human intent comes from user messages;
- assistant-only or keyword-only evidence cannot establish a reusable workflow signal;
- scores, weights, thresholds, versions, evidence references, and tie-breakers are inspectable;
- each approved synthetic conversation originates from a candidate and cluster;
- the frozen evidence slice contains five approved synthetic conversations;
- public tests and the anti-leak scanner pass offline.

Stop after this milestone. Do not continue automatically into episodes, Streamlit, providers, workflow, skill, promotion, or Action Preview.

Do not manually select five real conversations. The real five-conversation corpus must later result from the full private scan, human drill-down, explicit approvals, redaction, and publication gates.

### Devpost and Build Week requirements

- Recommended category: **Work & Productivity**. Final selection remains a human decision.
- Distinguish pre-existing Parser and system work from Build Week implementation in the README, Build Week log, and commit history.
- Update `BUILD_WEEK_LOG.md` after every verified milestone.
- The final public YouTube video must be strictly under three minutes; target 2:40–2:50.
- Its voiceover must explain what was built and how Codex and GPT-5.6 were used.
- Judge-facing materials must be in English or include a complete English translation.
- The working public synthetic product slice, judge-facing README, Devpost
  description, and `/feedback` Session ID are complete. Repository access,
  license or private-sharing decision, public YouTube video, form completion,
  and final Devpost submission remain human-controlled release gates.
- No new feature may be added after feature freeze on 19 July evening.

### Decisions reserved for the user

Do not decide these silently:

1. Public repository with a license, or private repository with judge access.
2. Whether and when to authorize a real GPT-5.6 API capture and its external cost.
3. Which real conversations, if any, receive each analysis, model-processing, demo, and repository approval.

### Required report after the first milestone

Return:

1. files changed;
2. functionality actually implemented;
3. tests and security checks with exact results;
4. deterministic outputs produced from synthetic fixtures;
5. Git status and confirmation that no private source was accessed;
6. documentation updated;
7. limitations, deviations, or risks;
8. the precise recommended next milestone.

Do not claim that the full MVP is complete.

### Start instruction for the new thread

```text
Read AGENTS.md and docs/IMPLEMENTATION_HANDOFF.md. Confirm the active repository root and model with /status, then run the existing public tests and anti-leak scanner. Implement only the original First implementation slice on fixtures/synthetic. Stay in the Public Build Lane: do not access a private Parser pack, do not activate openai_live, do not request credentials, do not write to external systems, and keep safe_demo_mode enabled. Use GPT-5.6 Sol with High reasoning. Stop after the verified milestone report and wait for human review before continuing.
```
