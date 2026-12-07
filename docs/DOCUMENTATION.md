## Task 1: Version control and web app

- What I built: A Django web application for a community clinic. It has ability toregister patients, record visits against them and a dashboard of recent activity.
- Problem encountered: after creating the project and the visits app, i tried to run the migrations but only the auth one migrated,i checked the installed apps and found out that the visits app had not been added. i added it and the migrations were succesful.

- What I used AI for: I used Ai to create the models, views and templates.
- Actual time spent: 20 minutes


## Task 2: Docker

- What I built: A `Dockerfile` (Python 3.12 slim, non-root `appuser`, gunicorn with 3 workers, migrations run on start) and a `docker-compose.yml` with the app and PostgreSQL 16. Postgres has a healthcheck that the app waits on, data lives in a named volume, the app port is bound to `127.0.0.1` only, and secrets are required from `.env`.
- Problem encountered : Running docker compose up failed when i first ran it. i later found out that  the Docker Desktop engine was not running. I started it and allwed the requested permissions and the stack came up.
- What I used AI for: I used Claude to generate the docker compose file.
- Actual time spent: 1 hour.


![Docker](assets/compose-services-running.png)

## Task 3: Cloud VM

- What I built: An Ubuntu virtual machine on AWS  and a static ip (13.247.132.41). 
- Problem encountered : i had some issue setting up my AWS console, since I had issues with the Mpesa globalpay. I had initially started with Gcp before switching to AWS
- What I used AI for: Used it to set up the virtual machine and nginx to serve the web app..
- Actual time spent: 30 minutes.


## Task 4: Cloud storage

- What I built: A private S3 bucket that blocks all public access. 
- Problem encountered: When setting up my bucket, i had issues with using powershell since i am more used to linux, but i was able to configure it eventually.
- What I used AI for: making the PowerShell script used.
- Actual time spent:5 minutes.


## Task 5: Infrastructure as code

- What I built: i learnt to use Terraform.It builds: VPC, public subnet, internet gateway and routes. Also a security group and the EC2 instance with IMDSv2 and an encrypted gp3 disk. 
- Problem enountered : the first terraform plan failed with an access-denied error. The error message named the missing permission, so I widened the Terraform user's IAM permissions.
- What I used AI for: generating the Terraform scripts and explaining the expected  output.
- Actual time spent: 30 minutes.


## Task 6: CI/CD pipeline

- What I built: A GitHub Actions workflow that performs a couple of tests on thw web app e.g. running  manage.py check, a missing-migration check, the tests and a Docker build. Once it passes, it authenticates to AWS with short-lived OIDC credentials. IT then uploads  the commit to S3 and tells the virtual machine to download it and deploy. 

- Problem encountered : the validate job passed, but the deploy job failed when it tried to assume the AWS role. The issue was a difference in trust policy between what aws expected and what github was sending. once fixed, the ci/cd pileline ran all green tests.

- What I used AI for: writing the workflow and troubleshooting the AWS errors while debugging.
- Actual time spent: 3 hours 

![Successful deployment workflow](assets/pipeline-success.png)


## Task 7: Monitoring and incident response

- What I built: Prometheus, Alertmanager, Grafana and Node Exporter, all bound to 127.0.0.1 and reached through an SSH tunnel. There are six alerts and a Grafana dashboard for monitoring.

- Incident test I ran: stopped the app container on 5 December 2026. AppDown went pending, then fired (`startsAt` 20:39:55Z). The firing webhook arrived at 20:47:25Z, after the permission fix, and the resolved one at 20:52:25Z. 

- Problem encountered : the AppDown alert fired but no notification arrived. The Alertmanager logs showed `read url_file: open /etc/alertmanager/secrets/alert_webhook: permission denied`. The secrets folder was root only and Alertmanager runs as a non-root user inside its container. I changed it to 0711 and restarted Alertmanager, and the next notification arrived.

- What I used AI for: generating the Prometheus, Alertmanager and Grafana configs, the alert rules and the dashboard.

- Actual time spent: 50 minutes.

![Prometheus targets healthy](assets/prometheus-targets-healthy.png)

![AppDown pending in Prometheus](assets/appdown-pending.png)

![AppDown notification in Alertmanager](assets/alertmanager-appdown.png)

