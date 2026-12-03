# Phase 2: Data models + synthetic data

**Goal:** define the shape of everything that moves through the workflow, and create a believable,
reproducible fake day of ServiceNow incidents and Splunk logs with **hidden root causes planted inside**.
That gives the mock servers (Phase 3) something to serve and the agents (Phase 4+) a real mystery to solve.

**Outcome:** 35 tests pass (6 from Phase 1 + 29 new). `python -m rca_agents.synthetic` writes
21 incidents, 700 log lines and an answer key.

**Prerequisite:** [Phase 1](phase-1-setup.md) is complete and the venv is active (`source .venv/Scripts/activate`).

---

## How the pieces fit

```mermaid
flowchart LR
    MODELS["models.py<br/>the forms"]
    SYNTH["synthetic.py<br/>the author (runs once)"]
    FILES[("data/<br/>incidents.json<br/>logs.json<br/>ground_truth.json")]
    LOADER["data_loader.py<br/>the reading glasses"]
    USERS["mock servers (Phase 3)<br/>tests · grader (Phase 5)"]

    SYNTH -->|builds every record through| MODELS
    SYNTH -->|writes| FILES
    LOADER -->|reads| FILES
    LOADER -->|validates through| MODELS
    LOADER --> USERS
```

`synthetic.py` is **not** a fake Splunk. It plays "the real world" for one day (apps logging, users
raising tickets) and writes the result to files. The mock **Splunk and ServiceNow servers** are built in
Phase 3. They *serve* these files, and they read them through `data_loader.py`.

---

## Tools and resources

| Tool / feature | Used for |
|---|---|
| Pydantic `BaseModel`, `Field`, `model_validator` | The data models and their rules |
| `ConfigDict(extra="forbid")` | Reject misspelled or unknown fields |
| Pydantic `AwareDatetime` | Reject times without a timezone |
| Pydantic `TypeAdapter` | Validate a whole *list* of models straight from JSON text |
| `enum.StrEnum` (Python 3.11+) | Fixed choices (`Severity`, `LogLevel`) that save as plain strings |
| Regular expressions | Text formats (`^INC\d{7}$`, `^DE\d+$`) |
| `random.Random(seed)` | Reproducible "random" data |
| `pathlib.Path` | File paths that work on every OS and in any working directory |
| pytest `parametrize`, `fixture`, `tmp_path` | One test over many inputs, shared setup, throwaway folders |

Why these were chosen, and what the alternatives are: [decisions.md](../decisions.md) (D18–D22).

---

## Steps

