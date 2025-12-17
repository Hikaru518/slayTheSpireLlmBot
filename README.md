# Slay the Spire LLM Bot (v0.1)

This repo contains the **Python GUI client** that talks to the Slay the Spire mod **CommunicationMod** over a simple stdin/stdout protocol.

- **CommunicationMod (Java mod)**: launches this process, sends JSON game state to stdin, and reads commands from stdout.
- **This project (Python)**: shows a GUI, reads JSON state from stdin in a background thread, and writes commands to stdout.

## Requirements

- Python 3.10+ recommended
- A working Tk installation (Tkinter)

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run locally (GUI only)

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

## Run headless (no GUI)

This is a **placeholder** for future AI-bot mode (no Tk UI):

```bash
python main.py --mode headless
```

## Run with CommunicationMod

CommunicationMod is responsible for launching your external process. Per its README:
- It starts your process and waits for **`ready\n`** on stdout.
- When the game is stable, it writes a JSON game state line to your stdin.
- It then waits for your next command on stdout.

### 1) Install CommunicationMod into ModTheSpire

Follow CommunicationMod’s README instructions (copy the `.jar` into your ModTheSpire `mods` folder and enable it).

### 2) Set CommunicationMod’s `command=...` in SpireConfig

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

### 3) Launch the game

Start Slay the Spire via ModTheSpire with CommunicationMod enabled. It should launch your Python process automatically.

## Protocol / logging rules

- **stdout is protocol-only**: `ready` and commands (e.g. `START ...`, `PLAY ...`, `END`).
- Logs go to **stderr + file** (and also into the GUI Logs tab).

Log outputs:
- Runtime logs directory: `llm_slay_the_spire_log/`
- Command history file: `command_logs/commands.log`

## Troubleshooting

- **Game waits ~10s then kills the process**: CommunicationMod likely didn’t receive `ready`.
  - Ensure your `command=` launches the correct Python and `main.py`.
  - Check CommunicationMod’s `communication_mod_errors.log` for captured stdout/stderr and startup failures.
- **GUI opens but no state updates**: you’re probably running standalone (not launched by CommunicationMod).
  - Run via ModTheSpire with CommunicationMod enabled and a correct `command=...`.

## Acknowledgements

- We referenced the open-source project [`AdrianNO1/SlayTheSpireAI`](https://github.com/AdrianNO1/SlayTheSpireAI) during design and implementation. Especially the game data part  for llm knowledge.


