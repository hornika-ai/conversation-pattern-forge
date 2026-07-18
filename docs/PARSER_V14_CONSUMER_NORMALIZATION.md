# Parser V1.4 consumer normalization

## Contract pin and decision

CPF consumes the public contract bundle `openai-obsidian-pack-v1.4`, version
`1.0.2`, generated from Parsing commit
`21605d162220d4658b23de30077d52cd79237ffb`, which retains the
conversation-scoped message-identity contract and publishes the conversation
note locator relation. Its pinned
`contract-manifest.json` SHA-256 is
`94e535b7a6255e531a2cde34bb42eb7c544efa6d0a4e404bbd815525016192bc`.
The consumer review decision was **B. NORMALIZATION LAYER REQUIRED**.

The complete public bundle is snapshotted under
`contracts/upstream/parser/openai-obsidian-pack-v1.4/`; its adjacent provenance
record contains no local checkout path. Tests verify the manifest and every
declared bundle hash without reading an upstream repository.

## Reader boundary

The reader accepts a plain pack root containing `90_Evidence/`. It applies
`pack-layout.json`, validates the V1.4 pack manifest and the closed conversation,
message, and asset-link envelopes, then applies the published inter-file
invariants. Missing or extra evidence files, unknown envelope fields, duplicate
IDs, invalid conversation or asset relations, inconsistent counts, symlinks,
schema drift, invalid JSON/JSONL, or concurrent mutation fail closed. Message
identity is conversation-scoped: non-null IDs resolve by
`(conversation_id, message_id)`; nullable IDs fall back to the unique
`(conversation_id, node_id)` pair. Reuse across conversations is diagnostic-only,
but a duplicate scoped pair is rejected.

Parser `parent_id` and `child_ids` preserve source mapping-node references;
they are not guaranteed foreign keys to `messages.jsonl`. The readable V1.4
surface does not expose the complete mapping-node index, so CPF cannot distinguish
an existing `message=null` node from a reference absent from the complete source
mapping. Reader version `parser-pack-v14-reader/1.3.0` therefore preserves these
raw references internally without imposing message-row membership.

The same reader consumes `pack_manifest.navigation.conversation_note_locator`.
For `emitted`, it requires the exact producer path
`40_Views/conversation_note_locators.jsonl`, closed records, exact conversation
coverage, unique paths, matching counts, controlled POSIX-relative Markdown
targets, and plain non-symlink files. For `not_emitted`, path and count must be
`null` and zero and the locator file must be absent; note resolution then fails
with an explicit unavailable state. Parser remains authoritative for the
pairwise note-frontmatter binding, so CPF does not rescan frontmatter or derive
filenames. The locator and note bytes remain excluded from evidence and Atlas
hashes.

At the pack root, `00_Home.md` is accepted as the producer's optional Obsidian
navigation artifact. It is not opened by the reader and does not participate in
the evidence fingerprint or derived Atlas hashes. Other undeclared root entries,
directories using that filename, and symlinks remain rejected.

Every required evidence file is hashed before and after the operation. Five
record surfaces are parsed:

- `90_Evidence/pack_manifest.json`;
- `90_Evidence/conversations.jsonl`;
- `90_Evidence/messages.jsonl`;
- `90_Evidence/asset_links.jsonl`.
- `40_Views/conversation_note_locators.jsonl`, only when declared `emitted`.

The reader never opens copied payloads under `20_Files/` and never writes into
the pack.

## Exact projection

| Parsing V1.4 surface | CPF surface | Rule |
|---|---|---|
| `conversation_id` | internal `SourceIdentity`; derived corpus conversation ID | Source ID is retained internally, never claimed as pseudonymous. |
| `created_at`, `updated_at` | nullable conversation timestamps | Canonical order is `(created_at or "", source conversation_id)`. |
| `message_count` | `declared_message_count` | Must equal all JSONL messages, branches included. |
| `node_id` | internal source node plus message-identity fallback | Mandatory and unique per conversation. |
| nullable `message_id` | internal source message identity | Corpus message ID uses `message_id`, else `node_id`. |
| `parent_id`, `child_ids` | normalized corpus branch references | Emitted-message targets retain their CorpusMessage IDs. Other targets receive deterministic conversation-scoped `corpus-mapping-node-ref-*` IDs; no branch is dropped or rewritten. |
| open/null `author_role` | open/null corpus role | Only exact `user` can create human intent. |
| open/null `content_type` | open/null corpus content type | No vocabulary whitelist is imposed. |
| `text` | corpus message content | Empty is valid; only non-empty text yields index tokens. |
| `non_text_parts`, `raw_metadata` | opaque in-memory evidence | Preserved, never tokenized or logged; aggregate serialization exposes only a hash. |
| asset-link relation/status/provenance | `CorpusAssetObservation` | Structured relation is retained without reading or indexing payloads. |

## Identity and privacy status

The public fixture's Parser IDs are synthetic, but the contract itself provides
no pseudonymization. CPF therefore distinguishes source identity, deterministic
corpus identity, and resolvable evidence references. Candidate artifacts retain
the historical `pseudonymous_conversation_id` field only for schema compatibility;
on this route it contains the derived corpus ID and is paired with
`identity_kind: corpus_identity_not_pseudonymous`. No source ID is placed there.

`PseudonymousIdentity` remains explicitly `not_implemented`. There is no private
mapping, private command, private output, approval, or implied authorization in
this milestone.

Normalizer version `parser-pack-v14-normalizer/1.2.0` domain-separates opaque
branch references from conversation, message, and asset identities. The same
source target in one conversation yields the same opaque reference whether used
as parent or child; reuse in another conversation yields a different reference.
Raw source node IDs are not serialized into public corpus or Atlas artifacts.
An opaque reference does not create a phantom `CorpusMessage` and is not an
`EvidenceRef`. CPF makes only the bounded observation that its target is not
present on the message surface; it does not label the target structural, missing,
orphan, or malformed.

## Public route and stopping point

The public runner accepts `--format openai-obsidian-pack-v1.4`, compiles the
question into `ScanSpec`, builds the lexical Atlas, ranks candidates, clusters
them exploratorily, resolves normalized message evidence, and initializes
drill-down at `inspection_required`. It emits exactly eight public artifacts and
stops before approval or Pattern Forge Core.

The older `parser-shaped-public/1.0.0` adapter remains a regression-only public
contract and is not presented as Parser V1.4. No private pack has been tested and
**PRIVATE RETRIEVAL VALIDATION remains non-executed**.
