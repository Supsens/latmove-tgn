# Tracepoint: request for a passive field evaluation

**Status, 25 November 2026: not enrolled. No collection has started.** This is an unsigned template, not permission, a request for credentials, or an instruction to enable logging. The November hand-in remains unchanged.

### Message the project team can give the network owner

> Would your team authorize a read-only evaluation of Tracepoint using existing, pseudonymized sign-in records from a defined set of computers you administer? No agents would be installed on endpoints, no systems scanned, no attacks generated, and no accounts blocked. Records and case evidence would remain on an approved, non-synced site machine. We would like to measure intake reliability and analyst workload first. If your responders can independently verify incidents, we would also compare the model rankings against their records. Only aggregates you explicitly approve would be eligible to leave the site.

### Owner decision — complete and retain through the site's own process

Do **not** enter site details, signatures, private paths, records or account names in this checkout, OneDrive, chat, Kaggle or Colab. A mentor's academic approval is not the network owner's permission unless that person also has authority over the systems and data. If applicable, obtain participant or institutional approvals through the site.

| Confirm privately before any observation | Owner's decision |
| --- | --- |
| Owner authorized to approve; approval reference; site alias, in-scope host group and approved existing export source | ______ |
| Permitted purpose: (A) reliability/workload only and/or (B) separate research shadow comparison; no response actions | ______ |
| UTC start/end; access roles; pseudonymization and consistent event links; local storage, retention/deletion date, and approved aggregate disclosure | ______ |
| Operator responsible for export; an independent incident reviewer and available evidence if assessing detection; agreed review budget | ______ |
| How to pause or withdraw, who handles a genuine incident under existing site procedures, and who verifies deletion | ______ |
| Decision: approved / declined / pending; dated approval retained **by the site** | ______ |

**The only handoff needed here:** whether a site owner has authorized a pilot, whether it covers multiple computers, and whether an independent incident reviewer is available. No raw records, signed documents, names or credentials are needed here.

### What happens after approval

1. Check an approved, de-identified sample **on site**. For a multi-hop endpoint we need linkable events across computers; for a two-hop simple path we need at least three distinct host aliases. Confirm timestamp meaning, time zone, arrival/availability clock, success/failure semantics, authentication/logon categories and stable event links. Verify paper-feature parity and record gaps **before** field scoring. Do not invent missing fields. A single computer or records with no usable links can support a narrower intake check, not multi-host path detection.
2. Agree on the future observation window and define the endpoint, candidate search, matched scoring arms and review budget **before** looking at results. The Phase 3 protocol proposes 2–4 weeks. The artifact in [frozen-heads/preflight.json](frozen-heads/preflight.json) fixes the **two-hop** models; it is not a full-path model. The [archived method](../../docs/phase3/path-method.md) documents the separate full-path comparison, including five end-of-shift case reviews per arm. Offline shift ranking must not be described as a live alert. Any policy change needs its own version.
3. Keep normal operations unchanged. The [shipped private pilot](../../docs/phase3-pilot.md) can measure intake/triage with its existing rule; it does **not** run the research hybrid. For the research endpoint, first check a shadow scoring adapter against the frozen preprocessing and weights on an approved local sample. Only then score the prospective window, preserve outages and empty shifts, and seal prediction files before opening incident references.
4. Have the independent reviewer establish incident IDs and ordered, directed transitions using evidence other than these model scores. Include independently sampled nonalerts; mark uncertain and unobservable cases explicitly. Compare the same eligible events and budget for both arms. Report first hop, exact two-hop prefix and exact full route separately. If no confirmed incidents occur, recall is **not estimable**, not 0% or 100%. Intake completeness, review workload and source health may still be reported.

All processed site data stay outside this folder; this folder contains only the template and model preparation from public project material. No site has been contacted by the assistant.
