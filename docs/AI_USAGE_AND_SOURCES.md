# AI usage declaration and sources

## AI usage
- Claude Code (Anthropic) was used by Mir and a teammate to design and build the first half of the project (steps 0 to 13).
- Ayan then continued by hand with the free Claude chat, with no Claude Code: dashboard polish, replay check, runbook, risk register, report, rehearsal script, release gate and policies.
- The system itself calls Google Gemini models on the free tier (fake data only). The models are listed in config\settings.toml.
- All AI output was reviewed by a human before being committed. Every number in the report comes from files in docs\results or from terminal output.

## Sources
- OWASP's risk list for AI applications and NIST's AI risk guide: named in the spec (sections 21.14 and 25.1) as the checklists to compare our risk register against. Checked 6 Dec 2026: OWASP Top 10 for LLM Applications 2025 (a 2026 edition may exist), NIST AI RMF 1.0 and NIST AI 600-1 (July 2024). See docs\STANDARDS_MAPPING.md.
- Google AI Studio and Gemini API pages for the free-tier limits (checked 27 Nov and 5 Dec 2026).
- GitHub billing and branch protection pages (checked 27 Nov 2026).
- Pakistan data law, re-checked 6 Dec 2026: Chambers Data Protection and Privacy 2026 (Pakistan), Express Tribune 24 Aug 2026, Dawn 20 Aug 2025 and the National CERT advisory NCA-40.082025 (pkcert.gov.pk). Legal summaries only; the official bill text was not found.
- Agent2Agent (A2A) protocol: Linux Foundation press release, 9 Apr 2026 (version 1.0).
- Literature: the papers and standards listed in docs\LITERATURE_REVIEW.md (paper details written from memory; check each arXiv number before submitting).
- The course material and the project spec (docs\SPEC.md).