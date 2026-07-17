# Parser-shaped public record contract

## Status and scope

Contract version: `parser-shaped-public/1.0.0`

Adapter version: `parser-shaped-public-adapter/1.0.0`

This repository-owned contract exists to exercise a record-level public vertical
slice without accessing a private pack. The public repository does not establish
the exact Parser V5 filenames, fields, null semantics, role vocabulary, ordering
rules, or pack manifest. Consequently, this contract is **Parser-shaped**, not a
claim of exact Parser V5 compatibility. Its fixture is generated synthetic data;
it is not anonymized personal data.

## Pack layout

The adapter accepts one ordinary directory containing:

- `manifest.json`;
- `conversation_records.jsonl`;
- `message_records.jsonl`.

The directory and all required files must exist and must not be symlinks. The
manifest declares the two exact filenames, record counts, source class,
contract/schema identifiers, and SHA-256 hashes of both JSONL files. The public
adapter accepts only `source_class: synthetic` with
`approval_status: synthetic_fixture`.

## Conversation record

Each nonblank JSONL line is one JSON object. Additional fields fail closed.

| Field | Required | Contract |
|---|---:|---|
| `conversation_id` | yes | unique; characters limited to letters, digits, `.`, `_`, and `-` |
| `position` | yes | non-negative integer, globally unique and contiguous from zero |
| `created_at` | no | ISO 8601 date-time string |

Every declared conversation must have at least one message.

## Message record

Each nonblank JSONL line is one JSON object. Additional fields fail closed.

| Field | Required | Contract |
|---|---:|---|
| `message_id` | yes | globally unique; characters limited to letters, digits, `.`, `_`, and `-` |
| `conversation_id` | yes | exact ID of a declared conversation |
| `role` | yes | `user` or `assistant` |
| `content` | yes | non-empty string |
| `position` | yes | non-negative integer, unique per conversation and contiguous from zero |
| `created_at` | no | ISO 8601 date-time string |

Records are reconstructed by numeric position, not JSONL file order. Duplicate
IDs, orphan messages, unsupported roles, invalid or gapped positions, blank
lines, invalid UTF-8/JSON, count mismatches, and hash mismatches are errors.

## Generic corpus and evidence identity

The adapter returns immutable source-neutral corpus objects. Their `source_class`
is explicit input provenance and is not forced to `synthetic` by the generic
model. The public adapter itself remains synthetic-only.

Every generic message exposes this deterministic evidence reference:

```text
evidence://{conversation_id}/{message_id}
```

The resolver succeeds only when a reference matches exactly one message. Zero or
multiple matches raise `EvidenceResolutionError`. Resolving a reference is a read
operation and never marks a candidate inspected.

## Read-only and fail-closed guarantees

The adapter hashes all required files before reading records and again before
returning. A changed file aborts the load. It does not write into the input pack,
create a pseudonym map, infer approval, or call a provider. The private adapter
entry remains nonfunctional and reports that the Private Validation Lane is not
ready.

## Remaining V5 gap

Before exact V5 compatibility can be claimed, a separate private-lane session
must compare this public contract against an authoritative, non-payload V5 schema
or documentation, implement any required field/ordering/null/role translations,
and verify the adapter without moving identities or content into this repository.
That work is outside this public vertical slice.
