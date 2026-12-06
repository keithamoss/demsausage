---
applyTo: "django/**"
---

# Running the Django Test Suite

The Compose stack must already be running. Do not start a second stack or run host and workspace tests concurrently against the same test database.

## VS Code Dev Container

When attached to the Dev Container, run tests in its shared `/usr/local/bin/python` environment:

```bash
cd django
python -m pytest tests/ --tb=short -q
```

The Dev Container attaches VS Code to the existing `django` service. Its normal Compose startup still runs the service entrypoint; workspace bootstrap installs the locked development dependencies but does not start another Django process or apply migrations.

For breakpoints, use the **Django: debug current pytest file (serial)** configuration in `.vscode/launch.json`. It runs the current file with `-n0` from `django/`.

## GitHub Actions and Copilot's coding agent

`.github/workflows/copilot-setup-steps.yml` starts Postgres/PostGIS, Redis and memcached as services, installs the locked dependencies and sets the test environment from `.github/ci-test.env`. Run the tests directly, with no Compose stack:

```bash
cd django
python -m pytest tests/ --tb=short -q
```

`.github/workflows/checks.yml` runs the same suite, Ruff and `makemigrations --check` on PRs.

## Host terminal

Use `exec` into the already-running `django` container — never `docker compose run` — to avoid the entrypoint startup delay.

### Commands

Fast suite — parallel, skips slow tests (default for development):
```bash
docker compose exec django bash -c "cd /app && pytest tests/ --tb=short -q"
```

Full suite — includes slow integration tests:
```bash
docker compose exec django bash -c "cd /app && pytest tests/ --tb=short -q -m ''"
```

Slow tests only:
```bash
docker compose exec django bash -c "cd /app && pytest tests/ --tb=short -q -m slow"
```

Single file (faster iteration):
```bash
docker compose exec django bash -c "cd /app && pytest tests/loader/test_write_fields.py -v"
```

Single test:
```bash
docker compose exec django bash -c "cd /app && pytest tests/loader/test_convert.py::test_rename_columns -v"
```

Serial execution (for debugging parallel failures):
```bash
docker compose exec django bash -c "cd /app && pytest tests/ -n0 --tb=short -q"
```

## Parallelism

Tests run in parallel by default via `pytest-xdist` (`-n auto` in `addopts`). This is safe because:
- All tests use savepoint rollback (`@pytest.mark.django_db` without `transaction=True`)
- All fixtures are function-scoped
- No shared mutable state between tests

Use `-n0` to disable parallelism when debugging a specific failure.

## Slow tests

The three tests in `test_data_integrity.py` run a full load pipeline against a real ~1700-row CSV and collectively take ~130s. They are marked `@pytest.mark.slow` and **excluded by default** (`-m 'not slow'` in `addopts`). Run them explicitly in CI or before merging significant loader changes.

The fast suite (no slow tests) completes in under 10 seconds.

## Rules

- From the host, always use `docker compose exec django` (not `docker compose run --rm django`) so tests run in the already-running container with no entrypoint overhead.
- From the Dev Container, run `python -m pytest` in `django/`; do not launch another Compose stack.
- Always run foreground (no background terminals) with a generous timeout (≥ 120 000 ms for the fast suite, ≥ 420 000 ms for the full suite). This prevents truncated output.
- If the stack is not running, start it from the host with `docker compose up -d` or reopen the Dev Container.
- Normal Dev Container closure uses Compose shutdown and may stop services previously started from the host in the same project.
