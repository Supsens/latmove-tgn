# TRAIL Console: interface between server and screen

`server.py` (FastAPI) owns all scores. The screen (`static/`) only draws what it receives.
Opens on 127.0.0.1 only. Calls from other web pages and other computers are refused.

Times are seconds on the clock of the log. `epoch0` (when the log has real dates) + time = Unix time.

## Send live logins from any tool

```
POST /api/ingest
Authorization: Bearer <token from the Data sources page>

[{"time": "2027-01-01T09:15:02Z", "user": "asha@corp", "source": "PC-07", "destination": "FILES01",
  "auth_type": "Kerberos", "logon_type": "Network", "outcome": "success"}]
```

A JSON list, or one JSON object per line, at most 20 MB. Raw Windows, Winlogbeat and Zeek records also work (see `sources.py`).
The answer is `{received, used, skipped}`. A login sent twice is counted once.
`server.py --lan` lets other computers use this one call, with the token. Traffic is plain HTTP, so use it only inside a trusted network.

## REST

| Call | Body | Returns |
|---|---|---|
| `GET /api/networks` | | list of imported networks and demo days |
| `POST /api/load` | `{network}` | `State` |
| `DELETE /api/networks/{id}` | | `State` (imported networks only) |
| `POST /api/import` | form: `files`, `name` | `{network, report, state}`; 422 with a readable reason if the log cannot be used |
| `POST /api/live/start` | `{network}` or `{network: "inbox"}` | `State`; new logins go to this network |
| `POST /api/live/stop` | | `State` |
| `GET /api/state` | | `State` |
| `POST /api/control` | `{action: play, pause, reset, finish or speed; speed?}` | `State` (speed = log seconds per real second) |
| `POST /api/budget` | `{per_day}` | `State` (alert line = logins per day / alerts per day) |
| `GET /api/strategies`, `POST /api/inject` | `{strategy, hops, gap, start?}` | practice attack: `{path, credential, starts_at, ends_at}` |
| `GET /api/case/{id}`, `POST /api/case/{id}` | `{verdict: open, progress, confirmed or dismissed; note}` | `Case` |
| `GET /api/case/{id}/report`, `/csv`, `GET /api/cases.csv` | | printable page, spreadsheets |
| `POST /api/ignore` | `{account, machine, remove?}` | `State`; expected activity adds no evidence |
| `GET /api/machines?q=`, `GET /api/machine?name=` | | machines, strangest first; habits of one machine |
| `GET /api/timeline`, `GET /api/recent` | | activity strip; latest logins for the map |
| `GET, POST /api/settings` | `{webhook?, names?, test?}` | settings |
| `GET /api/results`, `GET /api/model` | | research results, model facts |

## Server-sent events: `GET /api/stream`
`tick` (new logins and counters), `case` (a case opened or grew), `state`, `job` (import progress), `alert` (live case opened), `problem`.

## Files
`engine.py` scoring, cases, reasons. `sources.py` log readers. `network.py` learning and storage. `collector/` Windows collector.
Your data is in `workspace/` (networks, notes, live logins, the token). Keep this folder private. Tests: `python -m pytest prototype/tests`
