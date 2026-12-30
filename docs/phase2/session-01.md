# Cloud-only milestone 2 — session 01

User steering on 11 November 2026: **ALWAYS CLOUD NO LOCAL**. Source editing,
packaging, AWS control-plane commands and handoff downloads may use the checkout;
all tests, inference, model export, lab containers and experiments execute on AWS.
Docker Desktop started during discovery was stopped after this instruction.

## Bounded execution envelope

- One `c7i.2xlarge`, 8 vCPU / 16 GiB, `us-east-1`.
- Price refreshed from AWS Price List: **USD 0.357/hour**, effective 2026-11-01.
- Independent hard shutdown at 110 minutes; shutdown behavior **terminate**.
- Compute upper bound USD 0.6545, plus 40 GiB encrypted gp3, public IPv4,
  ordinary S3/API/storage charges. Session planning ceiling **USD 1** within
  the existing USD 100 project ceiling, using part of the remaining reserve.
- No replacement instance or new experiment matrix launched automatically.
- Existing no-ingress security group; access through SSM. No public API/SSH port.
- Export and measured lab work use a new `latmove/phase2-20261111/session-01/`
  S3 prefix. Historical jobs/caches remain separate.

Refreshed billing by service shows September USD 50.7012244174, October
USD 22.7936004850 and November USD 6.4276350010 in the earlier summary;
the latest detailed query includes additional S3 usage and Cost Explorer requests.
The latest conservative account-wide total is approximately USD 79.94 before
credits. Exact project attribution is still unproven; account usage is the
conservative ceiling input. No EC2/EBS resources were active in the checked region.

## Intended evidence

1. Exact trained AuthChain TGN bundle export and full saved-training-feature parity.
2. Cloud-only unit/contract and optimizer/checkpoint verification.
3. Real authorized SSH activity across three cloud-lab host identities, through
   a standard Wazuh manager into the scorer; development session only.
4. Measured streaming throughput/delay and restart evidence using the trained bundle.
5. Durable receipts, source/bundle hashes, cost estimate and explicit remaining gates.

Instance ID, actual timings, results and termination receipt are appended after execution.

## Launch receipt

- Instance: `i-0135e0ceade8a02f3`, launched **2026-11-11 04:55:56 UTC**.
- SSM online; Ubuntu 24.04. Hard timer verified for **06:47:51 UTC**.
  Timer is from bootstrap; the USD 1 envelope includes boot-time overhead.
- Bootstrap completed; approximately 32 GiB disk free at initial inspection.
- Source v1 SHA-256: `8fc94e1de7051380c732679ad262348dcb338041065628ffe824e339cc5b656e`.
- Export/verification job staged with a 105-minute checkpoint deadline relative
  to bootstrap start, ahead of independent termination.

## First cloud verification

24 Python checks passed, including all four canonical TGN optimizer/resume cases.
The first export attempt correctly stopped before publishing a bundle: one score
pair differed by `1.1920929e-7`, just above the initial `1e-7` check. Feature
reconstruction passed its float64 `1e-10` check. The verifier now traverses the
full training stream, records its maximum discrepancy and uses an explicit
`1e-6` float32 score tolerance. This is a numerical packaging check, not tuning
against held-out labels. Failed attempt logs/status are retained.

Source v2 SHA-256: `65961ca15d15ccda436a48ecfefaea25562aac32b0fc23d5cbc811445b338c23`.
V2 executes from an isolated immutable source directory with its own PYTHONPATH.

## Trained bundle and real lab results

- Export succeeded: bundle `60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82`.
- **4458** saved training events / **4387** timestamp groups checked. Maximum
  feature error **0.0**; maximum score difference **1.1920928955078125e-7** under
  the declared `1e-6` float32 tolerance. No labels read or weights updated.
- A standard Wazuh **4.9.2** manager and three SSH/agent containers ran in an
  isolated cloud Docker network. All three agents enrolled and became active.
- **Five real authorized authentication events scored**, covering ordinary login,
  benign administrator fan-out, a failed-password control and A → B → C account use.
- Explicit deployment roster aliases mapped source IPs to the same identities as
  destination agent hostnames. No scenario tags entered the inference payload.
- All five were in warm-up. This proves real collection/integration/inference,
  not detection efficacy or final deployment-model selection.
- Lab containers/network and its scorer were cleaned up after collection.

Source v4 SHA-256: `ee37093998e713875257e439e9eaf0e0ee3d2cb4fde7572151626d1d3deea48c`.
The next bounded job runs full 10 events/second, 30-minute HTTP/SSE measurement,
snapshot restart parity, and a cloud Chrome check including real lab evidence.
