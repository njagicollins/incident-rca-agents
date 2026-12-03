# Architecture

A system that takes ServiceNow incidents, groups the ones that share a cause, gathers Splunk log
evidence, proposes a root cause for a human to approve, and files **one** Rally defect per root cause.

The diagrams below go from "what happens" (1) to "what exists" (2) to "what the data looks like" (3).
More views are added as their phase makes them real: **sequence of one incident** (Phase 4),
**security/auth** (Phase 10).

---

## 1. Workflow: what happens, in what order

```mermaid
flowchart TD
    SN[("ServiceNow<br/>(mock)")] -->|raw ticket| INTAKE

    subgraph Graph["LangGraph workflow (shared state, checkpointed after every step)"]
        INTAKE["1. Intake agent<br/><i>GPT-4.1 mini</i><br/>extract service, severity, time window"]
        GROUP{"2. Grouping / dedup<br/><i>embeddings</i><br/>seen this problem before?"}
        LOGS["3. Log agent<br/>pull errors around the time window"]
        RCA["4. RCA agent<br/><i>GPT-4.1</i><br/>rank probable root causes + cite evidence"]
        HUMAN{"5. Human review<br/>approve / reject"}
        RALLY["6. Rally agent<br/>file ONE defect for the whole group"]
        LINK["Link incident to the<br/>existing group / defect"]

        INTAKE -->|Incident| GROUP
        GROUP -->|"new IncidentGroup"| LOGS
        GROUP -->|"duplicate: Incident"| LINK
        LOGS -->|"IncidentGroup + LogEvidence"| RCA
        RCA -->|RCAReport| HUMAN
        HUMAN -->|"approved RCAReport"| RALLY
        HUMAN -->|"rejected + reviewer feedback"| LOGS
    end

    SPLUNK[("Splunk<br/>(mock)")] <-->|"query ⇄ log lines"| LOGS
    RALLY -->|Defect| RALLYSYS[("Rally<br/>(mock)")]
    LINK -->|"link to defect id"| RALLYSYS
```

