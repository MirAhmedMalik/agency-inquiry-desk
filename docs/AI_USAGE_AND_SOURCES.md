# AI usage declaration and sources

## AI usage
- Claude Code (Anthropic) was used by Mir and a teammate to design and build the first half of the project (steps 0 to 13).
- Ayan then continued by hand with the free Claude chat, with no Claude Code: dashboard polish, replay check, runbook, risk register, report, rehearsal script, release gate and policies.
- The system itself calls Google Gemini models on the free tier (fake data only). The models are listed in config\settings.toml.
- All AI output was reviewed by a human before being committed. Every number in the report comes from files in docs\results or from terminal output.

## Sources
- OWASP's risk list for AI applications and NIST's AI risk guide: named in the spec (sections 21.14 and 25.1) as the checklists to compare our risk register against. Exact names and editions were not recorded.
- Google AI Studio and Gemini API pages for the free-tier limits (checked 27 Nov and 5 Dec 2026).
- GitHub billing and branch protection pages (checked 27 Nov 2026).
- The course material and the project spec (docs\SPEC.md).