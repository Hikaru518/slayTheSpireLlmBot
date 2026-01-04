### Replay LLM Request (debug tool)

This folder contains small helper scripts. The main one for debugging traces is:

- `scripts/replay_llm_request.py`: replay an LLM call from pasted trace `events.jsonl` lines.

### Prerequisites

- **Python**: use the same environment as the project
- **Env var**: set `STS_LLM_API_KEY` (this tool reads API key from env only)

### Usage (paste JSONL into stdin)

1) Copy the two JSONL lines from your run’s `events.jsonl`:
- The `routing_selected` line for the request you want to replay
- The `prompt_rendered` line that contains `prompt_path`

2) Run the script and paste the lines into stdin:

```bash
python scripts/replay_llm_request.py --run-dir trace_runs/20260104-183937-run_9e995f48
```

Then paste (example):

```json
{"type":"routing_selected","provider":"deepseek","model":"deepseek-reasoner","base_url":"https://api.deepseek.com/v1","payload":{"temperature":0.2,"max_tokens":40000,"timeout_seconds":240.0}}
{"type":"prompt_rendered","prompt_path":"blobs/prompt_plan_ff79e123_00004.md"}
```

End stdin (Windows PowerShell): `Ctrl+Z` then Enter  
End stdin (bash): `Ctrl+D`

### Usage (no stdin; pass routing + prompt paths directly)

If you don’t want to paste JSON into stdin, you can pass the routing event as JSON and the prompt file path directly.

PowerShell example:

```powershell
$env:STS_LLM_API_KEY="你的key"
python .\scripts\replay_llm_request.py `
  --routing-json '{"type":"routing_selected","provider":"deepseek","model":"deepseek-reasoner","base_url":"https://api.deepseek.com/v1","payload":{"temperature":0.2,"max_tokens":40000,"timeout_seconds":240.0}}' `
  --prompt-path trace_runs/20260104-172648-run_4646b1c9/blobs/prompt_plan_e88cea44_00028.md
```

If your `--prompt-path` is a relative `blobs/...` path from a trace run directory, add `--run-dir`:

```powershell
python .\scripts\replay_llm_request.py `
  --routing-json '{"type":"routing_selected","provider":"deepseek","model":"deepseek-reasoner","base_url":"https://api.deepseek.com/v1","payload":{"temperature":0.2,"max_tokens":40000,"timeout_seconds":240.0}}' `
  --run-dir trace_runs/20260104-172648-run_4646b1c9 `
  --prompt-path blobs/prompt_plan_e88cea44_00028.md
```

You can also provide a file that contains a routing_selected JSON object (or a JSONL file that contains routing_selected lines):

```powershell
python .\scripts\replay_llm_request.py --routing-file .\some_events.jsonl --prompt-path trace_runs/20260104-172648-run_4646b1c9/blobs/prompt_plan_e88cea44_00028.md
```

If you want to avoid quoting JSON entirely, point to `events.jsonl` and specify the **line number** (1-based) that contains `type:"routing_selected"`:

```powershell
python .\scripts\replay_llm_request.py `
  --routing-file trace_runs\20260104-185236-run_dc0d9fe0\events.jsonl `
  --routing-line 4 `
  --prompt-path trace_runs\20260104-185236-run_dc0d9fe0\blobs\prompt_plan_61b5861f_00007.md
```

### Output

- The script prints the created output directory path (under `scripts/replay_outputs/...` by default).
- It also saves:
  - `events_input.jsonl`
  - `resolved_config.json`
  - `prompt.md`
  - `response_raw.txt`
  - `parsed.json`

### Options

- `--no-stream`: disable streaming tokens to console (still saves the final raw response)
- `--prompt-path <path>`: override prompt file path if you didn’t paste `prompt_rendered`
- `--output-dir <path>`: set a custom output folder

