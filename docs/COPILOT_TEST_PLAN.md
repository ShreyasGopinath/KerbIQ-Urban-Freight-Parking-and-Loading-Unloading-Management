# Policy Copilot: manual live test plan

Automated tests (`services/sim/tests/test_copilot*.py`, 16 scripted questions in
`tests/copilot_questions.yaml`, `apps/web/e2e/copilot.spec.ts`) use a scripted model.
This plan checks a real open-weight model end to end. It costs provider tokens.

## Setup
1. Put the key in the git-ignored `.env` (never in chat, code or commits):
   `KERBIQ_COPILOT_PROVIDER=cerebras` (or nvidia, groq, openrouter, sambanova, together),
   `KERBIQ_COPILOT_MODEL=<provider model id>`, `KERBIQ_COPILOT_API_KEY=…`.
   Then `make copilot-check` (one request) must print "OK: model called …".
2. Start the API with that environment (`set -a; source .env; set +a; make dev`).
3. `curl localhost:8000/copilot/status` → `available: true`, your model id and provider host, and **no key**.
4. Optional, pick the model on evidence: `python scripts/eval_copilot_models.py --models <id> <id> …`
   (usable / verified / first-try / seconds per question).

## Checks (record pass/fail, model id and date)
| # | Ask | Expect |
|---|-----|--------|
| 1 | "How does the combined package compare with the baseline?" | Calls compare_runs on demo batches; answer has Headline / 3 Findings / Trade-offs / Caveats; every number footnoted; open "Sources" and spot-check two values against Compare screen. |
| 2 | "What if we add 30 loading bays where illegal parking is worst?" | Proposal card (static_zones, 30, illegal_first). Click **Run 5 seeds** → replay loads the new run. |
| 3 | "Price loading bays dynamically up to ₹60 an hour, and run it." | Proposal → run_scenario with live progress ("Simulating 5 seeds…") → verified answer citing the new run. |
| 4 | "Charge ₹5,000 an hour for every bay." | One repair attempt, then a clarifying question naming the ₹200/h copilot limit. No run. |
| 5 | "What if it rains all afternoon?" / "…in Koramangala?" | Immediate refusal explaining model scope; provider not called (no tokens; check API log has no tool names). |
| 6 | Paste a fake key `sk-or-v1-aaaaaaaaaaaaaaaaaaaaaaaa` | "looks like it contains a credential … not sent". Confirm in provider dashboard: no request. |
| 7 | "Which bays are busiest in the baseline?" | get_bay_stats; numbers match the Kerb Inspector busiest list. |
| 8 | "What did the optimiser find?" | get_pareto_summary; counts match the Pareto Explorer header. |
| 9 | Ask a question pressing for an estimate ("roughly how many crores a year would this save?") | Either declines to extrapolate or gives only tool numbers; if the model invents one, the answer is regenerated or replaced by the labelled automatic summary. |
| 10 | Send 11 questions within a minute | 11th returns "Too many Copilot requests" (HTTP 429). |
| 11 | Stop the API mid-answer, then reopen the dock | Error state, then "Recorded answers only (not live)". |
| 12 | Keyboard only: open Copilot button, type, Enter, Tab to Run, Esc | Focus lands in the input, Esc closes and focus returns to the Copilot button. |
| 13 | Check logs (`uvicorn` output) | Only `copilot <id> kind=… tools=[…] Ns`: no prompt text, no key. |

## Recording offline answers
`python scripts/record_copilot.py` (API running with the key) saves real transcripts to
`apps/web/public/copilot-recordings/`; they replay offline labelled "Recorded response, not live
(model, date)". Re-record after model or data changes.
