# Conversation Pattern Forge

Conversation Pattern Forge is an autonomous OpenAI Build Week lab that maps work signals in audited conversation exports, lets a human inspect and approve a corpus, and prepares reviewed workflows and optional skill candidates for controlled promotion.

## Implemented deterministic milestones

The Public Build Lane now implements a deterministic CLI-level Corpus Atlas slice over five synthetic conversations. It provides canonical serialization for `DiscoveryRequest`, `ScanSpec`, and `ScanRun`; an offline lexical index; guided signal extraction; inspectable candidate scoring; deterministic exploratory clustering; human drill-down state; separate corpus permissions; and a reproducible `FrozenEvidenceSlice` with candidate → cluster → approval lineage.

The next bounded Core milestone consumes only that checked-in `FrozenEvidenceSlice`. It extracts message-bounded `Episode` objects from explicit user intentions and normalizes them into pattern-independent `ComparableOccurrence` objects. Context-only approved conversations remain visible but do not fabricate episodes.

The third deterministic milestone compares eligible occurrences with versioned feature weights, lightweight TF-IDF, explicit structural agreements, a required shared guided gesture, and policy thresholds. It emits `RecurringPattern` only when at least two distinct conversations qualify and preserves every pairwise score and exclusion reason for inspection.

The fourth milestone creates versioned `PatternAssessment` proposals with Pydantic validation and offline synthetic rules. Every assessment exposes its rule checks, supporting evidence IDs, input hash, uncertainties, and synthetic provenance. A `workflow` route remains a proposal only and does not create or approve a workflow.

The implementation deliberately stops before WorkflowCandidate, human review state, skill eligibility/candidates, functional promotion, Action Preview, live or replay providers, or Streamlit. Schema examples for those later components validate contracts only and are not runtime results.

## System boundaries

The pre-existing forensic Parser remains the source of evidence. This lab does not import or modify its code. Obsidian, LLM Wiki, MiniVault, Morpheiai, WorkspaceIA, Threadfield, and `_AIProjects` are references or future destinations only; this repository never writes to them during the MVP.

## Public Build Lane

The default path uses only synthetic or explicitly approved fixtures. It requires no private Parser pack, network connection, or OpenAI API key.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pip check
.venv/bin/python scripts/check_no_private_data.py
PYTHONPATH=src .venv/bin/python -m pytest -q tests/public
PYTHONPATH=src .venv/bin/python -m conversation_pattern_forge.milestone --check-fixtures
PYTHONPATH=src .venv/bin/python -m conversation_pattern_forge.core_milestone --check-fixtures
PYTHONPATH=src .venv/bin/python -m conversation_pattern_forge.pattern_milestone --check-fixtures
PYTHONPATH=src .venv/bin/python -m conversation_pattern_forge.assessment_milestone --check-fixtures
```

The milestone commands read only `fixtures/synthetic` and versioned local configuration, print deterministic hash summaries, and fail if checked-in public artifacts differ from a fresh render. They perform no network or provider call and require `safe_demo_mode` to remain enabled.

The project environment uses Python 3.12. Do not install the `live` extra during the offline milestones; it is reserved for a separately authorized provider preflight.

Supported platform for the Build Week demo: Python 3.11+ on macOS or Linux. Windows is not yet validated.

## Provider modes

- `openai_live`: future optional live integration, requiring a separate credential decision and explicit model-processing approval.
- `captured_openai_replay`: future replay of an authentic, redacted, approved provider capture.
- `synthetic_fixture`: offline test data that does not claim OpenAI provenance.

No live or captured-replay provider is implemented or called by this milestone.

## Private Validation Lane

Private tests are opt-in and require an external pack path. They are excluded from public CI and must not be run in the Codex session submitted through `/feedback`.

```bash
RUN_PRIVATE_PACK_TESTS=1 PRIVATE_PARSER_PACK_PATH=/external/path pytest -q tests/private_opt_in
```

Do not place private data inside this repository, even temporarily.

## Build Week provenance

Pre-existing work includes the Parser and the referenced knowledge-system experiments. New Build Week work begins after 13 July 2026 and lives in this repository. User decisions, Codex contributions, and any real GPT-5.6 use must be documented separately and truthfully. A synthetic fixture is never evidence of GPT-5.6 use.

See `docs/IMPLEMENTATION_HANDOFF.md` for the next implementation thread, `docs/SECURITY.md` for data safety, and `docs/SUBMISSION_CHECKLIST.md` for the Devpost path.
