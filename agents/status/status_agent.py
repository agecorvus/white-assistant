"""White status agent.

Measures CPU, RAM, temperature, disks, services, containers and ZFS pools of
the machine it runs on and sends them to the brain. It only uses the Python 3
standard library (nothing to install) and reads /proc and /sys: reporting
changes nothing on the machine.

Usage:
  status_agent.py --config /etc/white-agent.env          # loop (systemd)
  status_agent.py --config agent.env --once              # once (cron)
  status_agent.py --config agent.env --show              # print only, send nothing

The configuration file (KEY=value, mode 600) is explained in
agent.env.example. The token never goes on the command line, so that "ps" does
not show it.

Tasks need the machine's OWN token (generated in the panel); with the shared one
the agent only sends reports. Actions that change something always arrive first
as a dry run: the agent says what it would do and how things are now, without
touching anything.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error

from white_agent.config import read_config
from white_agent.link import attend, send, wait_for_tasks
from white_agent.measures import report


def main() -> int:
    ap = argparse.ArgumentParser(description="White status agent")
    ap.add_argument("--config", required=True, help="KEY=value file")
    ap.add_argument("--once", action="store_true", help="send one report and exit (cron)")
    ap.add_argument("--show", action="store_true", help="print the report without sending it")
    args = ap.parse_args()

    cfg = read_config(args.config)
    if args.show:
        print(json.dumps(report(cfg), indent=2, ensure_ascii=False))
        return 0
    for key in ("MACHINE", "AGENT_TOKEN"):
        if not cfg.get(key):
            print(f"{key} is missing in {args.config}", file=sys.stderr)
            return 2

    interval = max(30, int(cfg.get("INTERVAL", "60")))
    cfg["_loop"] = not args.once
    poll_every = max(5, int(cfg.get("POLL", "15")))
    while True:
        try:
            r = send(cfg, report(cfg))
            if r.get("alerts"):
                print("Alerts:", "; ".join(a["message"] for a in r["alerts"]))
            attend(cfg, r.get("tasks"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            # No brain, no problem: it tries again on the next round.
            print(f"I couldn't send the report: {exc}", file=sys.stderr)
            if args.once:
                return 1
        if args.once:
            # With cron: keeps listening for tasks for a while (less than the cron interval).
            wait_for_tasks(cfg, min(110, int(cfg.get("WAIT_TASKS", "0"))), poll_every)
            return 0
        if cfg.get("TASKS") == "1":
            wait_for_tasks(cfg, interval, poll_every)
        else:
            time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
