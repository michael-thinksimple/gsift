# gsift

## Scheduled Sync (cron)

gsift runs every 15 minutes via cron.

### Commands

```bash
# View cron job
crontab -l | grep gsift

# View logs
tail -f ~/.local/share/gsift/cron.log

# Disable sync (remove line)
crontab -e

# Manual sync
gsift index && gsift process && gsift embed
```
