# What can a detector learn before the first tagged login?

This test uses only the [LANL authentication release](https://csr.lanl.gov/data/cyber1/). The [design](DESIGN.md) fixes the split, inputs, loss, comparators, budgets, primary contrast and analyses. This is a retrospective analysis of a known release. The study uses no exercise labels for fitting or calibration. Existing knowledge of the release influenced the research question. We follow the time and event scope in [Larroche, `4.2](https://superviz.inria.fr/assets/pdf/anubis26/ESORICS_2026_paper_1002.pdf). Our predictors and calibration rule are separate design choices.

For a remote login, the forecaster observes the host tokens, retrieves up to four strictly earlier messages per endpoint and predicts the distribution of authentication type, logon type and outcome. Only then does it evaluate the observed combination. The model scores surprise. The score is neither a probability of compromise nor a forward prediction of when and where the next login will occur. The static control scores the destination conditional on the source. All methods share exactly the same eligible test rows. Local activity enters the histories.

## Reproduction

A full run requires the original project environment and the [full-horizon extraction](../atlas_horizon/README.md). Keep private scratch outside the project. These commands run from the project root. Use a new scoring directory for a new study. An interrupted run may use the same directory to resume at the last fully written day. If the public results already exist, direct `report.py` and `verify.py` to a fresh output directory with `--out` and `--results` respectively.

```powershell
$py = ".venv/Scripts/python.exe"
$study = "research/atlas_precampaign"
$storage = Join-Path $env:TEMP ("atlas-forecast-" + [guid]::NewGuid())
& $py -B "$study/test_precampaign.py"
& $py -B "$study/run.py" $scratch $storage
& $py -B "$study/report.py" $scratch $storage
python -B -S "$study/verify.py"
```

Here `$scratch` is the completed private timeline from `atlas_horizon`. Run `atlas_horizon/verify.py` as well. The public verifier needs Python 3.11+ and the study files. It checks the time scope, fit receipt, weights, exposure strata, ties, per-day rank counts, arithmetic and aggregate reports. It recomputes average precision a second way using exact fractions and a term for each tag. It cannot validate the underlying scores without replaying the large private arrays. Daily arrays store each detector's float32 scores in order and one shared byte per query for new endpoints. New means absent from the complete 32-hour fit as either endpoint, including local events. The scratch requirement is 25 bytes per calibration or test query plus history snapshots and training statistics.

The [engineering pilot](pilot.py) runs after the two-block extraction described in `atlas_horizon`. Supply that directory and a new scoring directory. It checks 4,138 query histories against an event-by-event implementation, tests the full reduction on synthetic reference positions and repeats both checkpoint restores. These pilot positions have no empirical interpretation. The [unit tests](test_precampaign.py) exercise every nonconstant binary assignment to six ranked records with ties, including the best and worst feasible hits at every budget.

## Reading the evidence

The candidate set contains every distinct-host LogOn from hour 41 through the end of the release. The sensitivity truncated at 30 days uses the same scores. A lack of later tags does not establish absence of later incidents. AUROC awards half credit on score ties. AP uses precision over a complete tied group for every tagged member. At fixed review counts the endpoints give worst and best feasible yields over all orders within a boundary tie. An alternative match admits one possible row of an ambiguous key at a time. It never credits both.

Calibration and review budgets answer different questions. A cutoff can issue no alerts on the calibration period if its top tie exceeds capacity. The same fixed rule can issue many alerts later. Delay measures only the elapsed time from the first direct reference until the first flagged reference. A missed exercise has no delay estimate. All unmatched decisions use the released tags as the reference, which cannot establish that every unmatched record was benign.
