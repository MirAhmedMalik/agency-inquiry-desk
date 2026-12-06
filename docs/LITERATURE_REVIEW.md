# Literature review and gap statement

Project: Agency Inquiry Desk. Written 6 Dec 2026 for the new project (inbound email, full process, security and governance). All client data in the project is fake.

## 1. Agents that reason, act and repair
ReAct (Yao et al., 2023) lets a language model alternate between reasoning and actions, so that it can use tools and look things up instead of guessing. Reflexion (Shinn et al., 2023) adds feedback on earlier attempts, so that an agent improves its next try. Our checker follows the same idea in a simple form: a reviewer sends bad output back for repair, and after a fixed number of rounds a human takes over. We keep the loops short and bounded because every extra round costs time and money.

## 2. Multi-agent frameworks
AutoGen (Wu et al., 2023) lets several agents solve a task by talking to each other. MetaGPT (Hong et al., 2023) and ChatDev (Qian et al., 2023) give agents the roles of a software company (product manager, architect, programmer, tester) and let them produce software together. These works show that role-based agents can share a long task. They work on a task given to them. They do not receive a vague email from a stranger, find out what the person needs, price it, or answer for the result to a client.

## 3. Grounding and tools
Retrieval-augmented generation (Lewis et al., 2020) grounds answers in a document store. We use the same principle with a catalog and a price list: every claim in a proposal must point to a catalog entry, and prices come from code, not from the model. The Model Context Protocol (MCP) connects a model to tools in a standard way. The Agent2Agent protocol (A2A, now hosted by the Linux Foundation, version 1.0) lets agents of different systems exchange messages. Our two services use signed A2A-style messages of 12 fixed types.

## 4. Security and governance
Indirect prompt injection (Greshake et al., 2023) shows that text an agent reads can carry instructions. We treat all client text as data, check it with plain code first, and keep the agent layer behind code rules. The OWASP Top 10 for LLM Applications (2025 edition) lists the main risks of such systems, and the NIST AI Risk Management Framework (AI RMF 1.0) and its generative AI profile (NIST AI 600-1) give a governance structure. We compared our risk register with both (docs\STANDARDS_MAPPING.md).

## 5. Gap
Published work shows that agents can reason, repair their output, work in teams and talk to each other. It says much less about a complete small-business process that starts with a vague email and ends with an approved, priced requirements document, with plain-words questions for a non-technical client, human approval of everything that leaves the system, an audit trail, and a cost of 0 USD.

Contribution of this project:
1. the whole real process, from first email to handoff, with a human in charge of every decision that matters;
2. plain-words discovery for clients who cannot describe technical needs;
3. security and governance built in: guardrails in code, signed messages, a tamper-evident audit log, kill switch, release gate, risk register mapped to OWASP and NIST.

Limit: tests use fake clients and a small free-tier model, so the project does not claim better accuracy than other systems.

## References
- Yao, S. et al. (2023). ReAct: Synergizing Reasoning and Acting in Language Models. ICLR 2023. arXiv:2210.03629.
- Shinn, N. et al. (2023). Reflexion: Language Agents with Verbal Reinforcement Learning. NeurIPS 2023. arXiv:2303.11366.
- Wu, Q. et al. (2023). AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation. arXiv:2308.08155.
- Hong, S. et al. (2023). MetaGPT: Meta Programming for a Multi-Agent Collaborative Framework. ICLR 2024. arXiv:2308.00352.
- Qian, C. et al. (2023). ChatDev: Communicative Agents for Software Development. ACL 2024. arXiv:2307.07924.
- Lewis, P. et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020. arXiv:2005.11401.
- Greshake, K. et al. (2023). Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection. arXiv:2302.12173.
- Anthropic (2024). Model Context Protocol. modelcontextprotocol.io.
- Agent2Agent (A2A) Protocol, version 1.0. Linux Foundation project. a2a-protocol.org (checked 6 Dec 2026).
- OWASP. Top 10 for LLM Applications, 2025 edition. genai.owasp.org.
- NIST (2023). AI Risk Management Framework 1.0 (NIST AI 100-1). NIST (2024). AI RMF: Generative AI Profile (NIST AI 600-1).