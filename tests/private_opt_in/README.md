# Private V5 integration tests

These tests are disabled unless `RUN_PRIVATE_PACK_TESTS=1` and `PRIVATE_PARSER_PACK_PATH` points outside the repository. They count JSONL records without printing payloads. Public CI runs only `tests/public` and cannot collect this directory.
