# Local setup and validation

Prerequisites: Python 3.12, uv 0.7.13, Git and Docker with Compose v2. Use the default
local Docker context. From a fresh clone, run:

```sh
uv lock --check
uv sync --frozen
uv run --frozen python -m scripts.cli --help
uv run --frozen python -m scripts.cli setup --environment ci-small
uv run --frozen python -m scripts.cli test --environment ci-small
uv run --frozen python -m scripts.cli verify --environment ci-small
```

On Windows use the same commands or
`pwsh -File scripts/run.ps1 test --environment ci-small`.
Make is optional. Use `make setup ENVIRONMENT=ci-small`, then
`make test` and `make verify`. Each target propagates errors.

The release environment uses port 55433; CI uses 55432. Select the environment
explicitly with the CLI. Do not point CI at release data. To remove a disposable
target, run `uv run --frozen python -m scripts.cli setup --environment ci-small --teardown`.
This deletes the selected database volume; preserve any needed evidence first.

Direct dependencies are pinned in pyproject.toml. The committed uv.lock was resolved with uv 0.7.13 on Python 3.12. Update it only
when intentionally changing dependencies, using `uv lock --python 3.12`.
Verify the lock and install frozen on every fresh clone. PostgreSQL image tag: postgres:16.9-bookworm. Record
`docker image inspect postgres:16.9-bookworm` repository digests and
`SELECT version()` at verification. No dbt packages are selected yet.
Record the installed Power BI Desktop version from Help > About when available.

Generation, loading, dbt builds, full-pipeline reconciliation, notebooks,
statistical gates and Power BI verification are pending. The CLI rejects
unimplemented operations with a nonzero status.
