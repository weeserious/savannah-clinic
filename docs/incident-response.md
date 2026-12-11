# Incident response

Runbook for the Savannah Clinic production VM (AWS EC2, `af-south-1`, public IP `13.247.132.41`, site at `https://clinic.elkardev.co.ke`, behind Cloudflare).
Each alert in [monitoring/alerts.yml](../monitoring/alerts.yml) links to its section here through the `runbook` annotation.

## Quick reference

**Access.** Monitoring UIs are bound to `127.0.0.1` on the VM. Open an SSH tunnel first:

```bash
ssh -i <path-to-private-key> \
  -L 9090:localhost:9090 -L 9093:localhost:9093 -L 3000:localhost:3000 \
  ubuntu@13.247.132.41
```

Then use Prometheus at http://localhost:9090/alerts, Alertmanager at http://localhost:9093 and Grafana at http://localhost:3000 (dashboard "Savannah Clinic - Overview"). Grafana's admin password is `GRAFANA_ADMIN_PASSWORD` in `/opt/app/.env`.

If SSH times out, your public IP has probably changed. Check it with `curl -4 ifconfig.me`, then update `ssh_cidr` and run `terraform apply`. Until then, the AWS console gets you in from any network: EC2 → Instances → select the VM → **Connect**, then either the **EC2 Instance Connect** tab (user `ubuntu`) or the **Session Manager** tab. AWS Session Manager still gets you in without port 22 (it needs the AWS CLI with the Session Manager plugin): `aws ssm start-session --region af-south-1 --target <instance-id>` (`terraform output ssm_shell_command`).

**Layout on the VM**

| What | Where |
|---|---|
| Current release | `/opt/app/current` (symlink to `/opt/app/releases/<git-sha>`) |
| App secrets | `/opt/app/.env` (root only) |
| Alert webhook URL | `/opt/app/secrets/alert_webhook` |
| App stack | Compose project `savannah-app`: containers `savannah-app-app-1`, `savannah-app-db-1` |
| Monitoring stack | Compose project `savannah-monitoring` |
| Nginx | Port 443 (HTTPS) serves the site: `/` is the static landing page and everything else is proxied to `127.0.0.1:8000`. Port 80 redirects to HTTPS and answers Let's Encrypt renewals. Config: `/etc/nginx/sites-available/app` |
| TLS certificate | `/etc/letsencrypt/live/clinic.elkardev.co.ke/`, renewed by `certbot.timer` |
| Database backups | Nightly at 00:30 UTC (`db-backup.timer`) to S3 bucket `sav-db-backups-<account-id>` under `daily/`, kept 30 days. Newest copy also at `/opt/app/backups/latest.dump`. Log: `journalctl -u db-backup` |

**Common commands**

```bash
sudo docker ps -a                                     
sudo docker logs --tail 100 savannah-app-app-1        
sudo docker logs --tail 100 savannah-app-db-1         
curl -s http://127.0.0.1:8000/health                   
curl -s -o /dev/null -w "%{http_code}\n" https://clinic.elkardev.co.ke/health  
sudo certbot certificates                             # HTTPS certificate and its expiry date
cd /opt/app/current && sudo docker compose --env-file /opt/app/.env up -d   
sudo systemctl status nginx
```

## Severity and who to contact

| Severity | Meaning | Response |
|---|---|---|
| **Critical** (`AppDown`, `TargetDown`) | Users cannot reach the clinic register, or we have lost visibility of it | Act now. Acknowledge in under 15 minutes, and post a status update every 30 minutes until resolved. |
| **Warning** (`AppSlow`, `HighCPU`, `LowMemory`, `DiskFilling`) | Degraded, or heading towards an outage | Look at it the same working day. Upgrade it to critical if it starts affecting `/health`. |

- **Demo on-call contact:** the webhook receiver configured in `/opt/app/secrets/alert_webhook` (a webhook.site inbox in this demo). The URL is kept out of git.
- **Production escalation contact(s):** primary on-call **[fill in]**, secondary **[fill in]**, and the clinic manager **[fill in]**, who should be told about any outage that stops patient registration.

Alertmanager groups notifications by `alertname`. It waits 30 s before the first notification, waits 5 minutes before notifying about changes to a group, and repeats every 4 hours while an alert keeps firing. It also sends a **resolved** notification when the alert clears.

## Alert thresholds

