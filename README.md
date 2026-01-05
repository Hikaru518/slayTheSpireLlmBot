# Slay the Spire LLM Bot

This repo contains the **Python GUI client** that talks to the Slay the Spire mod **CommunicationMod** over a simple stdin/stdout protocol.

- **CommunicationMod (Java mod)**: launches this process, sends JSON game state to stdin, and reads commands from stdout.
- **This project (Python)**: shows a GUI, reads JSON state from stdin in a background thread, and writes commands to stdout.

## Project Status

Our ultimate goal is to build a bot that can beat Slay the Spire using an LLM on high difficulty levels.

This project is currently working in progress.

Current status:
1. You can start the bot, connect it to the game, and view the AI suggestion.
2. You can send the AI suggestion to the game, or type your own command.
3. AI bot can auto run this game. Best record is to see boss at Act 2. But failed the boss fight.

Next iteration goals:
- The next iteration is v0.5
- v0.5 will add monster knowledge to the AI
- Prompts will be streamlined—current prompts are around 20,000 tokens each, and the model is showing signs of attention issues
- Other corner case fixes
- The goal is to be able to beat the Act 2 boss and reach Act 3

## Requirements

- Python 3.10+ recommended
- A working Tk installation (Tkinter)

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run modes

### Run with CommunicationMod (recommended)

CommunicationMod is responsible for launching your external process. Per its README:
- It starts your process and waits for **`ready\n`** on stdout.
- When the game is stable, it writes a JSON game state line to your stdin.
- It then waits for your next command on stdout.

#### 1) Install CommunicationMod into ModTheSpire

Follow CommunicationMod’s README instructions (copy the `.jar` into your ModTheSpire `mods` folder and enable it).

#### 2) Set CommunicationMod’s `command=...` in SpireConfig

Edit config files in CommunicationMod. If you install the mod from steam mod store, the setting should be here. (Windows)

```
%USERNAME%\AppData\Local\ModTheSpire\CommunicationMod\config.properties
```

CommunicationMod reads a `command=` entry from ModTheSpire’s SpireConfig file to know what to launch.

Example (Windows, note **escaped backslashes**):

```text
command=python C\:\\Path\\To\\slayTheSpireLlmBot\\main.py --mode gui
```

Recommended (Windows, pin the venv Python explicitly):

```text
command=C\:\\Path\\To\\slayTheSpireLlmBot\\.venv\\Scripts\\python.exe C\:\\Path\\To\\slayTheSpireLlmBot\\main.py --mode gui
```

If your paths contain spaces, you may need quoting depending on your ModTheSpire/SpireConfig setup. When in doubt, start by using a path without spaces.

#### 3) Launch the game

Start Slay the Spire via ModTheSpire with CommunicationMod enabled. It should launch your Python process automatically.

### Run locally (GUI only)

From the `slayTheSpireLlmBot` folder:

```bash
python main.py --mode gui
```

Notes:
- You will see `ready` printed once on stdout. That is **expected** (it is the CommunicationMod handshake).
- When run standalone, no state will arrive unless you pipe JSON lines into stdin.

Legacy/alias entrypoint:

```bash
python run_gui.py
```

### Run GUI replay/mock mode (no CommunicationMod)

This mode is for GUI development/testing without CommunicationMod.

- You must provide an explicit **file list** of JSON state files.
- It does **not** start `StdinReaderThread`.
- It does **not** send protocol `ready` (this mode is local only).
- LLM suggestions remain **manual** (click Refresh or press `r`).

Example:

```bash
python run_gui_replay.py debug/state_example_MAP.json debug/state_example_EVENT.json --interval-ms 800
```

Options:
- `--interval-ms`: replay interval per state (default: 800)
- `--loop`: loop the provided files forever


## LLM configuration

### Configure via GUI

Use **Configure LLM...** in the bottom LLM panel to set:
- Provider / API Key / Model
- Temperature / Max Tokens / Base URL / Timeout

Saving writes to:
- `slayTheSpireLlmBot/llm_config.json` (module directory; next to `config.py`)

### v0.3 config schema (scene routing)

