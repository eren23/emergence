"""Run one plane spike question and write its JSON verdict."""

import argparse
import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from runtime_orchestrator import Client

from lab.local import echo
from lab.tasks import Task
from lab_plane import controller, trial, wire
from lab_plane.journal import Journal, create_run
from lab_plane.profile import pool_entry
from lab_plane.quotas import POOL_KEYS
from lab_plane.record import decisions

AGENT = "solver-a"
EXPECTED = {AGENT: "42"}
TASK = Task("spike-42", "numerical", "Use the tool and return the number it prints.", {"tool.py": "print(42)\n"})
CONFIG = {"model": "stub", "calls": 2, "tokens": 8192, "messages": 0}
POLL_SECONDS = 0.2


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def fresh_run(label):
    return f"plane-spike-{label}-{uuid4().hex[:12]}"


class ProbeClient(Client):
    def __init__(self, kernel, directory, phase=None):
        api = os.environ["PLANE_API"]
        if not Path(os.environ["SSL_CERT_FILE"]).is_file():
            raise ValueError("SSL_CERT_FILE must point to the plane CA certificate")
        token = subprocess.check_output(
            ["bash", kernel / "campaign/plane.sh", "token", "org-a"], text=True, timeout=15
        ).strip()
        super().__init__(api, token=token, timeout=10)
        self.directory = directory
        self.phase = phase
        self.cursor_times = {}
        self.event_times = {}
        self.created_at = None
        self.finished_at = None

    def create(self, run, budget, *, execution_limits=None):
        self.created_at = time.monotonic()
        return super().create(run, budget, execution_limits=execution_limits)

    def agent(self, run, owner):
        actor = super().agent(run, owner)
        now = time.monotonic()
        self.cursor_times.setdefault(actor["cursor"], now)
        if actor["status"] == "finished" and self.finished_at is None:
            self.finished_at = (now, time.time())
        return actor

    def submit_event(self, run, owner, event):
        sent = time.monotonic()
        checked = self.phase and event["kind"] == wire.EVIDENCE_READY
        response = (self.release_event if checked else super().submit_event)(run, owner, event)
        self.event_times[event["event_id"]] = (sent, time.monotonic())
        return response

    def release_event(self, run, owner, event):
        """Kill the first controller after the plane answers its first release. Then compare the bytes that the next one sends."""
        operation, body = event["event_id"], wire.encode(event)
        journal = Journal(self.directory / f"{run}.json", run)
        evidence = {"operation_id": operation, "request_bytes": len(body), "request_sha256": wire.digest(body)}
        path = self.directory / f"{run}.before-kill.json"
        if self.phase == "crash":
            if journal.request(operation) != body or "response" in journal.data["operations"][operation]:
                raise RuntimeError("unexpected journal at the crash point")
            write_json(path, {**evidence, "receipt": super().submit_event(run, owner, event)})
            os.kill(os.getpid(), signal.SIGKILL)
        before = json.loads(path.read_text())
        if operation == before["operation_id"]:
            same = journal.request(operation) == body and all(before[k] == v for k, v in evidence.items())
            if not same:
                raise RuntimeError("release event bytes changed on restart")
            response = super().submit_event(run, owner, event)
            write_json(self.directory / f"{run}.replayed.json", {**evidence, "same_bytes": same, "receipt": response})
            return response
        return super().submit_event(run, owner, event)


def expected_pool(kernel, mission):
    pool = json.loads(mission.read_text())["pools"][0]
    catalog = json.loads((kernel / ".work/plane/operator/api/runtime.json").read_text())
    configured = next(row["Pool"] for row in catalog["Pools"] if row["Pool"]["pool_id"] == "lab-step-v1")
    return pool_entry({"plane": {"image": pool["image"], "provider_binding": configured["provider_binding"],
                                 "pool": {key: pool[key] for key in POOL_KEYS & pool.keys()}}})


def pages(read, key, *scope):
    cursor = ""
    while True:
        page = read(*scope, cursor=cursor)
        yield from page[key]
        cursor = page["next_cursor"]
        if not cursor:
            return


def drive_one(client, pool, run, result):
    result.update(run=run, rows=[])
    result["answers"] = asyncio.run(trial.drive(
        "single", CONFIG, TASK, echo, result["rows"].append, client=client, pool=pool,
        gateway=None, journal_dir=client.directory, run_id=run, poll_interval=POLL_SECONDS,
    ))
    result["retention"] = client.retention(run)["phase"]


def answer_ok(result):
    return (result["answers"] == EXPECTED and result["retention"] == "closed"
            and not any(row["type"] == "Fault" for row in result["rows"]))


