# Mapping to OWASP and NIST AI risk guidance (spec 21.14)

Checked 6 Dec 2026 against secondary sources (not the owasp.org pages themselves). Re-check on owasp.org and nist.gov before the final report.
- OWASP Top 10 for LLM Applications, version 2025 (released 18 Nov 2024). One source says a 2026 edition was published on 4 Aug 2026; its contents were not checked. OWASP also has a separate Top 10 for Agentic Applications, not mapped here.
- NIST AI Risk Management Framework 1.0 (NIST AI 100-1) and the Generative AI Profile NIST AI 600-1 (July 2024).

## OWASP LLM Top 10 (2025)
| OWASP entry | Our risks (docs\RISK_REGISTER.md) | Main protection | Proof |
|---|---|---|---|
| LLM01 Prompt Injection | R-01, R-11, R-12 | Code checks, Input Guard without tools, fixed-form handover, signed messages | test_attack_scripts.py, test_attacks_intake.py, test_a2a.py, scripts\release_gate.py |
| LLM02 Sensitive Information Disclosure | R-03, R-26, R-27, R-28 | Personal details hidden in logs, secret scan, fake data only | test_audit.py, test_secret_scan.py |
| LLM03 Supply Chain | R-34 | Pinned requirements.lock | not tested |
| LLM04 Data and Model Poisoning | R-14 | Only humans change the catalog and past projects (spec 18.2) | not tested |
| LLM05 Improper Output Handling | R-02, R-19, R-20, R-37 | Price list checks, a different model as checker, human approval | test_money.py |
| LLM06 Excessive Agency | R-05, R-18, R-24 | Approval tokens, handoff only after approval, role table | test_approvals.py, test_handoff.py, test_auth.py |
| LLM07 System Prompt Leakage | none (no register row) | Spec 18 and 19: canary words, no agent reveals its instructions. Not verified in code | not tested |
| LLM08 Vector and Embedding Weaknesses | not applicable if we use no vector store (not verified) | - | - |
| LLM09 Misinformation | R-02, R-04, R-25, R-37 | Evidence-based matching and prices, human checks every not-possible match | test_money.py, test_matching.py |
| LLM10 Unbounded Consumption | R-06, R-16, R-31, R-38 | Cost caps before every call, round limits | test_llm.py |

## NIST AI RMF functions
| Function | What we have |
|---|---|
| Govern | docs\policies (4 pages), role table, docs\RISK_REGISTER.md, audit log, docs\RUNBOOK.md |
| Map | Risk register (48 risks), docs\DIAGRAMS.md (system, threat map, process), docs\agent_cards |
| Measure | 716 tests, replay check of 20 clients, scripts\release_gate.py, docs\RESULTS.md |
| Manage | Approvals, emergency stop and resume, pause and take over, retry loop, backup and restore |

Not done: mapping to the 12 risks named in NIST AI 600-1 (list not retrieved).

Gaps stated openly: no proving test for R-11, R-14, R-15, R-16, R-20 to R-22, R-29 and R-34, and none for LLM07.