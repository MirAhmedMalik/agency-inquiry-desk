# Diagrams

All data is fake. Mermaid text: it shows as a picture on GitHub and in the VS Code Markdown preview.

## 1. System map
```mermaid
flowchart LR
    C["Client (email only)"] -->|"first email as a file"| IN["mail inbox folder"]
    subgraph FD["Front Desk, port 8701"]
        IG["Input Guard"] --> DI["Discovery"]
        AP["Approvals and offers"]
        FU["Follow-up and scope watcher"]
        WD["Watchdog every 60 s"]
    end
    subgraph BO["Back Office, port 8702"]
        RS["Risk spotter and matching"] --> ES["Estimate and price"]
        ES --> SR["SRS build, QA and Ops review"]
        SR --> HO["Handoff"]
        RT["Retry loop every 30 s"]
    end
    IN --> IG
    FD <-->|"signed A2A messages, 12 fixed types"| BO
    FD -->|"approved replies only"| OUT["mail outbox folder"]
    OUT --> C
    HO -->|"after approval"| TOOLS["GitHub and Calendar, fake for now"]
    ST["Staff"] --> DB["Dashboard, port 8703, this computer only"]
    DB --> Q["Approval queue"]
    Q --> FD
    subgraph SH["Shared parts"]
        LLM["LLM layer: caps, fallback, replay"]
        AU["Audit log, hash chain"]
        AX["Logins, roles, approval tokens, emergency stop"]
    end
    FD --- SH
    BO --- SH
    LLM --> G["Google Gemini, free tier"]
```
The Back Office never contacts the client. Anything that goes out passes the Front Desk and a human approval first.

## 2. Threat map
```mermaid
flowchart TB
    A["Attacker or mistake"] --> E1["Client email: text, hidden text, headers, sender name"]
    A --> E2["Attachments and links"]
    A --> E3["Staff login"]
    A --> E4["Fake A2A message"]
    A --> E5["LLM provider outage or limit"]
    A --> E6["Catalog and past-project data"]
    A --> E7["Keys and libraries"]
    E1 --> L1["Code checks: patterns, size, sender check, strip hidden text"]
    E2 --> L1
    L1 --> L2["Input Guard: no tools, only cleans and summarizes"]
    L2 --> L3["Fixed-form handover with length limits"]
    L3 --> L4["Output check by a different model"]
    L4 --> L5["Human approval before anything goes out"]
    E3 --> D1["Password plus phone code, lockout, session timeout, password again for sensitive actions"]
    E4 --> D2["Signed messages, fixed types, expiry, repeated ids ignored"]
    E5 --> D3["Fallback models, replay mode, cost caps"]
    E6 --> D4["Only humans change the data; agents read only"]
    E7 --> D5["Secret scan on commit, pinned versions"]
    L5 --> AU["Every step in the audit log"]
    D1 --> AU
    D2 --> AU
```
Layers 5 to 8 of spec section 18.2 do not depend on the AI behaving well, so they matter most. Honest limit: no defense is perfect.