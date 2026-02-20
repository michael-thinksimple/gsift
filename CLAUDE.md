# gsift

## Scheduled Sync (cron)

gsift runs every 15 minutes via cron with `--cron` flag for clean logging.

### Commands

```bash
# View cron job
crontab -l | grep gsift

# View logs (timestamped one-liners)
tail -f ~/.local/share/gsift/cron.log

# Disable sync
crontab -e  # remove the gsift line

# Manual sync (with cron-style output)
gsift --cron index && gsift --cron process && gsift --cron embed

# Manual sync (verbose)
gsift index && gsift process && gsift embed
```

### Log Format

```
--- 2026-02-20 21:00:00 ---
index: No changes
process: 0 files, 0 errors
embed: 0 embedded, 0 errors
```
