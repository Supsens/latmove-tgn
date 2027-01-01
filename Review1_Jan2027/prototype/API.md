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
| `GET /api/strategies`, `POST /api/inject` | `{strategy, hops, gap, start?}`, or `{strategy: "swarm", share, agents, each, minutes}` | practice attack: `{path, credential, starts_at, ends_at, logins}` |
| `POST /api/case/{id}/respond` | `{lock, check, isolate, delay}` | `Case`; plays out a response in a drill (409 for a real case: TRAIL never changes a network) |
| `GET /api/case/{id}`, `POST /api/case/{id}` | `{verdict: open, progress, confirmed or dismissed; note}` | `Case` |
| `GET /api/case/{id}/report`, `/csv`, `GET /api/cases.csv` | | printable page, spreadsheets |
| `POST /api/ignore` | `{account, machine, remove?}` | `State`; expected activity adds no evidence |
| `GET /api/machines?q=`, `GET /api/machine?name=` | | machines, strangest first; habits of one machine |
| `GET /api/timeline`, `GET /api/recent` | | activity strip; latest logins for the map |
| `GET, POST /api/settings` | `{webhook?, names?, test?}` | settings |
| `GET /api/results`, `GET /api/model` | | research results, model facts |

`State.swarm` is the swarm watch: `now` and `line` for its two counters (unusual logins at once, machines used by one account), `hours` it compares with, `bound` (false alarms a day that chance allows). Logins of a drill, and logins of a case with the verdict `confirmed`, do not enter the record, so one attack does not hide the next.
`State.injected` lists the drills: logins `made`, `refused` and `never` tried, the `agents`, when it was caught, the `response` and its `price` for ordinary users.
`Case.swarm` is true if the swarm watch opened the case. Then `watch` holds the picture of the last week. `linked` says whether the logins hang together. `measures` lists what could stop the case, what that costs, and a script to review.

## Server-sent events: `GET /api/stream`
`tick` (new logins and counters), `case` (a case opened or grew), `state`, `job` (import progress), `alert` (live case opened), `problem`.

## Files
`engine.py` scoring, cases, reasons. `swarms.py` swarm watch, drills, measures to stop an attack (`data/*/swarm.npz`: the hours before a demo day, made by `add_swarm_history.py`). `sources.py` log readers. `network.py` learning and storage. `collector/` Windows collector.
Your data is in `workspace/` (networks, notes, live logins, the token). Keep this folder private. Tests: `python -m pytest prototype/tests`
