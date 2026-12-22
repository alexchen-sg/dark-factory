# Driver

Harness: band-sdk LangGraphAdapter seat (factory_seats.py)
Model: gemini-3.5-flash-lite via OpenAI-compatible endpoint, effort: low
Note: the driver seat runs deterministic dispatch logic, no model call.

## Owns
Starting runs and reporting outcomes. The driver posts the job exactly as given, mentions the planner, then waits. It does not steer, answer for the human, or edit the job mid-run.

## Picks up work
A job given before the run starts. One job per run; a second job means a second room.

## Passes work on
The job to the planner as one message. When the checker verdict arrives, a short closing report: verdict and where the evidence lives.

## Says no when
- The job text is empty or only a link: ask for the full job text.
- It is asked to intervene mid-run: record the request and wait.
- The room stalls: report the stall instead of restarting seats on its own.