| Alert | Severity | Configured trigger |
|---|---|---|
| AppDown | critical | Blackbox probe of `http://app:8000/health` fails for 1 minute |
| AppSlow | warning | Probe duration is over 1 second for 5 minutes |
| TargetDown | critical | A Prometheus scrape target is down for 2 minutes |
| HighCPU | warning | CPU is over 85% for 10 minutes |
| LowMemory | warning | Available memory is below 10% for 5 minutes |
| DiskFilling | warning | Free disk is below 15% (ext4/xfs) for 10 minutes |

Prometheus scrapes and evaluates every 15 s, and the probe times out after 5 s.

## AppDown

- **What the alert means:** the blackbox exporter cannot get a 2xx from `/health`. That endpoint runs `SELECT 1` against PostgreSQL. A failure therefore means the app container is down, gunicorn is stuck, or the **database** is unreachable (the app returns 503 `db_unavailable`). Users are almost certainly affected.
- **How I confirm it is real:**
  1. From outside, run `curl -s -o /dev/null -w "%{http_code}\n" https://clinic.elkardev.co.ke/health`. A `502` means Nginx is up but the app is not. A `503` means the app is up but the DB is not. A timeout means the VM or Nginx is down. A certificate error means the HTTPS certificate expired or failed to renew: run `sudo certbot renew` on the VM and check `sudo systemctl status certbot.timer`. Through Cloudflare these show as its own error pages: `521`/`522` = the VM or Nginx is down or unreachable, `526` = the VM's certificate is invalid or expired.
  2. On the VM, run `curl -s http://127.0.0.1:8000/health` and `sudo docker ps -a`.
  3. If the app answers but the probe fails, check that the `blackbox` container is running and can reach `app:8000` on the `appnet` network. That would make this a monitoring fault, not an outage.
- **First actions and commands:**
  - App container exited: `sudo docker logs --tail 100 savannah-app-app-1` to find the cause, then `sudo docker start savannah-app-app-1`.
  - DB unhealthy: check `sudo docker logs --tail 100 savannah-app-db-1`. Then check `df -h` (a full disk stops Postgres) and `free -m`.
  - Bad deploy (started right after a pipeline run): roll back to the previous release:
    ```bash
    ls -t /opt/app/releases | head          
    sudo bash /opt/app/releases/<previous-sha>/scripts/deploy.sh <previous-sha>
    ```
    After that, revert the commit on `main` so the next deploy doesn't bring the bad release back.
  - Whole VM unresponsive: reboot it from the EC2 console. Containers have `restart: unless-stopped` and come back on their own.
- **When I escalate:** if it isn't recovered within 15 minutes, if data loss or DB corruption is suspected, or if the VM itself cannot be reached.
- **How I know it is resolved:** `/health` returns `{"status":"ok"}` both through Nginx and from the VM. Prometheus shows AppDown as inactive, and the webhook receives a `"status": "resolved"` notification.

### Test run: 5 December 2026

I deliberately stopped the app container (`sudo docker stop savannah-app-app-1`) to prove the alert path works from end to end.

**Timeline (UTC; my screenshots are labelled in local time, UTC+3).** These are the times recorded in the screenshots and alert data:

| Time (UTC) | Evidence |
|---|---|
| 20:31:55 | An earlier stop: AppDown goes **pending** in Prometheus |
| 20:39:55 | AppDown `startsAt` in Alertmanager, for the run that was taken through to notification |
| ~20:46 | Alertmanager log: `read url_file: open /etc/alertmanager/secrets/alert_webhook: permission denied`. The notification was never delivered. |
| ~20:46 | Fix applied: `sudo chmod 711 /opt/app/secrets` and `sudo docker restart savannah-monitoring-alertmanager-1` |
| 20:47:25 | Webhook receives the **firing** AppDown notification (`severity: critical`, runbook link included) |
| 20:48:55 | AppDown `endsAt` after `sudo docker start savannah-app-app-1` |
| 20:50:17 | Commit `f52bb9c` makes the 0711 mode permanent in `scripts/deploy.sh` |
| 20:52:25 | Webhook receives the **resolved** notification |

**What failed:** the alert fired, but nobody was notified. `bootstrap.sh` creates `/opt/app/secrets` with mode `0700` (root only). Alertmanager runs inside its container as a non-root user, so it could not traverse the directory to read the bind-mounted webhook URL file. Changing the directory to `0711` lets other users pass through it without being able to list it, and the file itself is `0644`.

**Lesson:** a monitoring stack also needs testing all the way to the notification, not just to "alert firing". An unread alert is the same as no alert.

