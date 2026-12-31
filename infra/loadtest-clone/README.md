# Sizing load test clone

The sizing load test (doc 20 D11; doc 15 §8a, rounds 103, 104, 140). It decides the NSW VM and database sizes. Run it after the switchover, once A13 (the slow queue) and A21 (the synthetic fixture) are in the image you test.

A short-lived copy of the production backend in AWS:
- **VM** (`vm_instance_type`): Django from the production image (both gunicorns and the RQ workers, from the image's `supervisord.conf`), Redis, memcached and a plain nginx, all in Docker. Mailgun points at a stub on the box, and there's no Sentry, Discord or Google key, so nothing leaves it. Publishes go to A14's local sink, not S3.
- **Database host** (`db_instance_type`, default `t2.xlarge`, what it ran as for federal 2025): PostGIS 15 in Docker.
- **Data:** A21's synthetic federal fixture only (one federal-size election, about 7,000 booths and 3,600 stalls). The VM loads it on boot with `django-admin migrate` and then `django-admin loaddata synthetic_federal` (`AGENTS.md`). Never load real data into the clone.

It lives in the default VPC. Only the CI runner's address reaches nginx (port 80); only the VM reaches Postgres. There's no SSH: use Session Manager to look inside.

## Running it

Only `.github/workflows/loadtest-clone.yml` applies this root, and it destroys it in the same run. The Terraform CI workflow never plans or applies it.

1. Actions → **Load test clone** → **Run workflow**, on `staging` (the job runs under the `terraform-staging` environment, which `apply-staging` trusts and which allows only `staging`).
2. Fill in:
   - **confirm:** `create and destroy`;
   - **vm_instance_type:** the EC2 type closest to the production droplet (same vCPUs and memory) for the first run, then the size you're trying;
   - **screenshot_election_name:** the federal 2025 election's name exactly as the production site shows it. The screenshot job opens the election by name on the production site (static files on CloudFront, so no load on the production VM), so the clone's election is renamed to it and Firefox renders a federal-size map. Check the screenshot times in the job summary are more than a second or two: a wrong name renders a light not-found page;
   - **db_instance_type**, **django_image** (amd64; if production's image doesn't have A13 yet, build an amd64 image from `staging`), **users** and **minutes** (at most 60).
3. The run applies the clone, waits for the boot script (10 to 20 minutes), then for the chosen minutes runs:
   - Locust's sizing scenario from the runner (`infra/loadtest/sizing.py`): D10's stall submissions, at 200 a minute per 10 users (the site's reads come from S3 after the switchover, not the VM);
   - `pressure.sh` on the VM, over Session Manager: a forced publish of the election every 10 seconds, so publishes run back to back, and each queues a map screenshot on the slow queue (A13), so screenshots run back to back too. The queue's deduplication keeps at most one of each waiting.
4. It always destroys the clone at the end, even when a step failed or the run was cancelled. Check the run's last step says `Destroy complete!`.

## Reading the result

The job summary has the peak CPU on both hosts, the lowest CPU credit balance (t types), how many publishes and screenshots finished and how long they took (the run fails if either never finished or any failed), the VM's peak memory, `publish_status`, and Locust's totals; the HTML report is in the run's artifacts. Write the short report D11 asks for: the recommended VM and database sizes and the headroom measured (peak CPU and memory against the hardware, errors and the 95th percentile latency at the peak). D14's election runbook resizes from it.

## If the destroy failed

Re-run the workflow's failed jobs, or from a laptop with the maintainer's session:

```
cd infra/loadtest-clone
terraform init -backend-config="bucket=<state bucket>"
terraform destroy -var vm_instance_type=x -var screenshot_election_name=x -var locust_cidr=127.0.0.1/32
```

(The three variables are required but don't matter for a destroy.) Then check EC2 → Instances has nothing tagged `purpose=loadtest-clone`.
