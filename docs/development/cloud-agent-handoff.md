# Private Forgejo task handoff

A local coordinator keeps the [tracker](../../.beads/WORKFLOW.md), reviews
the source and integrates each result. The pilot needs a successful independent
NAS recovery drill and approved private access for both workers. Nothing here
authorizes provisioning, publication or deployment.

For a task that can run without a private network connection, see the
[Codex Cloud proposal](codex-cloud-tasks.md). The coordinator retains the
same claim and review responsibilities under either design.

## Before dispatch

1. Choose exactly two ready, authorized tasks with disjoint files, generated
   outputs and dependencies. Favor self-contained checks with synthetic data.
   Verify their bases are available from private Forgejo. If work depends on
   unpublished code, a sibling module or an unapproved source, choose another
   task or obtain approval to provide the required source first.
2. Claim each bead once on the coordinator with a distinct actor. Save its
   immutable packet, attempt number, assigned worker, return location and
   digest in private coordinator state. Compute the packet ID as SHA-256 of
   UTF-8 JSON with sorted keys and compact separators, using
   `json.dumps(packet, sort_keys=True, separators=(",", ":"))`.
   Serialize tracker writes. Check the existing assignment and receipt before
   dispatch and on every retry.
3. Approve the contents and history visible to the specific worker. A
   path allowlist limits edits. The worker can still read the repository. If a complete
   repository would disclose unrelated private inputs, use a reviewed
   minimal private source repository with its own pinned commit, or stop.
   Include the applicable contribution rules and runtime requirements.
   Never copy the tracker, logs, controller tree, bootstrap release, escrow,
   signing keys, agent socket or live credentials into the worker environment.

| Access | Required limit |
| --- | --- |
| Network | An approved worker route to private DNS and `git-ssh.home.arpa:2222` only. Authenticate the exact `[git-ssh.home.arpa]:2222` pin from an independently verified public host key. Stop on a mismatch. Install no general LAN tunnel. |
| Source | A distinct temporary read-only key for each authorized worker and source repository. Verify `refs/heads/main` and the exact packet SHA from that worker. No access to unrelated modules. |
| Return | A separate, expiring writer scoped to that worker's dedicated private intake repository. Use one ref per packet. Disable CI, hooks with secrets and publication. No source-repository write access. The coordinator reads returns with separate read-only access. |
| Execution | Fetch in a short-lived transfer environment with strict host checking, batch mode, explicit identity, no agent, no global Git config, no hooks or recursive submodules. Run reviewed checks offline without the transfer keys or controller mounts. Revoke grants after intake or cancellation. |

The [module list](../../workspace-modules) and
[checkout transport](../../tools/checkout/bootstrap_modules.py) describe the
approved controller endpoints. The controller's read-only keys remain local.
Recheck permissions from the worker environment before sending a real task.

## Packet and return

The synthetic task needs Python 3.14.11, Git and only the Printer source.
A paired task would list each required repository and full revision separately.
This example changes no printer behavior and runs no service.

```json
{
  "bead": "synthetic-001",
  "attempt": 1,
  "repository": "ryan/printer",
  "base": "8f80eb6addb319c8117301a32182129fb08211c5",
  "paths": ["tests/test_dispatch_fixture.py"],
  "checks": ["python -I -B tests/test_dispatch_fixture.py"],
  "task": "Add one synthetic whitespace test using unittest."
}
```

Start in a fresh detached checkout of the pinned base. Confirm
`git rev-parse HEAD` and an empty `git status --porcelain`. For this rehearsal,
add a single `unittest.TestCase` asserting that stripping spaces from
`"  synthetic  "` yields `"synthetic"`, with a `unittest.main()` entry point.
Run the named check and prepare a patch outside the checkout.

```sh
git add -- tests/test_dispatch_fixture.py
git diff --cached --check
git diff --cached --name-status
git diff --cached --binary --full-index > ../candidate.patch
shasum -a 256 ../candidate.patch
```

Review the full patch and filenames for credentials and media identifiers.
The transfer step stores only the patch and a short receipt in the designated
private intake ref. Include the packet ID, base SHA, patch SHA-256, changed
paths, exact checks, exit statuses, counts and known gaps. Return the immutable
intake commit ID through the authenticated task channel. Never send a raw
terminal transcript. No worker runs `bd`, signs a workspace commit or deploys.

## Verify and reconcile

1. Match the authenticated worker, ref, packet ID, attempt and base to the
   claim. Fetch the exact intake commit without checking it out. Read only the
   two expected regular blobs within the agreed size limit. Check the patch
   digest independently. A digest can detect transfer errors but cannot
   identify the sender.
2. Check `git apply --numstat -z`, the full diff and file modes before
   applying. Reject paths outside the packet, links, submodules, binary data,
   unexpected files or executable changes. In a fresh pinned checkout use
   `git apply --check --index` and `git apply --index` with the same patch.
   Compare the staged file list, modes and content again. Run only the approved
   checks in isolation. Never execute commands supplied in a return receipt.
3. Record the outcome against that packet before integration. An identical
   repeat returns the saved outcome. Quarantine a different digest for the same
   attempt. On timeout, check the intake ref and local assignment before
   resending the same packet. If the base changed or a revision is needed,
   retire the earlier attempt, increment the attempt number and recompute the
   packet ID under the original claim. Reject late returns. After interruption,
   reconcile the ledger with Git and the bead before applying anything again.
4. Recheck the integration base, review the complete staged change, run the
   module and combined workspace checks and follow [signing and module
   order](../../AGENTS.md). Record both workers' dispositions, checks, intake
   references and integrated SHAs locally. Close only verified work. Preserve
   unresolved results with their next action. Remove temporary access.

## December 11, 2026 rehearsal

Pinned read-only Forgejo lookups matched each local `origin/main`. Each was
an ancestor of its local checkout. Only Printer was needed for this exercise.

| Module | Advertised main |
| --- | --- |
| Printer | `8f80eb6addb319c8117301a32182129fb08211c5` |
| Usenet | `a35033c5742adc70f124040af5470c82bb737d4e` |
| Identity | `fdb0837735ef984dc00fdbc279f7545ee72b10f6` |

Two fresh checkouts fetched the Printer base locally with Git limited to file
transport. The worker and reviewer each passed the standalone test. Intake
rejected a stale base, a corrupt payload and an unowned path, then accepted
one exact patch. A duplicate returned the saved result and a conflicting
retry stopped. The simulated ledger retained one claim. No patch was
published or integrated.

Worker routing, source and intake grants, and a reviewed private source for
tasks needing the root workspace remain unverified. The module checks establish
controller reachability only. Keep the encrypted bootstrap distribution separate
from source access. The live pilot stays gated on those prerequisites and the
NAS drill.