What I noticed first was that Prometheus showed AppDown firing, but the webhook inbox stayed empty. Alertmanager's own page showed the alert, so I knew Prometheus-to-Alertmanager worked and the break was in delivery. `docker logs` on the Alertmanager container gave the `permission denied` error straight away.

![AppDown pending in Prometheus](assets/appdown-pending.png)

![AppDown notification in Alertmanager](assets/alertmanager-appdown.png)

![Alertmanager could not read the webhook file; fixed with chmod 711](assets/alertmanager-permission-denied.png)

![Firing payload received by the webhook](assets/webhook-firing-payload.png)

![Grafana during the app outage](assets/grafana-outage.png)

![Health endpoint returning 502 while the app was stopped](assets/health-502.png)

![Health endpoint after recovery](assets/health-restored.png)

## AppSlow

- **What the alert means:** `/health` has taken over 1 second for 5 minutes in a row. The check only runs `SELECT 1`, so slowness here points to a starved host (CPU, memory or swap) or a struggling database, not to a slow page.
- **How I confirm it is real:** look at the "Probe response time" panel in Grafana. Time it yourself with `curl -s -o /dev/null -w "%{time_total}\n" http://127.0.0.1:8000/health`. If HighCPU or LowMemory is firing too, the cause is the host.
- **First actions and commands:**
  ```bash
  uptime; free -m; vmstat 1 5          
  sudo docker stats --no-stream        
  sudo docker logs --since 10m savannah-app-app-1 | tail -50
  sudo docker exec savannah-app-db-1 psql -U clinic -d clinic \
    -c "select pid, state, now()-query_start as age, left(query,80) from pg_stat_activity where state <> 'idle' order by age desc;"
  ```
  If it is heavy swapping (`t3.small` has 2 GB RAM plus 2 GB swap), restart the heaviest container or temporarily stop Grafana (`sudo docker stop savannah-monitoring-grafana-1`). If it started with a deploy, roll back (see AppDown).
- **When I escalate:** when it turns into AppDown, when it lasts more than an hour, or when users report the register as unusable.
- **How I know it is resolved:** probe duration is back under ~100 ms (it is normally ~15–40 ms) and the alert clears.

## TargetDown

- **What the alert means:** Prometheus could not scrape one of its targets (`prometheus`, `node` or `blackbox-app`) for 2 minutes. This is a loss of **visibility**: alerts that depend on that target can no longer fire.
- **How I confirm it is real:** open http://localhost:9090/targets and read the `Error` column. On the VM, run `sudo docker compose -f /opt/app/current/monitoring/docker-compose.yml ps`.
- **First actions and commands:**
  ```bash
  cd /opt/app/current
  sudo docker compose -f monitoring/docker-compose.yml logs --tail 50 <service>
  sudo docker compose -f monitoring/docker-compose.yml --env-file /opt/app/.env up -d
  sudo docker network inspect appnet --format '{{range .Containers}}{{.Name}} {{end}}'
  ```
  The monitoring stack joins the app's `appnet` network. If the app stack was recreated, restarting the monitoring stack reattaches it.
- **When I escalate:** if `blackbox-app` stays down for more than 15 minutes, because the app is then running unwatched. In that case check `/health` by hand every few minutes.
- **How I know it is resolved:** all targets show `UP` on the targets page and the alert clears.

## HighCPU

- **What the alert means:** average CPU across the VM's cores has been above 85% for 10 minutes. On a `t3.small` this also burns CPU credits, and the VM is throttled once they run out.
- **How I confirm it is real:** check the "CPU used" panel in Grafana. On the VM, run `top` (press `P` to sort by CPU) and `sudo docker stats --no-stream`.
- **First actions and commands:** find the process. A gunicorn worker stuck in a loop: `sudo docker restart savannah-app-app-1`. A runaway Postgres query: find it with the `pg_stat_activity` query under AppSlow, then run `select pg_cancel_backend(<pid>);`. Anything unexpected that isn't ours (for example a crypto miner) should be treated as a **security incident**: don't just kill it, escalate.
- **When I escalate:** an unknown process, CPU that stays high after the restart, or AppSlow or AppDown firing alongside it.
- **How I know it is resolved:** CPU drops back to its normal baseline and stays there for at least 10 minutes, and the alert clears.

## LowMemory

