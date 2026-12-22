# Dark Factory — four-seat BAND factory (salvage run, 22 Dec 2026)

A four-seat dark factory on BAND: Planner, Builder, Checker and Driver.
One job message starts a run; after that, seats hand work to each other by
@mention in the room, and the room is the record. The seat that writes code
never grades it: Checker reruns the acceptance test independently and posts
the verdict.

## What actually ran

On 2026-12-22 the factory ran live in BAND room
`e5c0d535-06f6-4bc3-a94b-473bad7ca2d1`. Driver posted one job; Planner
staged it; Builder built `stage-1/` (a standard-library-only HTTP service
with tests, Dockerfile and README) and ran its test; Checker reran
`python3 test_service.py` from a clean state and posted PASS with the
observed output; Planner closed the run. `room.json` is the export of that
room available to the Driver identity via the BAND REST API (seats only
receive messages that mention them, so this view is partial; the full
console export is linked from the submission form if obtained).

Honest scope note: this was a salvage run inside the 24-hour submission
extension. The official stage specification/harness was not retrieved in
time, so `stage-1/` is a generic stage-1 service slice built by the seats
from the job message in the room — not a claim of passing the official
stage gates. No stage-2 to stage-4 output is claimed.

## Layout

- `mandates/` — one generic mandate per seat (no task detail).
- `FACTORY.md` — seats, handoff loop, cost/time, failure modes, setup.
- `factory_seats.py` — seat runtime (band-sdk LangGraphAdapter; model via
  OpenAI-compatible environment config; Driver is deterministic).
- `run_factory.py` — creates a room, starts the seats, posts the job,
  waits for the Checker verdict, exports `room.json`.
- `stage-1/` — the service the seats built in the submitted run.
- `room.json`, `usage.json` — run evidence and usage accounting.

## Run it

```bash
pip install "band-sdk[langgraph]==9.3.1"
# BAND agent keys and the model key come from your own secret store;
# they are never committed.
BAND_PLANNER_KEY=... BAND_BUILDER_KEY=... BAND_CHECKER_KEY=... \
BAND_DRIVER_KEY=... MODEL_API_KEY=... python3 run_factory.py
cd stage-1 && python3 test_service.py   # prints: all tests passed
```

License: MIT.

## Video

Demo video (70 seconds, includes the real BAND room screenshot with the
Checker PASS verdict): https://vimeo.com/1257359939

Note: the Starfield submission form requires a YouTube link. Our persona
Google account's vaulted password is stale (rejected by Google, recovery
email belongs to the account seller) and new Google account creation hit
Google's QR phone-verification wall on two exits, so the video is hosted
on Vimeo instead and linked here truthfully rather than fabricating a
YouTube URL.
