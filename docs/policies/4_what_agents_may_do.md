# Policy 4: what agents may and may not do
- Deny by default. Each agent has its own identity and key and uses only its own tools.
- Input Guard reads the raw email only. Matching reads the catalog only. Estimator reads the price list and past projects. Handoff acts only after an approval token.
- An agent reaches only the case it works on. Back Office can never contact the client.
- Agents cannot change their own rules or limits. The catalog and price list are read-only for agents.
- Sending an email, creating a repo or a calendar event needs human approval first, and happens once even after a crash or retry.
- Low risk (internal drafts, notes) is automatic. High risk (anything sent to a client, SRS, handoff, rule changes) needs a human.
- The checker uses a different model from the writer. If a guardrail breaks or is unsure, the system stops and asks a human.
- Changing a guardrail, prompt, model, catalog or price list needs a second person and is logged.
Source: spec sections 19, 20 and 21.