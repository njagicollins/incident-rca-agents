# Architecture

A system that takes ServiceNow incidents, groups the ones that share a cause, gathers Splunk log
evidence, proposes a root cause for a human to approve, and files **one** Rally defect per root cause.

The diagrams below go from "what happens" to "what exists". More views are added as their phase
makes them real: **data flow** (Phase 2), **sequence of one incident** (Phase 4), **security/auth** (Phase 10).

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

**What travels along the arrows** (exact fields are defined in Phase 2):

| Object | Created by | Holds |
|---|---|---|
| `Incident` | Intake agent | id, service, severity, short description, time window |
| `IncidentGroup` | Grouping | the incidents believed to share one root cause |
| `LogEvidence` | Log agent | the relevant log lines and error counts for the group's time window |
| `RCAReport` | RCA agent | ranked probable causes, the evidence for each, confidence |
| `Defect` | Rally agent | title, description, linked incident ids, Rally defect id |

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
        MODELS["Data models<br/>Pydantic · Phase 2"]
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

    DATA[("data/<br/>synthetic JSON · Phase 2")]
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
    SNS --> DATA
    SPS --> DATA
    RS --> DATA
    GRAPH --> VEC
    GRAPH --> CKPT

    classDef planned stroke-dasharray: 5 5
    class GRAPH,LLMC,MCPC,MODELS,FAKE,FOUNDRY,OAI,SNS,SPS,RS,DATA,VEC,CKPT planned
```

**How to read it**
- **Settings flow one way:** `.env` → `config.py` → everything else. No other code reads `.env`.
- **Agents never talk to ServiceNow, Splunk or Rally directly.** They go through the **MCP client**, which calls
  separate **MCP servers**. Swapping a mock for the real system later means changing a server, not the agents.
- **Agents never pick a provider directly.** They ask the **LLM client**, and `LLM_MODE` decides whether it's
  the free fake, Foundry or OpenAI.
- **Cross-cutting concerns** (they touch every component, so they're added in later phases rather than drawn as boxes):
  retries and rate-limit handling (Phase 6) · logging/tracing (Phase 6–8) · auth between agents and MCP servers (Phase 10).

## Build phases

Each finished phase links to a step-by-step guide (what we did, why, tools, commands, gotchas) so the
project can be rebuilt from scratch. Tool choices and alternatives: [decisions.md](decisions.md).

- [X] **Phase 1** — Project setup: repo, structure, config, secrets, first tests
  - Folders, secrets-safe `.gitignore`, `.env.example`, `pyproject.toml`, venv, validated settings loader, 6 tests
  - → [Phase 1 guide](phases/phase-1-setup.md)
- [ ] **Phase 2** — Data models + synthetic ServiceNow / Splunk / Rally data
- [ ] **Phase 3** — Mock MCP servers (ServiceNow, Splunk, Rally)
- [ ] **Phase 4** — Happy path: one incident in → one Rally defect out
- [ ] **Phase 5** — Grouping similar incidents (embeddings + storage)
- [ ] **Phase 6** — Reliability: retries, rate limits, checkpoints
- [ ] **Phase 7** — Human-review step
- [ ] **Phase 8** — CI (GitHub Actions) + Docker
- [ ] **Phase 9** — README + break-it-on-purpose incident story
- [ ] **Phase 10** — MCP security + Deploy to Azure AI Foundry
