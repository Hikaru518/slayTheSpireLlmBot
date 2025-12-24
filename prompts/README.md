# Prompt templates (runtime)

This folder contains **runtime prompt templates** consumed by `prompt_engine.py`.

Design goals:
- Keep **static instructions stable** (KV-cache friendly).
- Allow **scene-specific customization** without making `prompt_engine.py` unmaintainable.

## Template features

### Includes

Use:

`{{include: relative/path/to/file.md}}`

Paths are resolved **relative to the including file**.

### Variables

Use:

`{{var:some_name}}`

Variables are substituted by `PromptEngine` at render time.


