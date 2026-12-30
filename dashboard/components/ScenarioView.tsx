"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState } from "react";

import { RiskTrail } from "@/components/RiskTrail";
import {
  ArtifactContractError,
  getScenarioResult,
  getScenarioRiskTrail,
  getScenarioRuns,
} from "@/lib/api";

const SUMMARY_COLUMNS = [
  "run_id",
  "model_name",
  "seed",
  "held_out_technique",
  "unseen_technique_recall",
  "scenario_detection_rate",
  "average_precision",
] as const;

function metric(value: unknown): string {
  if (typeof value === "number") return value.toFixed(4);
  if (typeof value === "string" && value !== "" && Number.isFinite(Number(value))) {
    return Number(value).toFixed(4);
  }
  return "—";
}

export function ScenarioView() {
  const runsQuery = useQuery({ queryKey: ["scenario-runs"], queryFn: getScenarioRuns });
  const [technique, setTechnique] = useState("");
  const [model, setModel] = useState("");
  const [runId, setRunId] = useState("");

  const techniques = useMemo(
    () => [...new Set((runsQuery.data ?? []).map((run) => run.held_out_technique))].sort(),
    [runsQuery.data],
  );
  const models = useMemo(
    () => [...new Set((runsQuery.data ?? []).map((run) => run.model_name))].sort(),
    [runsQuery.data],
  );
  const filtered = useMemo(
    () =>
      (runsQuery.data ?? []).filter(
        (run) =>
          (!technique || run.held_out_technique === technique) &&
          (!model || run.model_name === model),
      ),
    [runsQuery.data, technique, model],
  );
  const selectedId = runId || filtered[0]?.run_id || "";
  const selected = (runsQuery.data ?? []).find((run) => run.run_id === selectedId);

  const resultQuery = useQuery({
    queryKey: ["scenario-result", selectedId],
    queryFn: () => getScenarioResult(selectedId),
    enabled: selectedId !== "",
  });
  const trailQuery = useQuery({
    queryKey: ["scenario-trail", selectedId],
    queryFn: () => getScenarioRiskTrail(selectedId),
    enabled: selectedId !== "" && (selected?.has_risk_trail ?? false),
  });

  return (
    <main>
      <header>
        <p>AuthChain held-out-technique lab</p>
        <h1>Unseen-attack generalization</h1>
        <p>
          Each run trains on known techniques plus benign traffic, then scores one
          held-out technique as genuinely future data. Numbers here never mix with
          the LANL matrix.
        </p>
        <nav>
          <Link href="/research">LANL research lab</Link> · <Link href="/">Live demo</Link>
        </nav>
      </header>

      {runsQuery.isError && (
        <section role="alert">
          <h2>Scenario API unavailable</h2>
          <p>
            {runsQuery.error instanceof ArtifactContractError
              ? "A saved scenario artifact failed validation."
              : "Start the API, sync AWS run artifacts, then retry."}
          </p>
        </section>
      )}

      <section aria-label="Run filters">
        <label>
          Held-out technique{" "}
          <select value={technique} onChange={(event) => setTechnique(event.target.value)}>
            <option value="">All</option>
            {techniques.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
        </label>
        <label>
          Model{" "}
          <select value={model} onChange={(event) => setModel(event.target.value)}>
            <option value="">All</option>
            {models.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
        </label>
        <label>
          Run{" "}
          <select value={selectedId} onChange={(event) => setRunId(event.target.value)}>
            {filtered.map((run) => (
              <option key={run.run_id} value={run.run_id}>
                {run.model_name} · seed {run.seed} · {run.held_out_technique}
                {run.has_risk_trail ? " · taint" : ""}
              </option>
            ))}
          </select>
        </label>
      </section>

      {selected && resultQuery.data && (
        <section aria-label="Selected run metrics">
          <h2>
            {selected.model_name} · seed {selected.seed} · held-out {selected.held_out_technique}
          </h2>
          <ul>
            {SUMMARY_COLUMNS.filter((column) => column in resultQuery.data).map((column) => (
              <li key={column}>
                <span>{column}</span> <strong>{metric(resultQuery.data[column])}</strong>
              </li>
            ))}
          </ul>
        </section>
      )}

      {selected?.has_risk_trail ? (
        trailQuery.data ? (
          <RiskTrail trail={trailQuery.data} />
        ) : (
          <p>Loading taint trail…</p>
        )
      ) : (
        selected && (
          <section aria-label="Risk trail">
            <h2>Taint trail</h2>
            <p>
              {selected.model_name} has no persisted taint trail in this run. Only
              STAR-TGN variants record the past-only RPS signal.
            </p>
          </section>
        )
      )}
    </main>
  );
}
