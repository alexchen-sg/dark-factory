"""One Dark Factory run: create a BAND room, start four seats, post one job,
wait for the Checker verdict, export the room to room.json.

Secrets arrive via environment (BAND_<SEAT>_KEY, MODEL_API_KEY) from the
operator's secret store and are never printed or written to disk. Usage:
  BAND_PLANNER_KEY=... BAND_BUILDER_KEY=... BAND_CHECKER_KEY=... \
  BAND_DRIVER_KEY=... MODEL_API_KEY=... python run_factory.py
"""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

os.environ["NO_PROXY"] = "localhost,127.0.0.1"
os.environ["no_proxy"] = "localhost,127.0.0.1"
os.environ.setdefault("MODEL_BASE_URL",
                      "https://generativelanguage.googleapis.com/v1beta/openai/")
os.environ.setdefault("MODEL_NAME", "gemini-3.5-flash-lite")

import httpx
from band.client.rest import AsyncRestClient, DEFAULT_REQUEST_OPTIONS
from band_rest.types import (ChatMessageRequest,
                             ChatMessageRequestMentionsItem, ChatRoomRequest,
                             ParticipantRequest)

from factory_seats import start_seat

ROOT = Path(__file__).resolve().parent
SEATS = ("planner", "builder", "checker", "driver")
JOB = (
    "Job: build the stage-1 service in the shared workspace. "
    "Deliverables, all in the workspace root: "
    "(1) service.py - Python standard library only HTTP service listening on "
    "$PORT (default 8080) with GET /health -> 200 {\"status\": \"ok\"}, "
    "POST /items with JSON {\"name\": ...} -> 201 {\"id\": ..., \"name\": ...}, "
    "GET /items -> 200 JSON list, GET /items/<id> -> 200 or 404, "
    "DELETE /items/<id> -> 204 or 404; invalid JSON or missing name -> 400. "
    "(2) test_service.py - stdlib-only test that starts the service on a free "
    "port, exercises every route above including the error cases, prints "
    "'all tests passed' and exits 0 on success. "
    "(3) Dockerfile - python:3.12-slim, no pip install, runs the service. "
    "(4) README.md - how to run the service and the test. "
    "Acceptance: `python3 test_service.py` exits 0 printing 'all tests passed', "
    "verified independently by Checker from a clean state. "
    "Planner: post one stage plan mentioning Builder. Builder: build it, run "
    "the test yourself, hand evidence to Checker. Checker: rerun the test "
    "yourself and post a verdict starting with PASS or FAIL mentioning "
    "Planner and Driver."
)


def seat_key(seat):
    # Keys arrive via environment from the operator's secret store.
    return os.environ[f"BAND_{seat.upper()}_KEY"].strip()


async def agent_me(api_key):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://api.band.ai/api/v1/agent/me",
                        headers={"X-API-Key": api_key})
        print("agent/me status", r.status_code, flush=True)
        r.raise_for_status()
        data = r.json()
        return data.get("data", data)


async def main():
    keys = {seat: seat_key(seat) for seat in SEATS}
    print("keys fetched, lengths:", {s: len(k) for s, k in keys.items()},
          flush=True)
    me = {}
    for seat, key in keys.items():
        info = await agent_me(key)
        me[seat] = {"id": info.get("id"), "name": info.get("name"),
                    "handle": info.get("handle")}
        print(seat, me[seat]["name"], me[seat]["handle"],
              "id-prefix", str(me[seat]["id"])[:8], flush=True)

    driver = AsyncRestClient(api_key=keys["driver"])
    room_id = os.environ.get("ROOM_ID")
    if not room_id:
        resp = await driver.agent_api_chats.create_agent_chat(
            chat=ChatRoomRequest(title="Dark Factory stage-1 run 2026-12-22"),
            request_options=DEFAULT_REQUEST_OPTIONS)
        room = getattr(resp, "data", resp)
        room_id = getattr(room, "id", None) or room["id"]
    print("room created", room_id, flush=True)
    for seat in ("planner", "builder", "checker"):
        try:
            await driver.agent_api_participants.add_agent_chat_participant(
                room_id,
                participant=ParticipantRequest(participant_id=me[seat]["id"]),
                request_options=DEFAULT_REQUEST_OPTIONS)
            print("added", seat, flush=True)
        except Exception as exc:
            print("add", seat, "skipped:", type(exc).__name__, flush=True)

    agents = []
    for seat in ("planner", "builder", "checker", "driver"):
        agents.append(await start_seat(seat, me[seat]["id"], keys[seat]))
    await asyncio.sleep(3)

    await driver.agent_api_messages.create_agent_chat_message(
        room_id,
        message=ChatMessageRequest(
            content="@Planner " + JOB,
            mentions=[ChatMessageRequestMentionsItem(
                id=me["planner"]["id"], name="Planner",
                handle=me["planner"]["handle"], kind="mention")]),
        request_options=DEFAULT_REQUEST_OPTIONS)
    print("job posted, waiting for Checker verdict", flush=True)

    deadline = time.time() + int(os.environ.get("RUN_TIMEOUT", "1500"))
    seen, verdict, transcript = set(), None, []
    while time.time() < deadline:
        resp = await driver.agent_api_messages.list_agent_messages(
            room_id, status="all", sort_order="asc", limit=100,
            request_options=DEFAULT_REQUEST_OPTIONS)
        for msg in getattr(resp, "data", []) or []:
            mid = getattr(msg, "id", None)
            if mid in seen:
                continue
            seen.add(mid)
            sender = getattr(msg, "sender_name", None) or getattr(
                getattr(msg, "sender", None), "name", None)
            content = getattr(msg, "content", "") or ""
            transcript.append({"id": mid, "sender": sender,
                               "content": content,
                               "created_at": str(getattr(msg, "created_at", ""))})
            print(f"[{sender}] {content[:400]}", flush=True)
            if sender == "Checker" and content.strip().lower().startswith(
                    ("pass", "fail")):
                verdict = content.strip().splitlines()[0][:200]
        if verdict:
            break
        await asyncio.sleep(5)

    # give closing messages a moment, then export whatever the room holds
    await asyncio.sleep(10)
    resp = await driver.agent_api_messages.list_agent_messages(
        room_id, status="all", sort_order="asc", limit=100,
        request_options=DEFAULT_REQUEST_OPTIONS)
    final = []
    for msg in getattr(resp, "data", []) or []:
        sender = getattr(msg, "sender_name", None) or getattr(
            getattr(msg, "sender", None), "name", None)
        final.append({"id": getattr(msg, "id", None), "sender": sender,
                      "content": getattr(msg, "content", "") or "",
                      "created_at": str(getattr(msg, "created_at", ""))})
    export = {"room_id": room_id, "title": "Dark Factory stage-1 run 2026-12-22",
              "exported_via": "BAND REST list_agent_messages (driver identity)",
              "participants": {s: me[s]["name"] for s in me},
              "verdict": verdict, "messages": final}
    (ROOT / "room.json").write_text(json.dumps(export, indent=2))
    print("room.json written, messages:", len(final), "verdict:", verdict,
          flush=True)
    return 0 if verdict and verdict.lower().startswith("pass") else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