### 2.1 Data models: `src/rca_agents/models.py`
Contents: [`models.py`](../../src/rca_agents/models.py). One class per object in the workflow:
`Incident` → `IncidentGroup` → `LogEntry` / `LogEvidence` → `ProbableCause` / `RCAReport` → `Defect`,
plus the `Severity` and `LogLevel` enums. All of them inherit from `RCAModel` (`extra="forbid"`).
Fields and rules: [architecture diagram 3](../architecture.md#3-data-model-what-each-object-looks-like).

**Verify:** build one valid incident and one invalid one. Pydantic reports **every** broken field at once.
```bash
python -c "
from datetime import datetime
from rca_agents.models import Incident
Incident(number='INC12', service='payments-api', severity='kinda bad',
         short_description='Checkout failing', opened_at=datetime(2026, 12, 1, 9, 0))
"
# -> 3 validation errors for Incident: number (pattern), severity (enum), opened_at (timezone)
```
Each error reads as **which field**, **which rule it broke**, then `[type=..., input_value=...]`.
```bash
git add src/rca_agents/models.py && git commit -m "Add Pydantic data models for the RCA workflow"
```

### 2.2 Model tests: `tests/test_models.py`
Contents: [`test_models.py`](../../tests/test_models.py). There are 20 tests built on one pattern:
**a valid baseline, then change exactly one field** (the `incident(**overrides)` helper). If a test fails,
only one thing changed, so you know exactly which rule broke.
- A fixed clock `T0` is used, never `datetime.now()`, so results are the same on every run.
- `@pytest.mark.parametrize` runs one test over several bad inputs (`INC12`, `inc0010001`, `INC00100011`, `CHG0010001`).
```bash
pytest -v        # 26 passed (6 config + 20 models)
ruff check .
git add tests/test_models.py && git commit -m "Add tests for data model validation rules"
```

### 2.3 Synthetic data generator: `src/rca_agents/synthetic.py`
Contents: [`synthetic.py`](../../src/rca_agents/synthetic.py). It's a "murder-mystery script" for one day
(1 Dec 2026, 08:00–20:00 UTC):

| Storyline (hidden root cause) | Starts | Clue in the logs | Incidents |
|---|---|---|---|
| `db-pool-exhausted`: a deploy shrank the DB pool 50 → 5 | 09:00 | `Deployed payments-api v2.4.0 (db.pool_size 50 -> 5)`, then ~2 h of DB-timeout and upstream-503 errors | 12 (payments-api, checkout-web) |
| `auth-cert-expired`: a TLS certificate expired | 14:00 | certificate warning, then `certificate has expired` errors | 5 (auth-service, mobile-app) |
| `one-off`: unrelated noise | various | – | 4 |

Plus healthy `INFO` background traffic every 3 minutes all day.

Design points:
- **The same root cause is described in different words** ("Checkout failing with 500 errors" vs "Orders stuck at payment step").
  Keyword matching can't group these, which is why Phase 5 uses embeddings.
- **One-offs are mixed in by time** (e.g. `INC0010008` sits among the DB incidents), so grouping can't just be "same hour".
- **The answer key** (`ground_truth.json`) maps every incident to its storyline. It's used later to *measure* grouping accuracy.
- **Seeded** (`random.Random(42)`): the same seed gives byte-identical data everywhere.
- **Every record is built through the models**, so the generator can't write invalid data.
- Incidents are numbered **in time order**, like ServiceNow, by sorting the drafts before numbering.

```bash
python -m rca_agents.synthetic          # Wrote 21 incidents and 700 log lines to .../data/
head -20 data/incidents.json
cat data/ground_truth.json
grep -n "pool_size 50" data/logs.json   # find the planted clue
```

**Generated files are not committed.** Add this to `.gitignore`:
```gitignore
# --- Generated synthetic data (rebuild with: python -m rca_agents.synthetic) ---
data/*.json
```
Commit the recipe (the script), not the cake (its output). See D20.
```bash
git add .gitignore src/rca_agents/synthetic.py
git commit -m "Add deterministic synthetic data generator with planted root causes"
```

### 2.4 Data loader + data tests
Contents: [`data_loader.py`](../../src/rca_agents/data_loader.py), [`test_data.py`](../../tests/test_data.py).
- `load_incidents()`, `load_logs()` and `load_ground_truth()` read the JSON and **validate it through the models again**,
  because files can change after they're written.
- `DATA_DIR = Path(__file__).resolve().parents[2] / "data"` anchors the folder to the **repo root**, not the current
  directory. `synthetic.py` imports this same `DATA_DIR`, so the writer and the reader share one address.
- A missing file raises an error that **says how to fix it** (`Generate it first: python -m rca_agents.synthetic`).
  Every fresh clone will hit this the first time, because the data isn't committed.

`tests/test_data.py` has 9 tests. A `data_dir` fixture generates fresh data into pytest's `tmp_path`, so tests
never touch the real `data/`. The tests check:
- **reproducibility**: same seed gives the same data, different seeds give different data (this replaces committing the JSON),
- **the answer key covers every incident**, and the storyline sizes are 12 / 5 / 4,
- incident numbers follow time order,
- **the mystery is solvable**: every planted incident has ERROR logs from its own service in the 15 minutes before it,
- the "missing file" message tells you how to fix it.

```bash
python -m rca_agents.synthetic
pytest -v                                     # 35 passed
ruff check .
cd docs && python -m rca_agents.synthetic && cd ..   # still writes to <repo>/data, not docs/data
git add src/rca_agents/data_loader.py src/rca_agents/synthetic.py tests/test_data.py
git commit -m "Add data loader that validates JSON through the models; anchor data path to repo root"
```

---

## Gotchas we actually hit

### 1. Paths relative to the current folder
`Path("data")` means "a `data` folder **wherever the command is run from**". Running the generator from
`docs/` would have created `docs/data/`. **Fix:** anchor paths to the code's own location with
`Path(__file__).resolve().parents[N]`, and define the path **once**, imported by every module that uses it.

### 2. Fresh clone has no data
Because `data/*.json` is gitignored, a new clone has no data files. **Fix:** run `python -m rca_agents.synthetic`.
The loader's error message says this.

### 3. `ruff check . --fix` hides what it fixed
Run `ruff check .` **first** to read the problem, then `--fix`. Look before you change.

### 4. Why `python -m rca_agents.synthetic` and not `python src/rca_agents/synthetic.py`
`-m` runs a module **by its package name**, so it works from any folder, package imports (`rca_agents.models`)
resolve correctly, and it uses the active venv's package. `if __name__ == "__main__":` makes `write()` run only when the
file is executed directly, never when a test imports it.
