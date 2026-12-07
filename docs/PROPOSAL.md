# Project proposal: Agency Inquiry Desk

Course: agentic AI. Written 6 Dec 2026 from the final specification (the earlier proposal is outdated). Team: Ayan bin Moeen (23I-0124) and Mir Ahmed (23I-0142). All client data is fake. English only. Cost: 0 USD.

## 1. Problem
A software house gets project inquiries by email. Many clients are small business owners who cannot say what they need in technical words. Staff spend time on questions, matching to existing solutions, estimating, pricing and writing the requirements document (SRS). Mistakes here cost money: wrong prices, invented features, leaked data, or a message sent without anyone checking it.

## 2. Aim
Build a system of cooperating AI agents that handles the early part of this process safely, and keeps a human in charge of every decision that matters. The system receives an inquiry, asks plain questions, matches the need to a catalog of existing solutions, prices it with code, writes a plain-words proposal and an SRS, and hands a ready case to development.

## 3. Scope
Included: Front Desk service (mail, consent, Input Guard, Discovery, approvals, offers, reminders), Back Office service (matching, estimate, price, SRS, QA and Ops review, handoff), a staff dashboard, signed messages between the services (A2A), an audit log, guardrails, a kill switch, a release gate and a risk register.
Not included: voice or WhatsApp clients, languages other than English, real client data, paid services.

## 4. Method
- Plain code wherever possible; AI only where language is needed. Prices, limits and rules are code.
- Every AI call goes through one layer with cost caps, fallback models, a fixed reply form and replay of saved answers.
- Everything that leaves the system needs human approval (four-eyes where money is involved). Client approval uses a one-time code bound to the exact document version.
- A checker model that differs from the writer reviews outgoing text.
- Evidence: 30 hidden fake clients (20 development, 10 sealed and not yet run), 57 attack scripts, 625 automated tests, a release gate, and replay of recorded AI answers.

## 5. Deliverables
Repository with setup, run and test scripts; final specification with diagrams; risk register, policies, agent cards and runbook; test, cost and security result tables; report with limits, assumptions, AI usage declaration and sources; demo video; viva slides.

## 6. Plan
Design and specification (done), build in 14 steps (done), final testing, live run with both services and a real AI, report, demo and slides by Tuesday 8 Dec 2026.

## 7. Risks
Free-tier AI limits may stop live runs (mitigation: replay mode and saved answers). The system may be fooled by hostile emails (mitigation: code checks first, attack tests, release gate). Data law in Pakistan is not settled (mitigation: fake data only, design to the draft bill principles). Small team and short time (mitigation: fixed order of work and a written state file).

## 8. Budget
0 USD: free Gemini tier only, open source software, local computer. Hard cost caps are set in code.

## 9. Ethics
Fake data only. Every client message says it is written by an AI assistant and reviewed by the team, and a client can ask for a person at any time. No pressure tactics, no hidden fees.