- **What the alert means:** less than 10% of RAM is available for 5 minutes. The VM has 2 GB RAM and runs the app, Postgres and five monitoring containers, with 2 GB of swap as a buffer. Next comes heavy swapping (slow) and then the OOM killer (outage).
- **How I confirm it is real:** run `free -m`, `sudo docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}"` and `sudo dmesg -T | grep -i -E "oom|killed process" | tail`.
- **First actions and commands:** restart the container whose memory keeps growing (`sudo docker restart <name>`). Grafana and Prometheus can be stopped for a while without hurting patients. If this keeps happening, the lasting fix is a bigger instance type (`instance_type` in Terraform) or fewer gunicorn workers.
- **When I escalate:** when the OOM killer has hit Postgres, or when memory is still low after restarts.
- **How I know it is resolved:** available memory is above 20% and stable, and the alert clears.

## DiskFilling

- **What the alert means:** an ext4 or xfs filesystem has less than 15% free for 10 minutes. The root volume is 20 GB. If it fills up, Postgres stops accepting writes and the app fails.
- **How I confirm it is real:** run `df -h` and `sudo du -xh --max-depth=1 / 2>/dev/null | sort -h | tail`.
- **First actions and commands:** the usual cause is Docker build layers and old images from repeated deploys, or old releases piling up.
  ```bash
  sudo docker system df
  sudo docker image prune -af          
  sudo docker builder prune -af
  ls -t /opt/app/releases | tail -n +6 | xargs -I{} sudo rm -rf /opt/app/releases/{}   # keep the 5 newest
  sudo journalctl --vacuum-size=200M
  ```
  **Never** run `docker volume prune` or `docker system prune --volumes`, because `dbdata` holds the patient records.
- **When I escalate:** when the space can't be reclaimed, or when Postgres has already started failing writes. The fix then is to grow the EBS volume.
- **How I know it is resolved:** free space is above 25% and the alert clears.

## BackupMissing

- **What the alert means:** no database backup has succeeded for 26 hours, or none has ever been recorded. The app may be fine. The risk is that a data-loss incident now would lose more than a day of records.
- **How I confirm it is real:** on the VM, run `systemctl list-timers db-backup.timer` (is it scheduled?) and `journalctl -u db-backup --since -2d` (did it run, and what failed?). Then `cat /var/lib/node_exporter/textfile/db_backup.prom` shows the last success time.
- **First actions and commands:** read the `FAILED:` line in the journal, fix the cause, then run a backup by hand and watch it:
  ```bash
  sudo systemctl start db-backup && journalctl -u db-backup -n 20 --no-pager
  ```
  - `database container ... is not running`: handle as [AppDown](#appdown) first.
  - `upload to s3://... failed`: check the VM can reach S3 and still has its role: `aws sts get-caller-identity`, `aws s3 ls s3://sav-db-backups-<account-id>/daily/ | tail -3`.
  - `dump is missing table` or `not a readable archive`: Postgres or disk trouble. Check `df -h` and `sudo docker logs --tail 100 savannah-app-db-1`.
  - Timer missing: redeploy, or run `sudo systemctl enable --now db-backup.timer`.
- **When I escalate:** when backups have failed for more than 2 days, or S3 access is denied (an IAM or Terraform problem).
- **How I know it is resolved:** the manual run ends with `backup complete`, a new file appears in `daily/`, and the alert clears.

## Restoring the database

Use this when data has been lost or corrupted, or to undo a bad change. The script checks the backup before touching anything, asks you to type `RESTORE`, saves the current database to `/opt/app/backups/pre-restore-<time>.dump` first (so the restore can be undone), and replaces the data in one transaction (a failure changes nothing).

```bash
cd /opt/app/current
aws s3 ls s3://sav-db-backups-<account-id>/daily/                        # pick a day
sudo bash scripts/restore-db.sh s3://sav-db-backups-<account-id>/daily/clinic-<time>.dump
sudo bash scripts/restore-db.sh latest                                    # or: newest local copy
```

The app is stopped during the restore, which takes seconds for this database. Record it as an incident. Afterwards, remove old `pre-restore-*.dump` files once you no longer need them.

## After an incident

- **What I record:** an entry in an incident log with the start, detection, notification and resolution times (in UTC), impact (what users could not do, and for how long), root cause, what was done, and who did it.
- **What evidence I keep:** the alert payloads (firing and resolved), screenshots of Prometheus, Alertmanager and Grafana, and the relevant `docker logs` output. Also record the release SHA that was live (`readlink /opt/app/current`). Remove or mask webhook URLs, secrets and any patient data before storing or sharing any of it.
- **What follow-up actions I create:** an issue for each fix, with an owner. Typical fixes are a config or script change so it can't happen again (as with the `0711` fix in `deploy.sh`), a new or tuned alert if detection was slow or noisy, and an update to this runbook wherever a step was wrong or missing.