![Grafana during the app outage](assets/grafana-outage.png)

![Nginx response while the app was stopped](assets/health-502.png)

![Health check after recovery](assets/health-restored.png)


## Bonus: Linux virtualization

- Hypervisor I chose and why: Hyper-V. It is built into Windows Pro, so there was nothing extra to install.

- VM resource allocation and SSH setup: a VM called ubuntu-bonus running Ubuntu 26.04.1 LTS, with 2 vCPUs , 2 GB of memory configured and a 20 GB virtual disk. 

- Virtualization feature I demonstrated: checkpoints. I created a checkpoint called before-change, added a line to a file, then restored the checkpoint. After the restore, the line written after the checkpoint was gone.
- One problem I hit, and how I found the cause: my first restore didn't take. I ran Stop-VM ubuntu-bonus -Force and then Restore-VMCheckpoint, but Get-VM still reported the VM as running. i did a hard power-off followed by Restore-VMCheckpoint and Start-VM worked: the VM came back from the checkpoint with a fresh uptime.
- What I used AI for: the Hyper-V PowerShell commands and the checkpoint test procedure.
- Actual time spent: 1 and a half hours.

![Checkpoint test before rollback](assets/checkpoint-before-after.png)

![File after restoring the Hyper-V checkpoint](assets/bonus-vm-checkpoint-restored.png)


## Actual time spent

These are estimated from git commit times and screenshot timestamps (local time, UTC+3). Each is the time between the first and last recorded checkpoint for that task, so it includes breaks, and any work before a task's first checkpoint isn't counted.

task 1 - 20 minutes
task 2 - 1 hour
task 3 - 30 minutes
task 4 - 5 minutes
task 5 - 30 minutes
task 6 - 3 hours
task 7 - 50 minutes
task 8 - 1 and a half hours


## Known gaps and production changes


- The site is plain HTTP on an IP address. I would add a domain and route traffic through cloudflare.
-  Anyone with the URL can read and add patient records. I would add Django login  and role-based permissions.

- No database backups. a production change would be to set up a backup s3 backed for automated backups of the db at midnight everyday.


## AI reflection

### 1. What did you use AI for across the tasks? Answer per task.

- **Task 1:** generating the models, views, templates and environment-based settings. Later, Claude Code did the UI redesign, dashboard, search, screening flags and tests.
- **Task 2:** the Dockerfile and Compose file, and the hardening choices (non-root user, healthcheck, loopback-only port).
- **Task 3:** cloud-init, the bootstrap script and the Nginx config.
- **Task 4:** the S3 script and the TLS-only bucket policy.
- **Task 5:** the Terraform code, and reading the plan and error output.
- **Task 6:** the workflow and the SSM deploy step, and debugging the OIDC trust failure.
- **Task 7:** the monitoring configs, alert rules and dashboard, the outage-test steps, and a first draft of the runbook.
- **Bonus:** the Hyper-V and checkpoint steps.

### 2. Which tools did you use, and how did the workflow actually run?

Claude in the browser for most of the build, and Claude Code in VS Code for the UI redesign. The workflow was I describe the task, get code or commands, run them myself  then paste the errors back and improve on the responses i was getting. 

### 3. One example where an AI suggestion improved your work. What did you prompt it with?

Making /health`run a database query instead of just returning 200. That makes AppDown catch a dead database as well as a dead app, and the deploy script uses the same check, so a release that can't reach Postgres fails the pipeline instead of looking green

### 4. One example where AI output was wrong, incomplete or subtly unsafe. How did you catch it?

The generated bootstrap created `/opt/app/secrets` as `0700`. I only caught it because I tested the alert all the way to the notification: the webhook inbox stayed empty, and the Alertmanager logs showed `permission denied`. The fix was `0711`. 

### 5. Two decisions you made without AI, and why did you trust your judgment?

1. I decided to use aws to set up my GCP since it seemed the easier option.
2. SShing to the virtual machine and run the commands from claude. I found it to be much easier to use.

### 6. One part you would struggle to defend, and why?

The broad IAM permissions I gave the Terraform user after the DescribeImages error. They got me unblocked, but they are much more than the configuration needs, and I did not go back and reduce them down to least privilege.
