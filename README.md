# Observability stack

Run a local monitoring and logging stack against a small HTTP service. It includes scrape configuration, alert rules, a Grafana dashboard and a traffic generator for reproducing failures.

```text
                        /metrics
demo HTTP service <---------------- Prometheus ------+
       |                                               |
       | JSON events                                   v
       v                                            Grafana
    log file --------> Alloy --------> Loki ----------+
```

## Start the lab

Requirements: Docker Engine or Docker Desktop with Compose v2, Bash and Python 3. On Windows run the shell commands in WSL with Docker integration enabled.

```bash
./scripts/up.sh
python3 scripts/traffic.py --mode healthy --seconds 60
```

The first command creates a local `.env` containing a random Grafana password and starts the stack. Image pulls and startup can take a few minutes. All published ports bind to loopback.

| Service | Local address |
| --- | --- |
| Grafana | http://127.0.0.1:3000 |
| Prometheus | http://127.0.0.1:9090 |
| Loki API | http://127.0.0.1:3100 |
| Demo | http://127.0.0.1:8080/ok |

Log in to Grafana as `admin` with the password in `.env`. Open the **Demo / Demo Service** dashboard. It has request volume, error ratio, scrape availability, p95 duration and raw application logs.

To run directly with Compose, copy `.env.example` to `.env` and set a new password. Change the four port variables if another local application uses the defaults. Grafana's administrator password is applied when its database is first created; editing `.env` later does not reset an existing administrator.

## Check the stack

```bash
./scripts/check.sh
python3 tests/smoke.py
```

The first command runs the HTTP app's unit tests, checks Compose and each service configuration, and evaluates the Prometheus rules against synthetic counters. The smoke test calls the live app, then verifies the failure counter reached Prometheus and that its unique event ID, route and HTTP 500 status appear in Loki's JSON log. It produces bounded retry traffic while file discovery and batching catch up and waits up to 120 seconds for each check. If ports were changed, pass `--demo`, `--prometheus` and `--loki` to the smoke test.

The unit test alone requires only Python:

```bash
python3 -m unittest discover -s tests -v
```

GitHub Actions runs the same startup, config checks and live smoke test on push and pull request. It also verifies Grafana's health and dashboard provisioning. The stack is removed after the job, including on failure. See **Actions / Verify observability stack** for the recorded results.

## Incident exercises

### 1. Elevated error rate

Generate a minute of healthy traffic first. Then:

```bash
python3 scripts/traffic.py --mode errors --seconds 90
```

Check the error panel and Prometheus's Alerts page. The rule requires over 20% failing requests for 20 seconds and a minimum request rate. In Grafana Explore, select Loki and enter:

```logql
{service="demo"} | json | status = "500"
```

The injected failures are confined to `/fail`. Restore healthy traffic:

```bash
python3 scripts/traffic.py --mode healthy --seconds 90
```

After the one-minute rate window expires, verify the alert resolves. Record detection and recovery times from the actual run rather than assuming them.

### 2. Unavailable scrape target

```bash
docker compose stop demo
# Wait at least 35 seconds and check DemoTargetDown.
docker compose start demo
python3 tests/smoke.py
```

Expect `up{job="demo"}` to fall to zero while the service is stopped. Once it starts, the next successful scrape clears the alert. This distinguishes failed scraping from application-level errors.

### 3. Slow requests

```bash
python3 scripts/traffic.py --mode slow --seconds 90
```

The `/slow` handler deliberately waits 300 ms. Watch the histogram-derived p95 and restore the healthy workload. Histogram quantiles estimate a bucketed distribution, not a precise per-request duration.

The two alert rules are evaluated in Prometheus; this stack does not deliver alerts to an external inbox. Add Alertmanager and your own notification receiver when you need that.

## Use it with another application

- Keep the monitoring services in `compose.yaml`; replace the demo service or connect the target to the same Docker network.
- Expose a Prometheus-compatible metrics endpoint in your app and update `config/prometheus/prometheus.yml`. Use its service name and internal port, not the published host port. For a different metrics path set `metrics_path`.
- Mount a read-only application-log volume into Alloy. Set the `__path__` and the low-cardinality `service` label in `config/config.alloy`. Keep credentials, raw request headers, customer data and high-cardinality request IDs out of labels.
- Adapt alerts and dashboard expressions to the actual metric names and labels. The `demo_*` metrics are specific to the included example.
- Restart changed services with `docker compose restart prometheus alloy grafana`. Run the checks again.

There is no Docker socket mount, host-wide log access or cloud requirement. The lab is single-node, uses filesystem storage, and is not a production multi-tenant deployment. Prometheus and Loki have no authentication here; retain loopback bindings, and use proper authorization, TLS and restricted networking before deploying beyond a developer machine. Configure persistent storage, backup, quotas and retention for production.

## Files

- `compose.yaml`: service orchestration and named volumes
- `config/`: Prometheus, Grafana, Loki and Alloy configuration
- `example/`: dependency-free Python HTTP service
- `scripts/`: startup, config checks and traffic generation
- `tests/`: HTTP behavior, alert rules and integration smoke test

## Shut down

```bash
docker compose down
# Optional: delete the local lab's metrics, logs and Grafana data.
docker compose down -v
```

The second command deletes the lab's named volumes; don't use it if you need the history. The local `.env` file remains.

## Documentation

- [Prometheus configuration](https://prometheus.io/docs/prometheus/latest/configuration/configuration/)
- [Rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Grafana dashboard provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [Loki filesystem configuration](https://grafana.com/docs/loki/latest/configure/examples/configuration-examples/)
- [Alloy file source](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.file/)

Image versions are fixed release tags; review updates and pin digests before production use.
