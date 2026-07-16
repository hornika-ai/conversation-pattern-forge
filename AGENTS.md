# AGENTS.md — Conversation Pattern Forge

This repository is the autonomous OpenAI Build Week lab for Conversation Pattern Forge.

## Current phase

The repository is a scaffold. Implement only work explicitly authorized by the user. Do not infer permission to read private Parser packs, call OpenAI, publish a repository, submit to Devpost, install a skill, or write to another system.

## Hard boundaries

- The Public Build Lane uses synthetic or explicitly approved data only.
- Private Parser packs and identity mappings stay outside this repository.
- Never create symlinks to Parser, Obsidian, WorkspaceIA, MiniVault, Morpheiai, LLM Wiki, Threadfield, or `_AIProjects`.
- External destinations are preview-only. No automatic writes or promotion.
- `safe_demo_mode` is on by default.
- Do not log conversation payloads, personal titles, names, prompts, absolute paths, or provider responses containing private data.
- Never present a synthetic fixture as an OpenAI response or a replay as a live call.

## Before every commit

Run:

```bash
python3 scripts/check_no_private_data.py
pytest -q tests/public
git diff --check
```

Private integration tests require both `RUN_PRIVATE_PACK_TESTS=1` and an external `PRIVATE_PARSER_PACK_PATH`. They must run in a separate private Codex session and never in public CI or the `/feedback` session.

## Implementation order

Follow `docs/IMPLEMENTATION_HANDOFF.md`. Preserve the separation between Corpus Atlas, Pattern Forge Core, and Promotion Bridge. Update `docs/BUILD_WEEK_LOG.md` as functionality becomes real.
