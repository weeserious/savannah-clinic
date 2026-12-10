# Community Clinic System

A web app for registering patients at a community clinic and keeping a record of their visits.

**Live:** https://13-247-132-41.sslip.io/ (typing the bare IP, http://13.247.132.41/, redirects there)

## Features

- **Patient onboarding:** register new patients with the clinic.

  ![Homepage](docs/assets/clinic-home.png)

- **Dashboard:** recent activity across the clinic at a glance.

  ![Dashboard](docs/assets/clinic-dashboard.png)

- **Patient search and visit history:** find a patient and see every visit recorded for them.

  ![Patient search](docs/assets/patient-list.png)

- **Health endpoint:** `/health` checks the database and is used by the deploy script and by monitoring.

## Tech stack

1. Django 5.2 and Django templates
2. PostgreSQL 16
3. Docker and Docker Compose
4. AWS: EC2 (Ubuntu 24.04, `af-south-1`) and S3
5. Nginx (reverse proxy and landing page)
6. Terraform
7. GitHub Actions (OIDC to AWS, deploys via Systems Manager)
8. Prometheus, Alertmanager, Grafana, Node Exporter and Blackbox Exporter for monitoring

## Running locally

```bash
cp .env.example .env        # set DJANGO_SECRET_KEY and DB_PASSWORD
docker compose up -d --build
curl http://127.0.0.1:8000/health
docker compose exec app python manage.py add_staff <username>   # prompts for a password
```

Then sign in at http://127.0.0.1:8000/.

## Staff accounts

**Demo login:** username `demo`, password `clinic-demo`. The landing page and the login page both show it. It's a shared public account, so anyone can see and change the data, which is why the site holds synthetic data only. The account is created, or reset to this password, every time the app container starts. To change the credentials, set `DEMO_USERNAME` / `DEMO_PASSWORD` in `.env` and update [infra/vm/landing/index.html](infra/vm/landing/index.html) to match (a test fails if they drift apart). To turn the demo account off, set `DEMO_USERNAME=` (empty).

Every clinic page requires a signed-in staff account. `/health` stays public so the deploy script and Prometheus can probe it. It only reports up or down. Sessions end after 8 hours or when the browser closes.

Accounts are managed from the command line. On the VM, run these from the app directory:

```bash
docker compose exec app python manage.py add_staff <username>            # create an account
docker compose exec app python manage.py add_staff <username> --reset    # set a new password
docker compose exec app python manage.py add_staff <username> --disable  # block sign-in, keep history
```

Passwords are typed at a prompt, so they never appear in shell history, and they have to pass Django's password rules (length, not common, not all numbers, not similar to the username).

Run the tests with `DJANGO_DEBUG=1 python manage.py test`.

## How a change reaches production

1. **Push to `main`.** GitHub Actions validates the change: `manage.py check`, a check for missing migrations, the unit tests and a Docker image build. Pull requests run the same checks but do not deploy.
2. **Upload.** Once every check is green, GitHub authenticates to AWS with a short-lived OIDC token (no stored access keys) and uploads the release to a private S3 bucket.
3. **Deploy.** AWS Systems Manager tells the VM to download that release and run [scripts/deploy.sh](scripts/deploy.sh), which rebuilds the containers and waits for `/health`.
4. **Report.** The workflow passes or fails depending on the deploy script's result, so a deploy that doesn't come up healthy shows as a red pipeline.

![Successful pipeline](docs/assets/pipeline-success.png)

## HTTPS

The site is served over HTTPS with a free Let's Encrypt certificate for `13-247-132-41.sslip.io`. [sslip.io](https://sslip.io) is a public DNS service that resolves that name to the Elastic IP, so no domain or DNS setup is needed.

- Every deploy runs [scripts/setup-https.sh](scripts/setup-https.sh). The first time, it installs certbot and gets the certificate. After that it only re-installs the Nginx config. Certbot's systemd timer renews the certificate automatically and reloads Nginx.
- Plain HTTP (including the bare IP) redirects to HTTPS. Port 80 stays open for those redirects and for certificate renewals.
- Session and CSRF cookies are sent over HTTPS only (`DJANGO_HTTPS=1`, set by the script).
- Login attempts are rate-limited in Nginx to 10 a minute per IP address. Anything above that gets `429 Too Many Requests`.
- **If anything fails** (no certificate, port 443 closed), the script falls back to plain HTTP and prints a `WARNING` in the deploy log, so the site stays up.
- **Own domain later:** point its A record at the Elastic IP and change `HTTPS_DOMAIN` in [scripts/deploy.sh](scripts/deploy.sh).

## Database backups

- **When and where:** every night at 00:30 UTC, a systemd timer on the VM runs [scripts/backup-db.sh](scripts/backup-db.sh). It dumps Postgres, checks the dump is a readable archive containing the clinic tables, and uploads it to a private, encrypted S3 bucket (`sav-db-backups-<account-id>`). Backups are kept for 30 days. The newest copy also stays on the VM for a fast restore.
- **Protected from deletion:** the VM can add and read backups but can't delete them. The bucket is separate from the release bucket and isn't force-destroyed, so `terraform destroy` won't silently wipe it.
- **Monitored:** the `BackupMissing` alert fires if no backup has succeeded in 26 hours.
- **Restore:** `sudo bash scripts/restore-db.sh <latest | s3://... | file>`. It saves the current database first and restores in one transaction. See the [runbook](docs/incident-response.md#restoring-the-database).
- **Set up automatically:** `deploy.sh` installs the timer and takes the first backup on the first deploy.

## Monitoring

Prometheus probes `/health` and watches the host. Alerts go through Alertmanager to a webhook, and Grafana has an overview dashboard. None of these are exposed publicly; reach them through an SSH tunnel (see the [runbook](docs/incident-response.md#quick-reference)).

## Repository layout

| Path | What it is |
|---|---|
| `config/`, `visits/` | Django project and the clinic app |
| `Dockerfile`, `docker-compose.yml` | App and database containers |
| `infra/terraform/` | AWS infrastructure (network, VM, S3, IAM, GitHub OIDC) |
| `infra/vm/` | Cloud-init, first-boot bootstrap, Nginx config, landing page |
| `scripts/deploy.sh` | Deploy script run on the VM |
| `monitoring/` | Prometheus, Alertmanager, Grafana and exporters |
| `.github/workflows/deploy.yml` | CI/CD pipeline |

## Further documentation

- Task notes and AI reflection: [docs/DOCUMENTATION.md](docs/DOCUMENTATION.md)
- Incident response runbook and test incident: [docs/incident-response.md](docs/incident-response.md)
