# Scripts

Run them from the repository root. Read a script before running it with `sudo`.

| Folder | Script | Purpose |
|---|---|---|
| `setup/` | `setup.sh` | Create `.env`, tokens and folders |
| | `put_key.sh` | Store an AI or voice API key |
| | `strongbox.sh` | Manage the encrypted strongbox |
| | `telegram_config.sh` | Configure the Telegram bot |
| | `import_bitwarden.sh` | Import one Bitwarden folder, only if you choose to |
| | `generate_token.py` | Generate a new token |
| `maintenance/` | `update_white.sh` | Update with backup and rollback |
| | `update_if_requested.sh` | Cron helper for updates requested in the panel |
| | `backup_white.py` | Encrypted backups |
| | `scan_secrets.sh` | Look for secrets before publishing |
| `truenas/` | `prepare_dataset.sh` | Prepare a dataset |
| | `snapshot_before.sh`, `check_snapshot.sh` | Snapshots before changes |
| | `restore_drill.sh` | Practise a restore |
| `hardware/` | `check_camera.sh`, `check_microphone.sh`, `check_speaker.sh` | Test devices |
| `library3d/` | | Build the 3D library |
