# Demo script — target 2:45

This is the canonical English narration and recording path for the final public
YouTube video. Keep the finished video strictly under three minutes.

| Time | Screen action | Exact narration |
|---|---|---|
| 0:00–0:18 | Show the Conversation Pattern Forge title and the five-step journey. | Your best ways of working with AI are buried in your conversation history. Conversation Pattern Forge finds the methods that recur, shows the evidence, and turns them into reusable workflow proposals. |
| 0:18–0:38 | Keep the Question screen visible. Briefly show the source label. | Before Build Week, I had already parsed my archive of 2,004 conversations into structured notes. This public demo uses a safe synthetic Parser V1.4 pack, so no personal conversation content is shown. |
| 0:38–0:58 | Choose **Find reusable prompt drafting workflows**, then click **Find candidate conversations**. Show the two candidate cards. | I choose a focused question. The real local pipeline creates one deterministic ranking and returns two possible matches. Nothing is inspected, selected, or approved automatically. |
| 0:58–1:28 | For each candidate: **Review conversation** → **Read evidence** → **Yes, it supports the question** → **Include in comparison**. Then click **Confirm comparison set**. Cut loading and repeated pauses. | For each conversation, I explicitly read the evidence, decide whether it supports the question, and include it in the comparison. The Parser note reference keeps the result connected to its source. I then confirm the comparison set. This approves local evidence analysis; it does not approve a workflow. |
| 1:28–1:53 | Open **Pattern**. Show **What repeats**, the two supporting conversations, and the assessment limits. | Conversation Pattern Forge now compares evidence across conversations. It creates a recurring pattern only when at least two reviewed conversations support the same structure. Here, the shared instruction-drafting gesture is visible, together with its evidence and uncertainties. |
| 1:53–2:15 | Click **View workflow result**. Show the proposal badge, summary, sequence, and evidence. | From that recurring pattern, the system creates a configured workflow proposal. It remains proposal-only: it is traceable and reviewable, but it is not automatically approved, installed, exported, or executed. |
| 2:15–2:40 | Keep the Workflow screen visible; optionally show the closed Analysis lineage panel once. | Codex was my development environment and partner throughout Build Week. Using GPT-5.6 Sol with high reasoning, I designed, implemented, tested, and documented this product slice. GPT-5.6 does not analyze the conversations shown here; the application runtime is local and deterministic. |
| 2:40–2:50 | Return to the product result or title. | Conversation memory remembers what you said. Conversation Pattern Forge discovers how you repeatedly get work done. |

## Recording truth boundaries

- GPT-5.6 Sol was used through Codex during development, not as the runtime
  PatternAssessment or WorkflowCandidate provider.
- The displayed source is the public synthetic Parser V1.4 demo pack, not the
  private 2,004-conversation archive.
- The workflow is configured, `proposal_only`, and unapproved.
- No skill, provider call, promotion, vault write, or external write occurs in
  the recorded path.

The current corpus-wide CLI is also a synthetic deterministic demonstration. Its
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