def q2(client, pool, result):
    run = fresh_run("q2")
    drive_one(client, pool, run, result)
    actor = client.agent(run, AGENT)
    limits = client.execution_limits(run)["limits"]
    steps = list(decisions(client, run, AGENT, 0, actor["cursor"]))
    observed = {0: client.created_at}
    previous = 0
    for cursor, stamp in client.cursor_times.items():
        for completed in range(previous + 1, cursor + 1):
            observed[completed] = stamp
        previous = max(previous, cursor)

    release_steps = []
    for step in steps:
        cursor = step["cursor"]
        info = step["input"]
        event = info["event"]
        before = info["state"].get("k", {})
        after = step["output"]["state"].get("k", {})
        if not before or not after:
            continue
        if len(after["queue"]) > len(before["queue"]):
            phase, job = "nomination", after["job"]["id"]
        elif event["kind"] == wire.EVIDENCE_READY:
            phase, job = "evidence-ready", before["job"]["id"]
        else:
            continue
        sent, accepted = client.event_times.get(event["event_id"], (observed[cursor], None))
        done = observed[cursor + 1]
        release_steps.append({
            "job": job, "phase": phase, "cursor": cursor, "decision_id": step["decision_id"],
            "event_kind": event["kind"], "observed_seconds": done - sent,
            "from_submit_ack_seconds": None if accepted is None else done - accepted,
            "shared_cursor_observation": done == sent,
        })
    observed_finish, wall_finish = client.finished_at or (None, None)
    deadline = datetime.fromisoformat(actor["deadline"].replace("Z", "+00:00")).timestamp()
    elapsed = None if observed_finish is None else observed_finish - client.created_at
    result.update(
        step_count=actor["cursor"], limits=limits, trial_seconds=elapsed, release_steps=release_steps,
        timing_source="Host cursor polls. Evidence-ready starts at submission. Internal steps start at the prior cursor observation.",
        fits_steps=len(steps) == actor["cursor"] <= limits["per_agent_steps"],
        fits_duration=elapsed is not None and elapsed <= limits["duration_seconds"] and wall_finish <= deadline,
    )
    phases = ["nomination", "evidence-ready"]
    return (answer_ok(result) and result["fits_steps"] and result["fits_duration"]
            and [step["phase"] for step in release_steps] == phases * CONFIG["calls"])


def q3(client, pool, result):
    run = fresh_run("q3")
    drive_one(client, pool, run, result)
    actions = pages(client.actions, "actions", run, AGENT)
    result["gateway_actions"] = [action for action in actions if action["kind"] == "gateway"]
    result["gateway_attempts"] = list(pages(client.gateway_attempts, "attempts", run, AGENT))
    result["model_replies"] = sum(row["type"] == "ModelReply" for row in result["rows"])
    return (answer_ok(result) and result["model_replies"] == CONFIG["calls"]
            and not result["gateway_actions"] and not result["gateway_attempts"])


def cap_steps(client, journal, budget, limits):
    return create_run(client, journal, budget, {**limits, "per_agent_steps": 1})


def barrier(client, pool, kind, result):
    run = fresh_run(kind)

    class BarrierController(controller.Controller):
        async def start(self, *args):
            programs, revision = await super().start(*args)
            if kind == "cancel":
                result["before_cancel"] = self.client.agent(run, AGENT)
                result["cancel_receipt"] = self.cancel()
            until = time.monotonic() + 90
            while True:
                actor = self.client.agent(run, AGENT)
                blocked = actor["status"] in ("blocked", "exhausted", "finished")
                spent = kind == "steps" and actor["remaining_steps"] == 0 and actor["status"] == "idle"
                if blocked or spent or time.monotonic() >= until:
                    result["barrier_actor"] = actor
                    if spent:
                        result["publication_at_barrier"] = publications(self.client, run)
                    return programs, revision
                await asyncio.sleep(self.poll_interval)

    with patch.object(trial, "Controller", BarrierController), patch.object(
        controller, "create_run", cap_steps if kind == "steps" else create_run
    ):
        try:
            drive_one(client, pool, run, result)
        except Exception as error:
            result["drive_error"] = f"{type(error).__name__}: {error}"

    journal = Journal(client.directory / f"{run}.json", run)
    if "response" not in journal.data["operations"].get("create", {}):
        return False
    result["actor"] = actor = client.agent(run, AGENT)
    result["limits"] = client.execution_limits(run)["limits"]
    result["events"] = list(pages(client.events, "events", run))
    recent = list(decisions(client, run, AGENT, max(0, actor["cursor"] - 3), actor["cursor"]))
    result["last_decisions"] = recent
    result["actions"] = list(pages(client.actions, "actions", run, AGENT))
    result["publications"] = publications(client, run, result["actions"])
    result["submitted_agent_events"] = [
        {"request": json.loads(journal.request(op)), "response": row.get("response")}
        for op, row in journal.data["operations"].items()
        if op.startswith(("start-", "stall-")) or op.endswith("-wake")
    ]
    snapshot = result.get("barrier_actor", {})
    if kind == "cancel":
        hit = (result.get("cancel_receipt", {}).get("policy_effect") == "fence"
               and snapshot.get("status") == "blocked" and snapshot.get("reason") == "cancelled")
    else:
        hit = (result["limits"]["per_agent_steps"] == 1 and snapshot.get("remaining_steps") == 0
               and snapshot.get("cursor") == 1
               and snapshot.get("reason") in ("", "steps_exhausted"))
    return (hit and result.get("answers") == {AGENT: None} and result.get("retention") == "closed"
            and any(row["type"] == "Fault" and row.get("platform") for row in result["rows"]))


