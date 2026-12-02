# Phase 1: Project setup

**Goal:** a clean, safe project skeleton. That means folders, a secrets-safe Git setup, a private Python
environment, a validated settings loader and the first automated tests. Every later phase builds on this.

**Outcome:** `pytest` passes 6 tests, `ruff check .` is clean, and no secret can reach GitHub.

---

## Tools and resources

| Tool | Version used | What it's for |
|---|---|---|
| Python | 3.11.9 | Language |
| Git + Git Bash | Git for Windows | Version control and the terminal (all commands below are Bash) |
| GitHub | – | Remote repository |
| venv + pip | built into Python | Private environment and installer |
| setuptools | ≥ 68 (build) | Packages the code so it can be installed |
| pydantic / pydantic-settings | 2.14 / 2.16 | Data validation / settings loading |
| langgraph, mcp, openai | 1.2 / 2.3 / 3.x | Installed now, used from Phase 3 |
| pytest | 9.2 | Test runner |
| ruff | 0.17 | Linter (code style checker) |
| VS Code (+ "Markdown Preview Mermaid Support") | – | Editor and diagram preview |

Why each tool was chosen, and what the alternatives are: see [decisions.md](../decisions.md).

---

## Steps

### 1. Create the repo and clone it
Create `incident-rca-agents` on GitHub as a private repo with a README and an MIT license, then clone it and `cd` into it.

### 2. Folders + `.gitignore` (the vault door goes in first)
```bash
mkdir -p src/rca_agents mcp_servers data tests docs
touch .gitignore
```
Contents: [`.gitignore`](../../.gitignore). It blocks `.env` and `.env.*`, allows `!.env.example`, and blocks `.venv/`, Python caches and editor files.

**Why first:** `.gitignore` must exist *before* `.env` does, so that a careless `git add .` can never publish your keys.

**Verify:** `ls -A` shows the folders and `.gitignore`.
```bash
git add .gitignore && git commit -m "Add .gitignore to keep secrets and caches out of Git" && git push
```

### 3. Settings template and real settings file
```bash
touch .env.example      # fill in from the repo copy
cp .env.example .env    # your private copy; put real values here only
```
Contents: [`.env.example`](../../.env.example). It holds `LLM_MODE` (`fake` | `foundry` | `openai`), the Foundry endpoint, key and API version, the deployment names for the two chat models and the embedding model, the backup OpenAI key and `LOG_LEVEL`.

**Why:** code is the recipe and settings are the ingredients. The same code then runs on a laptop, in CI and in Azure, and only `.env` changes.

**Verify:**
```bash
git check-ignore -v .env .env.example
# .gitignore:2:.env             .env           <- ignored
# .gitignore:8:!.env.example    .env.example   <- "!" rule = allowed
```
In `.gitignore` the **last matching rule wins**, which is how `!` can un-ignore a file that an earlier rule blocked.

### 4. `pyproject.toml` + package marker
```bash
touch pyproject.toml src/rca_agents/__init__.py
```
Contents: [`pyproject.toml`](../../pyproject.toml), [`src/rca_agents/__init__.py`](../../src/rca_agents/__init__.py).
- `[project]` gives the name, version, `requires-python = ">=3.11"` and the runtime dependencies.
- `[project.optional-dependencies] dev` holds pytest and ruff (developer-only).
- `[tool.setuptools.packages.find] where = ["src"]` sets up the src layout.
- `[tool.pytest.ini_options]` and `[tool.ruff]` hold the tool settings in the same file.
- `__init__.py` marks the folder as an importable package (`import rca_agents`).

### 5. Virtual environment + install
```bash
python -m venv .venv
source .venv/Scripts/activate        # Windows path; on Mac/Linux it's .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"              # -e = editable (live link to src/), [dev] = include dev tools
```
**Verify:**
```bash
which python                         # must point into .venv/Scripts/python
cd docs && which python && cd ..     # must STILL point into .venv (see Gotcha 1)
python -c "import rca_agents, langgraph, mcp, openai, pydantic_settings; print('All imports OK, version', rca_agents.__version__)"
```

