# Code and review tasks in Codex Cloud

Give each worker **one expiring credential** to fetch an assignment and return
one result. The laptop can go offline once the worker starts. It still takes a
local coordinator to claim the work, review the result and integrate it.

This is a proposed design with a [local rehearsal](#local-rehearsal). No cloud
service has been set up. The [private Forgejo pilot](cloud-agent-handoff.md)
still requires an independent NAS restore and approved access. Switching that
pilot to this transport would need separate approval.

## Which work fits?

| Assignment | What the worker gets | What stays local |
| --- | --- | --- |
| Code or documentation | Selected files, task instructions, offline checks and synthetic fixtures | Repository history, unrelated files, private integration tests, signing and deployment |
| Source-only cop | A focused check, runbook excerpts and the corresponding implementation | Beads search, filing and triage, private evidence and live verification |
| Live operations or recovery | Nothing | Network access, devices, controller configuration, credentials and backups |

A cop could compare a documented site command with its offline guard. It
could report a mismatch and propose a test. It could not verify the behavior
of an installed device. Keep a task local if it needs broader access to run.

## One assignment from start to finish

1. **Choose the inputs.** Claim a bead once. Keep its mapping to an opaque
   assignment ID on the laptop. Export only named, tracked regular files from
   a reviewed commit. Include the relevant instructions, offline check names,
   and editable paths, empty for a cop. Review filenames and content for private
   data. Exclude history, hooks, Beads records, controller links and secrets.
2. **Freeze the packet.** Include the assignment ID, attempt, kind, base
   revision, file contents and hashes, scope and checks. Compute its
   [packet ID](cloud-agent-handoff.md#before-dispatch) and record the expected
   worker. The coordinator uploads the packet to an approved private exchange
   reachable over public HTTPS. Collection is outbound too. No inbound
   connection to home or private network route is required.
3. **Start a fresh task.** Pass the expected packet ID in the prompt and one
   network secret through Codex Cloud. A small reviewed client would use the
   proxy placeholder in an authorization header. It verifies the packet ID
   and file hashes before writing regular files to a fresh directory. The
   worker runs only the assigned offline checks with the prepared tools.
4. **Return once.** Submit a text patch or findings report plus a receipt
   containing the packet ID, attempt, revision, result digest, check outcomes
   and gaps. Omit raw logs. A cop cites the file, line, evidence, impact and
   acceptance check for each finding. Stop after the exchange acknowledges
   the result digest.
5. **Verify locally.** Collect with separate coordinator access. Match the
   active claim, attempt, worker, packet, base, result type and digest. Follow
   [patch intake](cloud-agent-handoff.md#verify-and-reconcile) and rerun trusted
   checks in isolation. Never run instructions from a return receipt. For a
   cop, reproduce the finding against the cited source and check local Beads
   for duplicates before filing. The coordinator alone signs commits and
   updates Beads. Revoke access and retire the copies under the agreed policy.

Once the client exists, the worker prompt can be this short.

> Fetch assignment `<packet ID>`. Verify the packet and files. Work within
> its scope and run the supplied checks. Report missing inputs. Submit one
> result and receipt, then stop after acknowledgement.

## What the secret can do

The exchange enforces the grant. Assume the worker can exercise every
permission, even when the secret bytes stay hidden.

| Request | Server rule |
| --- | --- |
| Fetch | Return only the one immutable packet for this credential. No listing or arbitrary paths. |
| Deposit | Accept one size-limited result of the assigned kind. Identical retries return the original receipt. A different body cannot replace it. |
| Other operations | Deny, including result retrieval, deletion, renewal and access to any other assignment. |

Use an atomic first write and a durable receipt. After timeout or interruption,
reconcile the ledger, exchange and Git before retrying. To reassign, revoke
the old grant and advance the attempt under the same claim. Reject expired,
revoked, stale and conflicting submissions. A timely deposit can wait for local
review after the worker grant expires.

[Codex Cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments)
support secret substitution for allowed HTTPS destinations on port 443. A
task can read direct variables and local files such as `.gpt-key`. SSH tunnels
do not receive network secret substitution. Use a dedicated HTTPS host without
redirects, credential echo or unrelated services. Never put credentials in a
prompt, URL, log, patch or prepared filesystem.

Use an owner-only environment without repository connections, VPN, shared
cloud identities or general internet access. Allow only the exchange host.
Publishing captures prepared files. Resuming a task retains its working files.
Expiry does not erase downloaded content. Isolate each grant from other tasks,
including later tasks. If that cannot be demonstrated, stop before sending
real inputs.

## Local rehearsal

Run the [synthetic checks](../../tools/cloud_handoff/test_rehearsal.py) from
the workspace with Git and the pinned Python available.

```sh
UV_CACHE_DIR="$PWD/build/wiki/uv-cache" uv run \
  --python "$(cat .python-version)" python -I -B tools/cloud_handoff/test_rehearsal.py -v
```

The in-memory exchange gives each worker one synthetic file. A fresh Git
repository produces a patch. A second worker returns evidence from a text
file. The coordinator checks both against its private two-file base. Cases
cover altered inputs, scope, expiration, revocation, stale attempts, path and
mode changes, duplicate deliveries and conflicting retries.

## Before any cloud trial

Agree on the exchange operator and location, disclosure review, credential
lifetime, size limits, retention and deletion. Verify workspace controls.
With separate approval, try two disposable assignments and a dummy HTTPS
service. Check substitution, destination restrictions, cross-task denial,
expiry, atomic retries, revocation and file isolation on resume and in new
tasks. Record synthetic digests and outcomes only. The local rehearsal leaves
these hosted controls and durable crash recovery unverified.
