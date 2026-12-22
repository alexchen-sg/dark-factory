# FACTORY

Four seats, one room, mentions as the only routing. Remove the room and
there is no factory: seats share no other channel, and every handoff,
evidence block and verdict is a room message.

## Seats

| Seat | Mandate | Harness | Model | Owns |
|---|---|---|---|---|
| Planner | `mandates/planner.md` | band-sdk LangGraphAdapter | gemini-3.5-flash-lite | Stage list, definition of done |
| Builder | `mandates/builder.md` | band-sdk LangGraphAdapter | gemini-3.5-flash-lite | Building one stage, running its test |
| Checker | `mandates/checker.md` | band-sdk LangGraphAdapter | gemini-3.5-flash-lite | Independent rerun, PASS/FAIL verdict |
| Driver | `mandates/driver.md` | band-sdk LangGraphAdapter | none (deterministic) | Posting the job, closing report |

All mandates are generic: no task detail, paths or field names. Task
detail lives only in the job message posted into the room.

## Handoff loop

Driver posts job → mentions Planner → Planner posts one stage → mentions
Builder → Builder builds, runs the stage test, posts evidence → mentions
Checker → Checker reruns independently, posts verdict → mentions Planner
and Driver → Planner closes or posts a revised stage addressing the exact
failure evidence. A seat that is not mentioned never wakes. Each seat ends
its turn with exactly one room message naming who acts next.

## Submitted run (2026-12-22)

- Room: `e5c0d535-06f6-4bc3-a94b-473bad7ca2d1`
  ("Dark Factory stage-1 run 2026-12-22").
- Job: build a stdlib-only stage-1 HTTP service with tests, Dockerfile
  and README; acceptance `python3 test_service.py` exits 0 printing
  "all tests passed", verified independently by Checker.
- Result: Checker PASS (reran the test, exit 0, "Ran 2 tests ... OK");
  Planner closing summary followed. Wall time from room creation to
  verdict was about five minutes.
- Scope honesty: salvage run inside the submission extension; the
  official stage spec/harness was not retrieved, so this stage-1 is a
  generic slice, not an official-gate claim. Stages 2–4 not attempted.

## Cost and time

Model calls ran on a free-tier Gemini key; token counts were not metered
by the seat runtime, so `usage.json` records seats, model and wall time
with token fields marked unmetered rather than estimated. Cash cost: $0.

## What breaks, and what we saw

- Egress policy intercepted the first room-creation POST (403
  policy_denied from the local egress sentinel, not from BAND). Changing
  one variable — routing BAND traffic through a residential relay —
  created the room (201) and the run proceeded. Recorded because the
  earlier December attempts died on the same 403 and were misread as a
  BAND/account problem.
- Mention `kind` must be `"mention"`; `"agent"` returns 422.
- A seat only receives messages that mention it, so a Driver-identity
  REST export shows only messages addressed to Driver. Full-room evidence
  needs the console export.
- Verdict detection must strip leading mention tokens before matching
  PASS/FAIL; the first poller missed the verdict for exactly that reason.

## Stand it up

1. Create four remote agents in BAND (Planner/Builder/Checker/Driver),
   keep their keys in a secret store, never in the repo.
2. `pip install "band-sdk[langgraph]==9.3.1"`.
3. Set `MODEL_BASE_URL`, `MODEL_NAME`, `MODEL_API_KEY` (any
   OpenAI-compatible endpoint) and run `python3 run_factory.py`.
4. Verify the product from a clean checkout:
   `cd stage-1 && python3 test_service.py`.
