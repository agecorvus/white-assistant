#!/usr/bin/env python3
"""Encrypted backups of White: configuration, database, parts catalog, logs and strongbox.

    sudo python3 scripts/maintenance/backup_white.py create
    sudo python3 scripts/maintenance/backup_white.py check                # is the last one usable?
    sudo python3 scripts/maintenance/backup_white.py restore              # to a separate folder
    sudo python3 scripts/maintenance/backup_white.py restore --in-place   # with White stopped
    sudo python3 scripts/maintenance/backup_white.py prune [--apply]      # 14 daily + 8 weekly

Folders come from the .env (WHITE_DIR_DATA, WHITE_DIR_BACKUPS, WHITE_DIR_VAULT). The key is in
<backups>/.key: KEEP A COPY ON ANOTHER MACHINE, without it the backups are useless. A backup can
also be opened by hand:

    openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -md sha256 -pass file:.key \\
        -in BACKUP.tar.gz.enc | tar xz
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from backup.common import ErrorBackup, default_paths
from backup.create import create
from backup.restore import check, restore
from backup.retention import prune


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Encrypted backups of White")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("create", help="makes a new encrypted backup")
    p = sub.add_parser("check", help="decrypts to a temporary folder and checks that it works")
    p.add_argument("backup", nargs="?", default="last")
    p = sub.add_parser("restore", help="restores (to a separate folder by default)")
    p.add_argument("backup", nargs="?", default="last")
    p.add_argument("--in-place", action="store_true", help="over White's own files (White stopped)")
    p.add_argument("--target", type=Path)
    p = sub.add_parser("prune", help="keeps 14 daily and 8 weekly backups (dry run without --apply)")
    p.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    paths = default_paths()
    try:
        if args.command == "create":
            create(paths)
        elif args.command == "check":
            check(paths, args.backup)
        elif args.command == "restore":
            restore(paths, args.backup, args.in_place, args.target)
        else:
            prune(paths, args.apply)
    except (ErrorBackup, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
