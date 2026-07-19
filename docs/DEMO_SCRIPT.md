# Demo script — target 2:45

This is a production target, not a substitute for the final public YouTube video.

| Time | Narration and action |
|---|---|
| 0:00–0:18 | Explain that useful methods are buried across 2,004 audited conversations. |
| 0:18–0:35 | Identify the pre-existing Parser and its 89,101 evidence-backed message records. |
| 0:35–0:58 | Show the offline corpus-wide Atlas: no question, every conversation analyzed, diagnostic candidates and exploratory clusters. |
| 0:58–1:18 | Show the explicit local-only CorpusAnalysisApproval and complete frozen synthetic corpus. |
| 1:18–1:42 | Show episodes, comparable occurrences, one recurring pattern, and exact evidence lineage. |
| 1:42–2:02 | Show deterministic assessment route, rationale, uncertainty, and no provider call. |
| 2:02–2:28 | Show the configured `draft_instruction` WorkflowCandidate proposal and occurrence IDs on its step. |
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

Click **Run synthetic corpus discovery** once. Show the six counters and move
through the five tabs. Emphasize diagnostic Atlas ranking, exact evidence
lineage, deterministic hashes, configured `proposal_only` steps, and the
explicit `not approved` boundary. Stop the server after the bounded demo.
