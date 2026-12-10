#!/usr/bin/env python3
"""Prepare the local ciphertext and registration for a private bootstrap release."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tarfile

from bootstrap_modules import ModuleError
from bootstrap_payload import PayloadError, capture_payload
from bootstrap_seal import SealError, seal_registration
from state import KEY, REPO, STATE, StateError, age_tools, outside


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    capture = actions.add_parser("capture", help="Capture, encrypt, and verify only the bootstrap inputs")
    capture.add_argument("--module-access", type=Path, required=True)
    capture.add_argument("--known-hosts", type=Path, required=True)
    capture.add_argument("--destination", type=Path, required=True)
    register = actions.add_parser("register", help="Stage the locator and encrypted read token")
    register.add_argument("--archive", type=Path, required=True)
    register.add_argument("--url", required=True)
    register.add_argument("--read-token-file", type=Path, required=True)
    register.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        key = outside(KEY)
        age, keygen = age_tools()
        if args.action == "capture":
            capture_payload(REPO, STATE, args.module_access, args.known_hosts, key, args.destination, age, keygen)
            print("Encrypted bootstrap bundle verified.")
        else:
            # Keep unpublished registration files and the plaintext token outside the checkout.
            outside(args.read_token_file)
            outside(args.destination)
            seal_registration(args.url, args.archive, args.read_token_file, key, args.destination,
                              age=age, age_keygen=keygen)
            print("Bootstrap locator and encrypted authorization verified in the staging directory.")
    except (ModuleError, PayloadError, SealError, StateError) as error:
        print(f"Bootstrap artifact preparation failed: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"Bootstrap artifact preparation failed: {type(error).__name__}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
