# Policy 5: model providers, incidents and retirement
Spec 21.6, 21.7 and 21.15. Steps are in docs\RUNBOOK.md sections 12 and 13.

## Approved model providers
- Only the Google Gemini API on the free tier. The models are the lists in config\settings.toml [llm.models] (names checked 27 Nov 2026). No other provider is approved. Adding one needs a second person, passing tests and a decision log entry.
- What we send: the text of one case for one stage, plus that agent's own prompt and its earlier questions and answers. Rule: never keys, passwords, card numbers or ID numbers, and never another case. Fields sent per agent (checked in the code, 6 Dec 2026): Input Guard: the email subject and text. Discovery: the question list, the case facts, the questions asked last time and the new client answers. Demo Guide: the catalog view (no prices) and the case facts. Requirements Translator and Risk Spotter: the summary and the needs. Matching: the catalog view (no prices) and the numbered requirements. SRS Writer: business, goal, gaps and problems to fix. QA Reviewer: the technical SRS. Proposal Writer: business and offered needs. Negotiator: the options and the client message summary. Output Reviewer: the allowed facts and the draft. Scope Watcher: the agreed needs and the new request summary. Ops Review: the technical SRS. No agent gets keys, other cases or the price list margins. Card numbers, passwords and ID numbers are hidden at intake (services\front_desk\intake\text.py) before the text is stored, and Input Guard reads the stored text (test_intake: secrets_and_links_are_removed).
- Free tier: Google may use free-tier content to improve its products (check Google's current terms). This is acceptable only because every client in this project is fake. Real client data must not go through the free tier.
- If a provider stops or answers with errors: it is not called again for 300 seconds and the next model in the list is tried. If all fail, the case waits and the dashboard shows an alert when a human is needed. Replay mode (no key) is the fallback for demos.
- The AI key is only in .env and never in chat, Git or logs (runbook section 8).
- Approved software: only the fixed versions in requirements.lock (installed by scripts\setup.ps1). Security check before release: scripts\secret_scan.py and the release gate.

## Incident handling
Stop it, limit the damage, record it, find the cause, fix it, add a test so it cannot happen again. What counts as an incident: a leaked key, a wrong email sent, a duplicate or lost action, a broken guardrail, a broken audit chain.

## Retirement plan
- Turning off an agent: stop the services, mark the agent retired in docs\AGENT_LIST.md, move its card to docs\agent_cards\retired\, remove it from the code by a normal change (second person, tests green). Its key is not issued again.
- Deleting data: back up first, then delete. Automatic cleanup and deleting one case are not built (docs\DATA_REGISTER.md). Whole-environment deletion is possible by hand. This is a known limit.