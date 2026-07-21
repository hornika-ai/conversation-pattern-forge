# Demo script — target 2:45

This is a production target, not a substitute for the final public YouTube video.

| Time | Narration and action |
|---|---|
| 0:00–0:18 | State the product problem: useful ways of working are buried across conversation history and are difficult to review as repeatable evidence. |
| 0:18–0:35 | Identify the official public synthetic Parser V1.4 demo pack as the source for this run; explain that CPF validates and reads it without calling a provider. |
| 0:35–0:58 | In the default question-reviewed mode, choose an approved synthetic question and show its one deterministic ranking. |
| 0:58–1:18 | Explicitly inspect, classify, and select both synthetic candidates, then separately approve local analysis. |
| 1:18–1:42 | Show reviewed-Core Episodes, comparable occurrences, and the links to the matching Parser notes. |
| 1:42–2:02 | Show the recurring pattern and deterministic assessment route, rationale, uncertainty, and no provider call. |
| 2:02–2:28 | Show the configured `draft_instruction` WorkflowCandidate proposal, occurrence IDs, and unresolved workflow-review status. |
| 2:28–2:45 | State the stopping boundary: no workflow approval, skill, provider, promotion, or external write. |

The narration must state which parts were built during Build Week, how Codex was used, and whether GPT-5.6 was live, replayed from an authentic capture, or not used in the shown path.

The current corpus-wide CLI is a synthetic deterministic demonstration. Its
WorkflowCandidate step is generated from a versioned local template, not by a
model and not as a claim of automatic workflow discovery or approval.

Run the read-only UI locally without opening a browser automatically:

```bash
PYTHONPATH=src .venv/bin/streamlit run \
  src/conversation_pattern_forge/ui/streamlit_app.py \
  --server.headless true
```

Use the default **Question-reviewed workflow** mode. Click **Find candidate
conversations**, then use **Review conversation** to navigate without recording
an event. In Review, **Read evidence** records the explicit inspection; classify
each candidate, include the supporting conversations, and confirm the comparison
set as a distinct local-analysis approval. Move through **Question → Candidates →
Review → Pattern → Workflow** as the human journey, while the separate **Analysis
lineage** status shows the real boundaries from the validated Parser pack and
DiscoveryRequest through the review ledger, reviewed-Core, FrozenEvidenceSlice,
Episodes, ComparableOccurrences, PatternAssessment, and conditional
WorkflowCandidate. Open traceability only after the product result is clear.
Keep the compact source line visible: before the run it says the public demo pack
will be prepared after the action; afterward it reports the verified corpus size
from the run and its read-only status. Keep the analysis status below the active
task so the jury sees the useful action or result first.
Emphasize that the ranking ran once, Parser note targets were validated and shown
as pack-relative references, and the workflow remains configured,
`proposal_only`, and not approved. The **Advanced diagnostics** mode remains a
separate five-tab read-only demonstration. Stop the server after the bounded
demo.
