# Robustness

## Undo

Reminders, device names, silenced alerts, voice changes and code edits can be undone for 24 hours: ask White to undo.

## Updates with rollback

```bash
sudo bash scripts/maintenance/update_white.sh --try    # only checks
sudo bash scripts/maintenance/update_white.sh
sudo bash scripts/maintenance/update_white.sh --back   # previous image
```

The update takes a ZFS snapshot (if `WHITE_ZFS_DATASET` is set), makes and verifies an encrypted backup, keeps the previous image, runs the tests while building, checks `/health` and rolls back if it fails.

`update_if_requested.sh`, run by root's cron, applies updates requested from the panel. It only simulates unless `UPDATE_SIMULATE=0`.

## Backups

`scripts/maintenance/backup_white.py` creates, checks, restores and prunes encrypted backups. The key is stored in `.key` inside the backup folder: **keep a copy somewhere else**, or the backups are useless after a disk failure.

## When the AI is unavailable

If the provider is down or the spending limit is reached, White keeps working with its local rules.

## Watchdog

`agents/watchdog/watchdog.py` runs outside Docker, so it still works when the containers do not. Run it from root's cron every five minutes:

```
*/5 * * * * python3 /path/to/agents/watchdog/watchdog.py --config /path/to/watchdog.env
```

It checks `/health` and the container state, and writes alerts for the panel and a note in your notes folder. By default it only reports (`RESTART=no`). With restarts enabled it waits for `FAILURES_RESTART` failures and never exceeds `MAX_RESTARTS_HOUR`.
