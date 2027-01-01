# Phase-II Review-I, 2 January 2027 (Team 05)

| What the review asks for | Where it is |
|---|---|
| System design diagrams, and why each is needed | `presentation/TRAIL_Phase2_Review1.pptx`, editable copies in `diagrams/` |
| Modules, implementation screenshots, work status, future plan, publication status, conclusion | `presentation/TRAIL_Phase2_Review1.pptx` and `.pdf` |
| Running system on our own laptop | double-click `prototype/Start-Prototype.cmd` |
| **Start here:** the project in simple words, 45 minutes | `guide/TRAIL_Easy_Guide.pdf` |
| What each of the four speakers says, slide by slide (15 slides, about 14 minutes) | `presentation/speaker_notes_pdf/` |
| Everything to read on a phone: the first speaker's words, all slides, the easy guide | `phone/index.html` |
| To look things up: everything explained from zero, how to explain the prototype, demo script, viva questions | `guide/TRAIL_From_Scratch.pdf` |
| IEEE-format paper, "TRAIL: Detecting Multi-Stage Lateral Movement and Agent Swarms with Temporal Graph Networks" (prepared, not submitted) | `paper/main.pdf` |

## Run the prototype
1. Double-click `prototype/Start-Prototype.cmd`. TRAIL opens in its own window after a few seconds. No internet is needed.
2. Keep the black window open. Close it to stop.
3. Press **Simulate an attack** to launch a practice attack: one intruder, or a swarm of AI agents. TRAIL stops when it catches it, and you choose how to stop the attack.

A practice attack is made of invented login records. Nothing touches a real network, and TRAIL never blocks anything by itself. For a real case it writes a script that an administrator reads first.

On another laptop, copy this whole folder and run `prototype/Install.cmd` once (needs Python 3.10 or newer, and the internet for this one time).

## Use it with your own logs
Open **Data sources** and drop a file: Windows Security log (.evtx, XML, CSV), Splunk / Elastic / Winlogbeat exports, Linux auth.log, Zeek logs, or a CSV with time, user, source and destination.
To watch new logins, click **Watch** and run the collector command shown there as administrator. `prototype/API.md` has the details.

Not done yet: a trial in a real company, user accounts for a team, and a test with a real Windows Security log (the readers were tested with sample records).

## Folders
- `code/trail`: the model, calibration, evidence flow, swarm watch, cases, baselines and experiments. Tests: `python -m pytest code/tests`
- `prototype`: the TRAIL Console. Tests: `python -m pytest prototype/tests`
- `kaggle`: jobs that run the experiments on Kaggle, where the LANL data is
- `results`: raw outputs, and `summary.json`, the one file every document takes its numbers from
- `research`: related work, references and venues
- `PLAN.md`: plan and progress. `FACTS.md`: the facts used in all documents

## Rebuild the documents after new results
```
python results/build_summary.py
python diagrams/diagrams.py
python presentation/build_deck.py
python guide/build_guide.py
python guide/build_easy.py
python presentation/build_speaker_notes.py
python phone/build_phone.py
powershell -ExecutionPolicy Bypass -File paper/build.ps1
```
