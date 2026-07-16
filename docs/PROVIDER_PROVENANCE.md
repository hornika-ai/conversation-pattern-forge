# Provider provenance

The UI must always identify one provider mode:

- Live OpenAI;
- Captured OpenAI replay;
- Synthetic fixture.

A real replay preserves the input contract hash, prompt and schema versions, model, parameters, response identifier when available, original structured output, capture date, and approval status. Compatibility failure is explicit; the system does not silently fall back to another capture.

Synthetic fixtures carry no OpenAI model or response identifier and must state that they are synthetic. The implemented deterministic assessment fixture performs no provider call and cannot be presented as model output. `openai_live` may receive only a minimal, redacted slice explicitly approved for model processing. Live and captured-replay providers remain unimplemented.
