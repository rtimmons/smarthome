"""Set the local Codex reviewer, or inspect settings without changing them."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import tomllib
from uuid import UUID

EXPECTED = dict(approval_policy="on-request", sandbox_mode="workspace-write",
                approvals_reviewer="auto_review")
ROLES = {
    "coordinator": ("gpt-6.3-astra", "max"),
    "inherit": ("gpt-6.3-astra", "max"),
    "sol": ("gpt-6.2-sol", "medium"),
    "luna": ("gpt-6-luna", "high"),
}


class CheckError(Exception):
    """Only fixed, non-sensitive descriptions are safe to include in reports."""


def settings(values, keys):
    # Never log the config, conversation, commands, tool output or credentials.
    result = {}
    for key in keys:
        value = values.get(key)
        result[key] = value if isinstance(value, str) and re.fullmatch(
            r"[a-z0-9_.-]{1,48}", value) else "unknown"
    return result


def session(home, role, report):
    # Local desktop rollouts are diagnostic evidence, not a stable API.
    thread = str(UUID(os.environ.get("CODEX_THREAD_ID", "")))
    files = list((home / "sessions").glob(f"????/??/??/*-{thread}.jsonl"))
    if len(files) != 1 or files[0].is_symlink():
        raise CheckError("Current local session unavailable.")
    initial = turn = active = None
    with files[0].open("rb") as source:
        for line in source:
            if b'turn_context' not in line and b'thread_settings_applied' not in line:
                continue
            item = json.loads(line)
            payload = item.get("payload", {})
            if item["type"] == "turn_context":
                turn = payload
            elif item["type"] == "event_msg" and payload.get("type") == "thread_settings_applied":
                active = payload["thread_settings"]
                if initial is None:
                    initial = active.get("approvals_reviewer")
    if not turn or not active:
        raise CheckError("No recorded turn and reviewer settings for this chat.")
    actual = {
        **active,
        "sandbox_mode": turn["sandbox_policy"]["type"],
        "initial_reviewer": initial,
        "turn_reviewer": turn.get("approvals_reviewer"),
    }
    if role in ROLES:
        model, effort = ROLES[role]
        report["expected"].update(model=model, reasoning_effort=effort,
                                  initial_reviewer="auto_review", turn_reviewer="auto_review")
    report["actual"] = settings(actual, (*EXPECTED, "initial_reviewer", "turn_reviewer",
                                         "model", "reasoning_effort"))


def private_copy(directory, prefix, data):
    with tempfile.NamedTemporaryFile(dir=directory, prefix=prefix, delete=False) as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
        return Path(output.name)


def install(path, raw, config, report):
    if any(config.get(k) != EXPECTED[k] for k in ("approval_policy", "sandbox_mode")):
        raise CheckError("Check the existing sandbox and approval policy before updating.")
    if "default_permissions" in config or "profile" in config:
        raise CheckError("Inspect the selected permissions or profile before updating.")
    if config.get("approvals_reviewer") == "auto_review":
        return
    if config.get("approvals_reviewer") != "user":
        raise CheckError("Expected an explicit user or auto_review reviewer.")
    # Preserve comments, line endings and all other settings, including nested reviewers.
    candidate, count = re.subn(
        rb"""(?m)^([ \t]*approvals_reviewer[ \t]*=[ \t]*["'])user(["'][ \t]*(?:#[^\r\n]*)?\r?$)""",
        rb"\g<1>auto_review\g<2>", raw, count=1,
    )
    if count != 1 or tomllib.loads(candidate.decode()) != {**config, "approvals_reviewer": "auto_review"}:
        raise CheckError("Could not isolate the top-level reviewer setting.")
    backup = private_copy(path.parent, "config.toml.before-beads-", raw)
    report["backup"] = str(backup)
    if backup.read_bytes() != raw:
        raise CheckError("Backup verification failed.")
    staged = private_copy(path.parent, ".beads-review-", candidate)
    try:
        if path.is_symlink() or path.read_bytes() != raw:
            raise CheckError("Configuration changed during the update. Review it and retry.")
        os.replace(staged, path)
        report["changed"] = True
    finally:
        staged.unlink(missing_ok=True)
    if path.read_bytes() != candidate:
        raise CheckError("Configuration changed after replacement. Check the backup.")


def configuration(home, apply, report):
    path = home / "config.toml"
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        raise CheckError("Expected your own regular, unlinked Codex configuration file.")
    raw = path.read_bytes()
    config = tomllib.loads(raw.decode())
    if apply:
        report["before"] = settings(config, EXPECTED)
        install(path, raw, config, report)
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    report["actual"] = settings(config, (*EXPECTED, "model", "model_reasoning_effort"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare saved defaults, read only")
    mode.add_argument("--session", choices=["current", *ROLES],
                      help="compare current local session settings, read only")
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    apply = not (args.session or args.check)
    report = dict(expected=EXPECTED.copy(), changed=False, status="UNVERIFIED")
    diagnostic = None
    if apply:
        diagnostic = tempfile.NamedTemporaryFile(mode="w", prefix="smarthome-approvals-",
                                                 suffix=".json", delete=False)
        print(f"Diagnostics at {diagnostic.name}", flush=True)
    try:
        if args.session:
            session(home, args.session, report)
        else:
            configuration(home, apply, report)
        matched = all(report["actual"][key] == value for key, value in report["expected"].items())
        report["status"] = "PASS" if matched else "MISMATCH"
    except CheckError as exc:
        report["error"] = str(exc)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report["error"] = f"Cannot verify local data ({type(exc).__name__})."
    output = json.dumps(report, indent=2)
    print(output)
    if diagnostic:
        with diagnostic:
            diagnostic.write(output + "\n")
    return {"PASS": 0, "MISMATCH": 1, "UNVERIFIED": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
