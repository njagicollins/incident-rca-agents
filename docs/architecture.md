
# Architecture

## Workflow

```mermaid
flowchart TD
    SN[(ServiceNow<br/>mock MCP server)] -->|new incidents| INTAKE

    subgraph Graph["LangGraph workflow"]
        INTAKE["1. Intake agent<br/>GPT-4.1 mini<br/>parse service, severity, time"]
        GROUP["2. Grouping / dedup<br/>embeddings + similarity store"]
        LOGS["3. Log agent<br/>query Splunk around incident window"]
        RCA["4. RCA agent<br/>GPT-4.1<br/>rank probable root causes + evidence"]
        HUMAN{"5. Human review<br/>approve / reject"}
        RALLY["6. Rally agent<br/>file ONE defect for the whole group"]
        LINK["Link incident to existing defect"]

        INTAKE --> GROUP
        GROUP -->|new problem| LOGS
        GROUP -->|already known| LINK
        LOGS --> RCA
        RCA --> HUMAN
        HUMAN -->|approved| RALLY
        HUMAN -->|rejected: dig deeper| LOGS
    end

    SPLUNK[(Splunk<br/>mock MCP server)] <--> LOGS
    RALLY --> RALLYSYS[(Rally<br/>mock MCP server)]
    LINK --> RALLYSYS
```

**Cross-cutting (applies to every step):** config & secrets · retries & rate limits · checkpoints · logging/tracing · auth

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
