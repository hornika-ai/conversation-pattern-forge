# Security and conversational data safety

Private OpenAI exports, Parser packs, identity mappings, and unapproved provider captures remain physically outside the repository. There are no symlinks to those systems.

## Execution lanes

The Public Build Lane uses synthetic or explicitly approved data and is the only lane permitted in the Codex `/feedback` session, public CI, repository examples, and video.

The Private Validation Lane is opt-in, uses an external path, emits aggregate counts and pseudonymous IDs only, and runs in a separate private session. It never feeds the public demo directly.

## Required controls

- deny-by-default `.gitignore`;
- public dataset manifests with post-redaction hashes;
- `safe_demo_mode` enabled by default;
- provider payload approval gate;
- logs limited to pseudonymous IDs, versions, counts, statuses, and post-redaction hashes;
- `scripts/check_no_private_data.py` before commit, publication, video capture, and submission;
- public CI runs only `tests/public`.

## Incident response

If private data is staged or committed:

1. stop immediately and do not push;
2. remove it from Git tracking without treating deletion from the working tree as sufficient;
3. audit the complete repository history;
4. rewrite history or recreate the repository if the data entered history;
5. rotate any exposed secret immediately;
6. rerun the full anti-leak scanner and security tests;
7. resume only after human review confirms the incident is contained.

Before `/feedback`, inspect the transcript and tool outputs for names, paths, secrets, excerpts, identifiers, and private pack content. Submit the session only if the Public Build Lane remained clean.
