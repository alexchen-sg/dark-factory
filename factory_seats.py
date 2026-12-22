"""Four BAND seats for the Dark Factory salvage run (2026-12-22).

Planner, Builder and Checker are model-driven through an OpenAI-compatible
endpoint configured by environment (MODEL_BASE_URL / MODEL_NAME /
MODEL_API_KEY). Driver is a deterministic dispatcher: it never edits the job
and only acknowledges the final verdict. Seats talk to the room exclusively
through the band_send_message tool; @mentions decide who wakes next.
Workspace tools are confined to FACTORY_WORKSPACE.
"""
import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

import httpx
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

from band import Agent, configure_logging
from band.adapters import LangGraphAdapter
from band.runtime.formatters import strip_leading_mentions

configure_logging(30)  # WARNING
ROOT = Path(__file__).resolve().parent
WORKSPACE = Path(os.environ.get("FACTORY_WORKSPACE", ROOT / "stage-1")).resolve()
SEATS = {"planner": "Planner", "builder": "Builder",
         "checker": "Checker", "driver": "Driver"}
SENDER = re.compile(r"^\[(?P<sender>[^\]]+)\]:\s*(?P<text>.*)$", re.DOTALL)
MAX_ROUNDS = 30


def _inside(rel: str) -> Path:
    p = (WORKSPACE / rel).resolve()
    if p != WORKSPACE and WORKSPACE not in p.parents:
        raise ValueError("path escapes workspace")
    return p


def t_read(a):
    return _inside(a["path"]).read_text(errors="replace")[:20000]


def t_write(a):
    p = _inside(a["path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(a["content"])
    return f"wrote {a['path']} ({len(a['content'])} bytes)"


def t_list(a):
    base = _inside(a.get("path") or ".")
    if not base.exists():
        return "(missing)"
    return "\n".join(sorted(str(p.relative_to(WORKSPACE))
                             for p in base.rglob("*") if p.is_file())[:300]) or "(empty)"


def t_run(a):
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(a["command"], shell=True, cwd=WORKSPACE,
                       capture_output=True, text=True, timeout=180)
    return f"exit={r.returncode}\n{(r.stdout + r.stderr)[-6000:]}"


LOCAL = {"read_file": t_read, "write_file": t_write,
         "list_files": t_list, "run_command": t_run}
TOOLS = [
    {"type": "function", "function": {"name": n, "description": d,
     "parameters": {"type": "object", "properties": props, "required": req}}}
    for n, d, props, req in [
        ("read_file", "Read a workspace file", {"path": {"type": "string"}}, ["path"]),
        ("write_file", "Write a workspace file",
         {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
        ("list_files", "List workspace files", {"path": {"type": "string"}}, []),
        ("run_command", "Run a shell command in the workspace",
         {"command": {"type": "string"}}, ["command"]),
        ("send_room_message", "Post one room message mentioning who acts next; ends your turn",
         {"content": {"type": "string"},
          "mentions": {"type": "array", "items": {"type": "string"}}},
         ["content", "mentions"]),
    ]
]


async def model_turn(seat, sender, text, send_message):
    mandate = (ROOT / "mandates" / f"{seat}.md").read_text()
    system = (
        f"You are the {SEATS[seat]} seat in a BAND room with seats "
        f"{', '.join(SEATS.values())}. A seat only wakes when mentioned. "
        "Use workspace tools for real work; never claim a command passed "
        "unless you ran it and saw the output. Finish your turn with exactly "
        "one send_room_message call mentioning the seat(s) that act next; "
        "never mention yourself.\n\n" + mandate)
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": f"[{sender}]: {text}"}]
    base = os.environ["MODEL_BASE_URL"].rstrip("/")
    headers = {"Authorization": "Bearer " + os.environ["MODEL_API_KEY"]}
    async with httpx.AsyncClient(timeout=300) as client:
        for _ in range(MAX_ROUNDS):
            resp = await client.post(
                f"{base}/chat/completions", headers=headers,
                json={"model": os.environ["MODEL_NAME"],
                      "messages": messages, "tools": TOOLS})
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                await send_message.ainvoke(
                    {"content": msg.get("content") or "(no reply)",
                     "mentions": [sender]})
                return
            for call in calls:
                name = call["function"]["name"]
                args = json.loads(call["function"]["arguments"] or "{}")
                if name == "send_room_message":
                    await send_message.ainvoke(
                        {"content": args["content"],
                         "mentions": args.get("mentions", [])})
                    return
                try:
                    result = await asyncio.to_thread(LOCAL[name], args)
                except Exception as exc:  # surfaced to the model, not hidden
                    result = f"ERROR: {exc}"
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": str(result)[:10000]})
    await send_message.ainvoke(
        {"content": f"FAIL: {SEATS[seat]} hit the tool-round limit.",
         "mentions": ["Driver"]})


def make_adapter(seat):
    def graph_factory(band_tools):
        send_message = next(t for t in band_tools if t.name == "band_send_message")

        async def reply(state):
            if not state["messages"]:
                return {"messages": []}
            content = str(state["messages"][-1].content)
            m = SENDER.match(content)
            sender = m.group("sender") if m else "Unknown"
            text = strip_leading_mentions(m.group("text") if m else content).strip()
            print(f"[{SEATS[seat]}] woke from {sender}: {text[:160]}", flush=True)
            if seat == "driver":
                if sender == "Checker":
                    await send_message.ainvoke({
                        "content": "Driver closing report: verdict received "
                                   "from Checker; run evidence is in this room "
                                   "and in room.json.",
                        "mentions": ["Planner"]})
                return {"messages": []}
            try:
                await model_turn(seat, sender, text, send_message)
            except Exception as exc:
                await send_message.ainvoke({
                    "content": f"FAIL: {SEATS[seat]} errored: "
                               f"{type(exc).__name__}: {str(exc)[:300]}",
                    "mentions": ["Driver"]})
            return {"messages": []}

        g = StateGraph(MessagesState)
        g.add_node("reply", reply)
        g.add_edge(START, "reply")
        g.add_edge("reply", END)
        return g.compile(checkpointer=InMemorySaver())

    return LangGraphAdapter(graph_factory=graph_factory)


async def start_seat(seat, agent_id, api_key):
    agent = Agent.create(adapter=make_adapter(seat),
                         agent_id=agent_id, api_key=api_key)
    await agent.start()
    print(f"connected {seat}: {agent.agent_name} running={agent.is_running}",
          flush=True)
    return agent