### 6. Settings loader: `config.py`
Contents: [`src/rca_agents/config.py`](../../src/rca_agents/config.py).
- `Settings(BaseSettings)` reads `.env` and environment variables (names match case-insensitively).
- `Literal[...]` allows only the listed values. A typo such as `foundary` fails with a `literal_error`.
- `SecretStr` masks keys as `**********` when printed. Use `.get_secret_value()` to read one on purpose.
- `@model_validator(mode="after")` runs our own check: `foundry` or `openai` mode without its keys fails at startup with a `value_error`.
- `@lru_cache get_settings()` loads the settings once, and the whole app shares that one object.

**Verify (including breaking it on purpose):**
```bash
python -c "from rca_agents.config import get_settings; s=get_settings(); print(s.llm_mode, s.chat_reasoning_deployment)"   # fake gpt-4.1
LLM_MODE=foundary python -c "from rca_agents.config import get_settings; get_settings()"   # literal_error
LLM_MODE=foundry  python -c "from rca_agents.config import get_settings; get_settings()"   # value_error: missing endpoint/key
```
`NAME=value command` sets a variable for that one command only. Real environment variables override `.env`.

### 7. Tests
```bash
touch tests/__init__.py tests/test_config.py
```
Contents: [`tests/test_config.py`](../../tests/test_config.py). There are 6 tests that follow **Arrange → Act → Assert**:
- The defaults to `fake` mode.
- `foundry` and `openai` modes fail without keys, and load with them.
- Secrets never appear in `repr()` or `model_dump()`.
- An unknown mode is rejected.

The `make()` helper passes `_env_file=None`, so tests **never read your real `.env`**. Tests must give the same result on every machine.
```bash
pytest -v          # 6 passed
ruff check .       # All checks passed!
```
**Tip:** prove the tests can fail. Temporarily change the `llm_mode` default to `"foundry"`, watch the tests go red, then change it back.

### 8. Docs
- [`docs/architecture.md`](../architecture.md): Mermaid workflow diagram + phase checklist.
- [`docs/decisions.md`](../decisions.md): why each tool was chosen, and the alternatives.
- This guide.

Commits made in this phase (one per step):
```
Add .gitignore to keep secrets and caches out of Git
Add .env.example listing required settings (no real values)
Add pyproject.toml and rca_agents package
Add validated settings loader (fails fast on missing secrets)
Add tests for settings validation and secret masking
Add architecture diagram, phase checklist and decision log
```

---

## Gotchas we actually hit

### 1. Python 3.11 venv + Git Bash on Windows: the activate script uses a Windows path
**Symptom:** `which python` prints a mixed path such as
`/c/Users/.../incident-rca-agents/\Users\...\.venv/Scripts/python`. Imports work from the project
root but fail in other folders, and the global Python silently takes over.

**Cause:** `.venv/Scripts/activate` sets `VIRTUAL_ENV="C:\Users\...\.venv"`. Bash `PATH` entries are
separated by `:`, so `C:` splits the address in two, and the second half is treated as a *relative* path.

**Fix:** edit the `VIRTUAL_ENV=` line in `.venv/Scripts/activate` to a Bash-style path, and keep the
`export VIRTUAL_ENV` line right after it:
```bash
VIRTUAL_ENV="/c/Users/<you>/.../incident-rca-agents/.venv"
export VIRTUAL_ENV
```
Then run `deactivate && source .venv/Scripts/activate`, and check `which python` from a subfolder.
`.venv/` is not committed, so **redo this every time you recreate the venv**.

### 2. Editing that line carelessly breaks activation in other ways
- `VIRTUAL_ENV=VIRTUAL_ENV="..."` (pasted twice) makes the variable's *value* start with `VIRTUAL_ENV=`. The
  path is then invalid, `python` falls back to the global interpreter, and you get `ModuleNotFoundError: No module named 'rca_agents'`.
- Deleting `export VIRTUAL_ENV` means child programs (pip, pytest, editors) can't see the variable.

**Rule of thumb:** when something "can't be found", first ask **which** program is looking: `which python`.

### 3. Shell basics that bite
- `>` overwrites a file and `>>` appends to it.
- Git tracks files, not folders: empty folders never appear in `git status`.
- Files that start with `.` are hidden. Use `ls -A` to see them.
