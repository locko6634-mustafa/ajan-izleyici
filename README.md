# Ajan İzleyici

A lightweight local dashboard that shows [Claude Code](https://claude.com/claude-code) sub-agents live while they run: which agents are working, which model each one uses, what tool they are calling right now, how long they have been running and how many tokens they have used.

*"Ajan İzleyici" means "agent monitor" in Turkish. The UI text and docs are in Turkish.*

![Ajan İzleyici dashboard showing a 3D scene of agents orbiting an orchestrator, with one card per agent](docs/screenshots/panel.png)

> The screenshot comes from the built-in `--demo` mode, which runs on synthetic data. No real session is shown.

## How it works

- **No cost, no instrumentation.** Claude Code already writes sub-agent metadata and transcripts to `~/.claude/projects/`. The server only **reads** those files (it never writes to them) and streams changes to the browser over Server-Sent Events.
- **One small hook.** A `PreToolUse` hook (`hook_skill.py`) fires when the `crew-chief` skill from [Agent Playbook](https://github.com/locko6634-mustafa/agent-playbook) is invoked. It records the session and opens the dashboard. It prints nothing and always exits 0, so it never enters Claude's context.
- **Local only.** The server binds to `127.0.0.1` and has no external dependencies at runtime.

```mermaid
flowchart LR
    CC[Claude Code] -->|writes transcripts| F[("~/.claude/projects")]
    CC -->|PreToolUse hook| H[hook_skill.py]
    H -->|marks session, opens window| S
    F -->|read only| S[sunucu.py<br/>127.0.0.1:47321]
    S -->|JSON + Server-Sent Events| UI[Dashboard<br/>cards + 3D scene]
```

## Agent detail

Click a card to see what one agent was asked to do, the steps it has taken so far and its final report.

![Agent detail panel with model, start time, tool usage count, the assigned task and a timeline of tool calls](docs/screenshots/agent-detail.jpg)

## Features

- Live list of orchestration sessions and, per session, one card per sub-agent with model, status (running / done / error / stopped), duration, token total and the latest tool calls.
- 3D "solar system" view (three.js): the orchestrator is the sun and each agent a planet; falls back to a 2D canvas scene when WebGL is unavailable.
- Token accounting per agent, de-duplicated by message id.
- Replay of a finished session.
- Idle-friendly: roughly 0 % CPU when nothing is happening; rendering stops when the window is hidden or the scene has been static for a while; respects `prefers-reduced-motion`.
- Demo mode with synthetic live data for trying it without any Claude Code sessions.

## Tech stack

- Python 3.12, standard library only (`http.server`, SSE, no pip packages)
- Vanilla HTML / CSS / ES modules, no npm, no framework, no CDN
- [three.js](https://threejs.org) 0.187.0 (MIT) and the Inter font (OFL), both vendored under `web/vendor/`

## Project structure

```
.
├── sunucu.py            HTTP + SSE server, entry point
├── hook_skill.py        Claude Code PreToolUse hook
├── izleyici/            reader, state store, demo data, window launcher
├── web/                 dashboard UI (index.html, css/, js/, js/sahne3d/, vendor/)
├── araclar/kisayol.py   creates a Windows desktop shortcut and icon
├── tests/               unittest suite
└── docs/sozlesme.md     server <-> UI data contract (HTTP/SSE endpoints and types)
```

## Run it

Requires Python 3.12 and, for the app-style window, a Chromium-based browser (Brave, Chrome or Edge on Windows; otherwise the default browser is used). Developed and used on Windows.

```bash
py -3 sunucu.py --demo            # try it with synthetic live data
py -3 sunucu.py                   # watch real Claude Code sessions
py -3 sunucu.py --pencere-yok     # do not open a window; browse to http://127.0.0.1:47321
```

Options: `--port` (default `47321`), `--projeler` (Claude Code projects folder, default `~/.claude/projects`), `--pencere-yok` (no window), `--demo`.

### Connect it to Claude Code (optional)

To have the dashboard open automatically, register the hook in `~/.claude/settings.json`: event `PreToolUse`, matcher `Skill`, `async: true`, command `pythonw <path-to-repo>/hook_skill.py`. Note that the hook only reacts to a skill whose name contains `crew-chief`; adjust the check in `hook_skill.py` for your own skill name. You can also just start the server by hand, as above.

`py -3 araclar/kisayol.py` creates a desktop shortcut on Windows.

## HTTP API

The dashboard is a thin client over a small local API, so you can also read the data from your own scripts.

| Endpoint | Returns |
| --- | --- |
| `GET /api/oturumlar` | all sessions, most recent activity first |
| `GET /api/oturum/<sid>` | one session with its agents |
| `GET /api/ajan/<sid>/<agentId>` | one agent: task, result and steps (`?son=N` for the last N steps) |
| `GET /api/oturum/<sid>/dosyalar` | files touched in the session |
| `GET /api/oturum/<sid>/kayit` | replay data |
| `GET /api/saglik` | health check |
| `GET /olaylar` | Server-Sent Events: `oturumlar`, `ajan`, `adim` |

Field names are Turkish; the types are described in [`docs/sozlesme.md`](docs/sozlesme.md).

## Tests

```bash
py -3 -m unittest discover -s tests -v
```

107 tests; they use synthetic fixtures only, never real transcripts.

## Documentation

- [`docs/sozlesme.md`](docs/sozlesme.md): the server/UI contract (source files read, HTTP and SSE endpoints, data types).
- [`docs/galaksi-gorsel-sartname.md`](docs/galaksi-gorsel-sartname.md): visual spec for the 3D scene.

## License

[MIT](LICENSE). Vendored code keeps its own license: three.js (MIT) and Inter (SIL OFL 1.1).
