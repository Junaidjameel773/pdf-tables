# Project rules

- Only work on public repositories owned by Junaidjameel773. Never touch private repositories.
- One issue per PR. The PR body must contain `Closes #N`.
- Tests and lint must pass before a PR is opened or merged:
  `uv run ruff check && uv run ruff format --check && uv run pytest`
- When a feature ships, update the Features and API tables in `README.md` in the same PR.
- No AI attribution in commits, PRs, issues, code or docs.
- Keep code simple: standard library first, no abstractions without a second use.

## Layout

- `src/pdf_tables/extract.py`: extraction core, shared by the CLI and the API
- `src/pdf_tables/lattice.py`: table grid detection from page lines
- `src/pdf_tables/cli.py`: `pdf-tables` command
- `src/pdf_tables/api.py`: FastAPI app
- `tests/`: pytest suite; test PDFs are generated with fpdf2, never committed