**What travels along the arrows.** These are all defined in [`models.py`](../src/rca_agents/models.py), and their fields are shown in [diagram 3](#3-data-model-what-each-object-looks-like):

| Object | Created by | Holds |
|---|---|---|
| `Incident` | Intake agent | ServiceNow number, service, severity, short description, opened-at time |
| `IncidentGroup` | Grouping | the incidents believed to share one root cause |
| `LogEvidence` | Log agent | the Splunk query used, its time window, and the matching log lines |
| `RCAReport` | RCA agent | probable causes ranked by confidence, each citing its evidence |
| `Defect` | Rally agent | title, description, severity, linked incident numbers, Rally id (once assigned) |

**Key ideas in this diagram**
- **Group before analysing.** 100 incidents with one cause mean one expensive analysis and **one** defect, not 100.
- **Cheap model for routine steps, strong model for diagnosis** (GPT-4.1 mini vs GPT-4.1).
- **A human approves before anything is filed.** A rejection loops back with feedback to gather more evidence.
- **Checkpointed state.** If the run crashes or is paused for review, it resumes from the last finished step.

---

## 2. Components: what exists and how it connects

Solid boxes are built. **Dashed boxes are planned**, labelled with the phase that builds them.

```mermaid
flowchart LR
    ENV[".env<br/>(private settings)"] --> CFG

    subgraph App["rca_agents (Python package)"]
        CFG["config.py<br/>validated Settings"]
        GRAPH["Workflow + agents<br/>LangGraph · Phase 4"]
        LLMC["LLM client<br/>mode switch · Phase 4"]
        MCPC["MCP client<br/>Phase 3"]
        MODELS["models.py<br/>Pydantic data models"]
        LOADER["data_loader.py<br/>reads + validates JSON"]
        SYNTH["synthetic.py<br/>seeded data generator"]
    end

    subgraph Providers["LLM providers (picked by LLM_MODE)"]
        FAKE["fake<br/>canned answers, free"]
        FOUNDRY["Azure AI Foundry<br/>gpt-4.1-mini · gpt-4.1 · embeddings"]
        OAI["OpenAI<br/>backup"]
    end

    subgraph Tools["MCP servers (mocks) · Phase 3"]
        SNS["ServiceNow server"]
        SPS["Splunk server"]
        RS["Rally server"]
    end

    DATA[("data/*.json<br/>incidents · logs · answer key<br/>generated, not committed")]
    VEC[("Similarity store<br/>Phase 5")]
    CKPT[("Checkpoint store<br/>Phase 6")]

    CFG --> GRAPH
    CFG --> LLMC
    GRAPH --> LLMC
    GRAPH --> MCPC
    GRAPH --> MODELS
    LLMC --> FAKE
    LLMC --> FOUNDRY
    LLMC --> OAI
    MCPC -->|MCP protocol| SNS
    MCPC -->|MCP protocol| SPS
    MCPC -->|MCP protocol| RS
    SYNTH -->|writes| DATA
    SYNTH --> MODELS
    LOADER -->|reads| DATA
    LOADER --> MODELS
    SNS --> LOADER
    SPS --> LOADER
    GRAPH --> VEC
    GRAPH --> CKPT

    classDef planned stroke-dasharray: 5 5
    class GRAPH,LLMC,MCPC,FAKE,FOUNDRY,OAI,SNS,SPS,RS,VEC,CKPT planned
```

**How to read it**
- **Settings flow one way:** `.env` → `config.py` → everything else. No other code reads `.env`.
- **Agents never talk to ServiceNow, Splunk or Rally directly.** They go through the **MCP client**, which calls
  separate **MCP servers**. Swapping a mock for the real system later means changing a server, not the agents.
- **Agents never pick a provider directly.** They ask the **LLM client**, and `LLM_MODE` decides whether it's
  the free fake, Foundry or OpenAI.
- **Data is checked at every border.** `synthetic.py` builds every record through the models before writing.
  `data_loader.py` validates the JSON through the same models again when reading, because a file can change after it's written.
  The mock servers only read data through the loader.
- **Rally starts empty.** Defects are created by the workflow, so there is no synthetic Rally data.
- **Cross-cutting concerns** (they touch every component, so they're added in later phases rather than drawn as boxes):
  retries and rate-limit handling (Phase 6) · logging/tracing (Phase 6–8) · auth between agents and MCP servers (Phase 10).

---

## 3. Data model: what each object looks like

The "forms" every step fills in. All of them reject unknown fields (`extra="forbid"`), and all times
must carry a timezone (stored in UTC).

```mermaid
classDiagram
    direction LR

    class Incident {
        str number
        str service
        Severity severity
        str short_description
        str description
        datetime opened_at
    }
    class IncidentGroup {
        str group_id
        list~Incident~ incidents
        services() set
        first_seen() datetime
    }
    class LogEntry {
        datetime timestamp
        str service
        str host
        LogLevel level
        str message
        str trace_id
    }
    class LogEvidence {
        str query
        datetime window_start
        datetime window_end
        list~LogEntry~ entries
        error_count() int
    }
    class ProbableCause {
        str summary
        float confidence
        list~str~ evidence
    }
    class RCAReport {
        str group_id
        list~ProbableCause~ causes
        top_cause() ProbableCause
    }
    class Defect {
        str defect_id
        str title
        str description
        Severity severity
        list~str~ linked_incidents
    }
    class Severity {
        <<enumeration>>
        critical
        high
        moderate
        low
    }
    class LogLevel {
        <<enumeration>>
        DEBUG
        INFO
        WARN
        ERROR
    }

    IncidentGroup "1" o-- "1..*" Incident : contains
    LogEvidence "1" o-- "0..*" LogEntry : contains
    RCAReport "1" o-- "1..*" ProbableCause : ranked causes
    IncidentGroup ..> LogEvidence : first_seen sets the search window
    LogEvidence ..> RCAReport : log lines quoted as evidence
    RCAReport ..> Defect : top cause becomes the title
    IncidentGroup ..> Defect : incident numbers become linked_incidents
    Incident --> Severity
    LogEntry --> LogLevel
```

**Rules each form enforces** (each one is covered by a test in [`tests/test_models.py`](../tests/test_models.py)):

| Object | Rule | Why |
|---|---|---|
| `Incident` | `number` matches `INC` + 7 digits | the real ServiceNow format, so `CHG…` change numbers or typos are rejected |
| `Incident`, `LogEntry`, `LogEvidence` | datetimes must include a timezone | RCA matches incidents to logs **by time**, so a hidden timezone mismatch blames the wrong log lines |
| `IncidentGroup` | at least 1 incident | an empty group is meaningless |
| `LogEvidence` | `window_end` after `window_start` | time can't run backwards |
| `ProbableCause` | `confidence` between 0 and 1, **at least one evidence item** | anti-hallucination: every claimed cause must point to proof |
| `RCAReport` | causes ordered by confidence, highest first | `top_cause` is always `causes[0]` |
| `Defect` | `defect_id` is empty until Rally assigns one (`DE` + digits) | we draft the defect, and Rally stamps the id |

## Build phases

Each finished phase links to a step-by-step guide (what we did, why, tools, commands, gotchas) so the
project can be rebuilt from scratch. Tool choices and alternatives: [decisions.md](decisions.md).

- [X] **Phase 1** — Project setup: repo, structure, config, secrets, first tests
  - Folders, secrets-safe `.gitignore`, `.env.example`, `pyproject.toml`, venv, validated settings loader, 6 tests
  - → [Phase 1 guide](phases/phase-1-setup.md)
- [X] **Phase 2** — Data models + synthetic ServiceNow / Splunk data
  - Pydantic models with validation rules, a seeded generator with 2 planted root causes + an answer key, a validating loader, 35 tests
  - → [Phase 2 guide](phases/phase-2-data.md)
- [ ] **Phase 3** — Mock MCP servers (ServiceNow, Splunk, Rally)
- [ ] **Phase 4** — Happy path: one incident in → one Rally defect out
- [ ] **Phase 5** — Grouping similar incidents (embeddings + storage)
- [ ] **Phase 6** — Reliability: retries, rate limits, checkpoints
- [ ] **Phase 7** — Human-review step
- [ ] **Phase 8** — CI (GitHub Actions) + Docker
- [ ] **Phase 9** — README + break-it-on-purpose incident story
- [ ] **Phase 10** — MCP security + Deploy to Azure AI Foundry