`llm_config.json` uses a **strict v0.3 schema** and must include a top-level `routing` object.

- Global fields at the top are the default (fallback).
- `routing[SCENE]` overrides can be different per scene (routing is applied inside `SuggestionGenerator`).
- Supported override keys per scene: `provider`, `model`, `base_url`, `temperature`, `max_tokens`, `timeout_seconds`.

Example:

```json
{
  "provider": "glm",
  "api_key": "YOUR_KEY",
  "model": "glm-4.7",
  "base_url": "https://open.bigmodel.cn/api/paas/v4",
  "temperature": 0.2,
  "max_tokens": 512,
  "timeout_seconds": 240.0,
  "routing": {
    "COMBAT": {
      "provider": "deepseek",
      "model": "deepseek-reasoner",
      "base_url": "https://api.deepseek.com/v1",
      "temperature": 0.2,
      "max_tokens": 512,
      "timeout_seconds": 180.0
    },
    "COMBAT_REWARD": {
      "provider": "openai",
      "model": "gpt-4o-mini",
      "base_url": "https://api.openai.com/v1",
      "temperature": 0.2,
      "max_tokens": 512,
      "timeout_seconds": 180.0
    },
    "MAP": {
      "provider": "glm",
      "model": "glm-4.7",
      "base_url": "https://open.bigmodel.cn/api/paas/v4",
      "temperature": 0.2,
      "max_tokens": 512,
      "timeout_seconds": 240.0
    }
  }
}
```

### Environment variable overrides

At runtime, environment variables override file config:
- `STS_LLM_PROVIDER`: `deepseek|openai|glm`
- `STS_LLM_API_KEY`
- `STS_LLM_MODEL`
- `STS_LLM_TEMPERATURE`
- `STS_LLM_MAX_TOKENS`
- `STS_LLM_BASE_URL`
- `STS_LLM_TIMEOUT_SECONDS`

Notes:
- These env vars override the **global defaults** only. They do not override `routing[scene]`.

## LLM suggestion panel (GUI)

The bottom panel supports:
- **Refresh Suggestion** (hotkey: `r`) — request a new suggestion (manual trigger)
- **Use Suggestion** (hotkey: `u`) — send the suggested command to CommunicationMod (also recorded into command history/log)
- **Configure LLM...** (hotkey: `c`) — open LLM config dialog

Hotkey notes:
- Hotkeys are global, but are ignored while typing in the **Command Input** entry.

## Protocol / logging rules

- **stdout is protocol-only**: `ready` and commands (e.g. `START ...`, `PLAY ...`, `END`).
- Logs go to **stderr + file** (and also into the GUI Logs tab).

Log outputs:
- Runtime logs directory: `<repo>/llm_slay_the_spire_log/`
- Command history file: `<repo>/command_logs/commands.log`

## Runtime config (local)

You can optionally create a local `runtime_config.json` (next to `config.py`) to toggle runtime features without environment variables.

Example (copy from `runtime_config.example.json`):

```json
{
  "trace_enabled": true,
  "trace_runs_dir": "trace_runs"
}
```

Notes:
- `runtime_config.json` is **not committed** (ignored by git).
- `trace_runs_dir` can be absolute, or relative to the repository root.

Detail protocol please refer to CommunicationMod.

## Testing

Run all tests:

```bash
pytest -q
```

Notes:
- Most tests are unit-level.
- There is a lightweight integration-ish test: `tests/test_gui_app_integration.py` (monkeypatch-based; does not require a real Tk mainloop).


## Acknowledgements & References

- We referenced the open-source project [`AdrianNO1/SlayTheSpireAI`](https://github.com/AdrianNO1/SlayTheSpireAI) during design and implementation. Especially the game data part  for llm knowledge.
- For game knowledges, two main sources are
  - Slay the Spire Reference Doc by Quincux. I find in this article: https://www.reddit.com/r/slaythespire/comments/7pl163/slay_the_spire_reference_doc_by_quincux_in_the/
  - Slay the Spire Wiki: https://slay-the-spire.fandom.com/wiki/.