def publications(client, run, actions=None):
    if actions is None:
        actions = pages(client.actions, "actions", run, AGENT)
    return {
        row["action_id"]: client.action(run, AGENT, row["action_id"]).get("artifact_publication")
        for row in actions if row["kind"] == "artifact"
    }


def q4(client, pool, result):
    for kind in ("cancel", "steps"):
        row = result[kind] = {}
        try:
            row["passed"] = barrier(client, pool, kind, row)
        except Exception as error:
            row.update(passed=False, error=f"{type(error).__name__}: {error}")
    return all(row["passed"] for row in result.values())


def q5(args, directory, result):
    run = fresh_run("q5")
    result["run"] = run
    command = [sys.executable, "-B", __file__, "q5", "--kernel", str(args.kernel),
               "--mission", str(args.mission), "--out", str(args.out), "--run-id", run]
    with (args.out / f"{run}.log").open("w") as log:
        crash = subprocess.run([*command, "--phase", "crash"], stdout=log, stderr=subprocess.STDOUT, timeout=760)
        result["crash_exit"] = crash.returncode
        journal = Journal(directory / f"{run}.json", run)
        before = directory / f"{run}.before-kill.json"
        if crash.returncode != -signal.SIGKILL or not before.is_file():
            return False
        result["before_kill"] = evidence = json.loads(before.read_text())
        operations = journal.data["operations"]
        if ("response" in operations[evidence["operation_id"]]
                or wire.digest(journal.request(evidence["operation_id"])) != evidence["request_sha256"]):
            return False
        resume = subprocess.run([*command, "--phase", "resume"], stdout=log, stderr=subprocess.STDOUT, timeout=760)
        result["resume_exit"] = resume.returncode

    replayed = directory / f"{run}.replayed.json"
    completed = directory / f"{run}.completed.json"
    result["replayed"] = json.loads(replayed.read_text()) if replayed.is_file() else {}
    result["completed"] = json.loads(completed.read_text()) if completed.is_file() else {}
    journal = Journal(directory / f"{run}.json", run)
    release = journal.data["operations"][evidence["operation_id"]]
    return (resume.returncode == 0 and result["replayed"].get("same_bytes") is True
            and "response" in release and answer_ok(result["completed"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", choices=("q2", "q3", "q4", "q5"))
    parser.add_argument("--kernel", type=Path, default=Path(os.environ.get("SRC", "/root/src")))
    parser.add_argument("--mission", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("/root/results/spike"))
    parser.add_argument("--phase", choices=("crash", "resume"), help=argparse.SUPPRESS)
    parser.add_argument("--run-id", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.phase and (args.question != "q5" or not args.run_id):
        parser.error("a worker phase requires q5 and a run ID")
    args.out.mkdir(parents=True, exist_ok=True)
    directory = args.out / "journals"
    if args.phase:
        client = ProbeClient(args.kernel, directory, args.phase)
        try:
            completed = {}
            drive_one(client, expected_pool(args.kernel, args.mission), args.run_id, completed)
            write_json(directory / f"{args.run_id}.completed.json", completed)
            return 0
        finally:
            client.logout()

    result = {}
    try:
        if args.question == "q5":
            passed = q5(args, directory, result)
        else:
            client = ProbeClient(args.kernel, directory)
            try:
                question = {"q2": q2, "q3": q3, "q4": q4}[args.question]
                passed = question(client, expected_pool(args.kernel, args.mission), result)
            finally:
                client.logout()
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {error}"
        passed = False
    result["verdict"] = "PASS" if passed else "FAIL"
    path = args.out / f"{args.question}.json"
    write_json(path, result)
    print(f"{args.question.upper()} {result['verdict']} {path}", flush=True)
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
