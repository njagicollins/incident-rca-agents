# Decision log

Why each tool or design choice was made, and what else could do the same job.
Newest at the bottom. Entries marked *(planned)* are chosen but first used in a later phase.

Each entry: **Choice** · **Job it does** · **Why this one** · **Alternatives** (and when you'd pick them instead).

---

### D1. Python 3.11
- **Job:** the language everything is written in.
- **Why:** it's the main language of the AI and agent ecosystem: LangGraph, the MCP SDK, the OpenAI and Azure SDKs all put Python first. 3.11 is fast, mature and widely supported.
- **Alternatives:**
  - **TypeScript/Node**: when the team is web-first. LangGraph.js and the MCP TS SDK exist.
  - **C#/.NET**: in Microsoft-heavy shops, with Semantic Kernel / Microsoft Agent Framework.
  - **Python 3.12/3.13**: when every dependency supports it. It's slightly faster, but newer.

### D2. LangGraph *(planned, Phase 4)*
- **Job:** runs the workflow, meaning which agent goes next, what state is passed along, loops and pauses.
- **Why:** it models the workflow as a **graph** with shared state. Checkpoints (resume after a crash), loops ("rejected → dig deeper") and human-in-the-loop pauses are built in. It's model-agnostic and can later be hosted on Azure AI Foundry.
- **Alternatives:**
  - **Microsoft Agent Framework** (successor to Semantic Kernel + AutoGen): when going all-in on the Microsoft stack.
  - **CrewAI**: quick role-based "crew" prototypes, with less control over the exact flow.
  - **OpenAI Agents SDK**: simple agent handoffs, mainly with OpenAI models.
  - **Azure AI Foundry Agent Service** alone: fully managed, less portable and less control.
  - **Plain Python functions**: tiny linear pipelines with no need for resume, loops or pauses.

### D3. MCP: Model Context Protocol *(planned, Phase 3)*
- **Job:** the standard "plug socket" agents use to call external tools (ServiceNow, Splunk, Rally).
- **Why:** you write a tool server once and any MCP-aware agent or framework can use it. It separates **agent logic** from **tool access**, which is also where security controls (auth, scopes) go.
- **Alternatives:**
  - **Native function/tool calling** in the model API: fewer moving parts, but each tool is tied to one app.
  - **LangChain tools**: convenient inside LangChain/LangGraph, but not reusable outside it.
  - **OpenAPI/REST tool specs**: when the systems already expose clean REST APIs.

### D4. Azure AI Foundry for models, OpenAI as backup *(planned)*
- **Job:** hosts the LLMs and the embedding model the agents call.
- **Why:** enterprise controls (Entra ID auth, private networking, quotas, content filters) and the likely target platform at work. A backup provider keeps us working if a deployment or quota is unavailable.
- **Alternatives:**
  - **OpenAI API directly**: simplest setup, fewer enterprise controls.
  - **AWS Bedrock / Google Vertex AI**: when the company's cloud is AWS or GCP.
  - **Local models (Ollama, vLLM)**: offline work, or when data must not leave the machine.

### D5. Two model tiers: GPT-4.1 mini (routine) + GPT-4.1 (reasoning) *(planned)*
- **Job:** the agents' "brains".
- **Why:** most steps (parsing, routing, summarising) are simple, so we spend the expensive model only on root-cause reasoning. That lowers cost and eases rate-limit (TPM/RPM) pressure.
- **Alternatives:**
  - **One large model everywhere**: simpler, but more expensive and hits limits sooner.
  - **Reasoning models (o-series)** for the RCA step: when cause chains are complex and latency matters less.
  - **Fine-tuned small model**: high volume with stable, repetitive formats.

### D6. Pydantic
- **Job:** checks that data has the right shape and types (the "bouncer" at every door).
- **Why:** it's the standard in modern Python AI tooling (LangGraph, FastAPI and the OpenAI SDK all use it), gives clear errors, is fast (Rust core) and can produce JSON schemas for LLM structured output.
- **Alternatives:**
  - **dataclasses** (built-in): no validation, fine for trusted internal data.
  - **attrs**: a lightweight classes library, with validation as an add-on.
  - **msgspec**: very fast serialisation, smaller ecosystem.
  - **marshmallow**: an older schema library, common in Flask apps.

### D7. pydantic-settings for configuration
- **Job:** reads `.env` and environment variables once, validates them and hands out one typed object.
- **Why:** typos and missing secrets fail **at startup, not mid-incident**. `SecretStr` masks keys in logs and the same Pydantic skills apply.
- **Alternatives:**
  - **python-dotenv + `os.environ.get()`**: simplest, but gives silent `None`s and no validation.
  - **Dynaconf**: layered config (dev/staging/prod files), more features, more complexity.
  - **Hydra / OmegaConf**: experiment-heavy ML projects with many config combinations.
  - **Azure Key Vault**: *where secrets should live in production*. It works alongside a settings loader rather than replacing it.

### D8. `.env` (private) + `.env.example` (public template)
- **Job:** keeps real secrets out of the code and out of Git, while documenting which settings exist.
- **Why:** the common convention (the "twelve-factor app" approach: config lives in the environment). New developers copy the template and fill it in.
- **Alternatives:**
  - **OS environment variables only**: in containers and CI, where `.env` files aren't used.
  - **A secret manager** (Azure Key Vault, AWS Secrets Manager, HashiCorp Vault): production.
  - **direnv**: auto-loads env vars per folder on Mac/Linux.

### D9. `LLM_MODE=fake` as the default *(design choice)*
- **Job:** lets the whole pipeline run with canned, predictable answers, so it needs no API.
- **Why:** building and testing costs nothing, tests can't fail because an API is slow or down, and CI never needs real keys. Real models are switched on by config, not code changes.
- **Alternatives:**
  - **Always call the real model**: realistic, but slow, costly and nondeterministic.
  - **Record/replay** (e.g. VCR.py, pytest-recording): when you want real responses saved once and replayed.
  - **Mocking per test** (unittest.mock): fine-grained, but repetitive across many tests.

### D10. venv + pip for environments and installs
- **Job:** a private "pantry" of libraries per project, and the tool that fills it.
- **Why:** built into Python, zero extra installs, and what every tutorial and CI image assumes. It's the best starting point for learning what the faster tools automate.
- **Alternatives:**
  - **uv**: much faster installs plus lockfiles. A strong upgrade once the basics are clear.
  - **Poetry**: dependency resolution, lockfile and publishing in one tool.
  - **conda**: when you need non-Python dependencies (CUDA, GDAL) or data-science stacks.
  - **pipenv**: older lockfile tool, less common now.

### D11. `pyproject.toml` + setuptools
- **Job:** the project's ID card (name, version, Python), its dependency list and the settings for its tools.
- **Why:** `pyproject.toml` is the official Python standard (PEP 517/518/621). One file replaces `setup.py`, `requirements.txt`, `pytest.ini` and other config files. setuptools is the most widely used build backend.
- **Alternatives (build backend):**
  - **hatchling**: modern and minimal, the default for new PyPA projects.
  - **poetry-core**: if using Poetry.
  - **flit**: very simple pure-Python packages.
  - **`requirements.txt` alone**: scripts that are never installed as a package.

### D12. `src/` layout + editable install (`pip install -e`)
- **Job:** decides where the code lives and how tests import it.
- **Why:** tests import the **installed** package the same way production does, which catches "works on my machine" import bugs. Editable mode means code changes apply instantly, with no reinstall.
- **Alternatives:**
  - **Flat layout** (package in the repo root): simpler, but tests can accidentally import local files.
  - **Plain scripts**: one-off tools, not a maintained system.

### D13. pytest
- **Job:** finds and runs the automated tests (the "fire drills").
- **Why:** the de facto Python standard. Tests are plain functions with `assert`, failure output is readable, `pytest.raises` makes error checks easy, and it has a large plugin ecosystem (async, coverage, recording).
- **Alternatives:**
  - **unittest** (built-in): no install needed, but class-based and more boilerplate.
  - **nose2**: a unittest extension, rarely chosen today.
  - **Hypothesis** (an add-on, not a replacement): property-based testing that generates many inputs.

### D14. ruff
- **Job:** a code style checker (linter) that can also format code.
- **Why:** one very fast tool (written in Rust) replaces several, configured in `pyproject.toml`.
- **Alternatives:**
  - **flake8 + black + isort**: the classic trio (lint, format, sort imports). Three tools to configure.
  - **pylint**: deeper checks, slower and noisier.
  - **mypy / pyright** (complements, not replacements): type checking. Worth adding later.

### D15. Git Bash as the terminal (Windows)
- **Job:** the command line for Git, Python and file operations.
- **Why:** it comes with Git for Windows and uses the same Bash commands as Linux servers, CI runners and Docker, so the skills carry over.
- **Alternatives:**
  - **PowerShell**: Windows-native and powerful, but a different syntax from Linux shells.
  - **WSL** (Windows Subsystem for Linux): a real Linux. Best when doing heavy Docker or Linux work.
- **Watch out:** the Python 3.11 venv activate script needs a manual path fix in Git Bash (see [Phase 1 gotchas](phases/phase-1-setup.md#gotchas-we-actually-hit)).

### D16. Mermaid for diagrams
- **Job:** draws the architecture diagram from text.
- **Why:** the diagram is plain text, so Git tracks every change and you can review it in pull requests. GitHub renders it automatically.
- **Alternatives:**
  - **draw.io / diagrams.net**: free-form visual editing, but a binary-ish file that's hard to review.
  - **PlantUML**: more diagram types, but needs a renderer.
  - **Excalidraw**: a hand-drawn whiteboard style, good for brainstorming.

### D17. Mock external systems with synthetic data only *(design choice; planned, Phases 2–3)*
- **Job:** stands in for ServiceNow, Splunk and Rally.
- **Why:** no real accounts are needed, the scenarios are repeatable, and **no employer or client data ever enters the repo**.
- **Alternatives:**
  - **Vendor sandbox/developer instances** (e.g. a ServiceNow Personal Developer Instance): more realistic, but they need accounts and setup.
  - **Recorded real API responses**: realistic shapes, but risk leaking real data.
