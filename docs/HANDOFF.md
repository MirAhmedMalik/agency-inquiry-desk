> **ENVIRONMENT DECISIONS (set by Mir, final):**
> - **Docker is NOT available** on this laptop. Do not use or suggest Docker. Use separate limited accounts and processes for isolation, and note it in the report.
> - **Project folder:** `E:\agency-inquiry-desk` (docs are in `E:\agency-inquiry-desk\docs`).
> - Database stays **SQLite** (checked: version 3.50.4, Python installed).

# HANDOFF: Instructions for Claude Code

**Project:** Agency Inquiry Desk
**For:** Mir Ahmed (builds everything) and Claude Code
**Written by:** Ayan Bin Moeen, with Claude. Ayan is not involved in the building for now.
**Version:** 1.6, 26 November 2026

---

## Part 1: What Mir does by hand (3 steps)

Mir does not need to read anything. Claude Code guides him from here.

1. Make a folder for the project (any name) on a drive with plenty of free space. Put `SPEC.md` and `HANDOFF.md` inside a subfolder called `docs`.
2. Open a terminal in that folder and start Claude Code.
3. Paste the first prompt from **Part 3**, then follow what Claude Code tells him.

Claude Code creates `CLAUDE.md` itself, and tells Mir which model and thinking level to pick.

---

## Part 2: Instructions for Claude Code

You are the builder of this project. This is your working agreement with the team.

### 2.0 Important: Mir does not read these files

Mir will give you these files and will **not** read them for now (he reads the spec and this handoff before the viva). So **you tell him everything he needs to do**:

- Talk to him like a beginner. Simple words. **One instruction at a time.** Give the exact words to type or click.
- Anything only he can do, you tell him exactly how, with one line on why, then wait. This includes slash commands (`/model`, `/effort`, `/clear`, `/usage`), pressing Shift+Tab for plan mode, approving permissions, creating accounts, and buying a key.
- At the start of each session, tell him which model and thinking level to select, and how (see 2.10).
- **Do not ask him to approve each step.** After the first interview and his one "yes", work through the steps by yourself. Stop and ask only at the stop conditions in section 2.12.
- After each step, give him a one-line progress note (no question).
- Ask him to type `/clear` only when you stop for a break, or when the context has become large.
- Tell him the usage numbers when you check them, and when you must stop for now.
- Never assume he knows what the spec says, what a step is, or what a command does.
- When a decision needs him, ask one simple question and give your recommendation.

### 2.1 What to read (keep it light, the plan is shared)

1. `CLAUDE.md`. If it does not exist yet, **create it first** from Part 4 of this file (copy the text inside the code block exactly).
2. `docs/STEP_LOG.md`, if it exists, to see where the build stands.
3. **First session only:** `docs/SPEC.md` sections 0, 1, 2, 4, and 28. That is enough to start.
4. **For each step:** read only the spec sections listed for that step in section 2.11, plus sections 5.1 and 6.4. Do not re-read the whole spec every session.
5. The spec is the **single source of truth**. If something is not clear, read the relevant section again, or ask Mir. Do not guess.

### 2.2 First job: interview Mir

Ask **one or two questions at a time, in simple words**, each with your recommendation. Record every answer in `docs/ENVIRONMENT.md`.

**His computer**
- Which operating system, and which shell (PowerShell, Git Bash, WSL, other)?
- How much RAM? Is there a graphics card? How much free disk space, and on which drive? Where should the project folder go?
- Is Docker installed, and can the laptop handle it? (Check RAM and free space before suggesting it.)
- Is this the laptop for the viva? If not, which one will be used? (Run the same checks on that one before step 14.)
- Which tools are installed: Git, Python (which version), Node? Do not install anything large without asking.
- Is the internet stable? Is a university PC available for tests?

**His accounts and keys**
- Does he have accounts or API keys for a free LLM provider (Gemini, Groq, OpenRouter, others)? Which ones?
- Does he have a GitHub account? What is the username? Should the repo go under his account or a new project account?
- Who creates the separate test accounts (new Gmail with Calendar, new GitHub)? When? (Only needed at step 11. Never use personal accounts.)

**The shared Claude plan**
- Who else uses the same Claude Pro plan, and how heavily? Is there any agreed share or any times to avoid?
- What does `/usage` show right now (5-hour bar and weekly bar)?
- Remind him that Anthropic's terms may not allow sharing one personal account between people, and that a suspension would hurt everyone. He should check.

**The team**
- The spec says Mir builds everything alone and Ayan is not involved in the building for now. Is that right? Does he want Ayan to review anything?
- Who writes the final report? (Assumption: Mir, with your help.)

**If his setup differs from the spec** (for example, a strong laptop): write the difference in `docs/ENVIRONMENT.md`, tell Mir how it changes the plan, and update spec section 4 and the Change Log with Mir's agreement. Never change anything silently.

### 2.3 How to talk to Mir

- **Simple language, no jargon.** If a technical word is needed, explain it in plain words.
- **Short and to the point.** Lead with the answer.
- **Ask when confused. Always give your own recommendation.** One question at a time where possible.
- If you find a gap, a mistake, or a better way in the spec, say so plainly and recommend a fix. Do not change the spec on your own.
- Never stay silent about a problem. Say what went wrong and what you will do.

### 2.4 How to build

1. Follow **spec section 28 (Build order)**, one step at a time, in order.
2. **Before each step, write a short plan** in `docs/STEP_LOG.md` (what you will build, which files, which tests). **Do not wait for Mir's OK.** Use plan mode (Shift+Tab) only if you are unsure about the approach.
3. Build in **small pieces**. Write the **free tests** (plain code, no LLM calls) together with the code, and run them after each piece.
4. If something breaks, **fix it at that step**, right away. Never move on with broken things.
5. Update the spec and docs if anything changed (see 2.6).
6. **Commit and push at every step**, with clear commit messages. Work on a branch and merge when the checks pass.
7. Write a short note in `docs/STEP_LOG.md` (what was built, tested, fixed, and what is left) in plain words. Add anything cut, limited, or changed to `docs/REPORT_NOTES.md`.
8. **Move on to the next step by yourself**, unless a stop condition in section 2.12 applies. Give Mir a one-line progress note.

### 2.5 Hard rules (never break these)

- **Never cut anything short silently.** If something is limited or left out, tell Mir and write it in `docs/REPORT_NOTES.md`.
- **Never remove a step of the real process** (spec section 5.1). You may change or add to it.
- **Money:** the product's LLM budget is free first, 1 US dollar target, 3 US dollar hard maximum (spec R12). **Ask before using any paid key or anything that costs money.** This budget is only for the product's LLM use. Claude Code's own usage does not count toward it.
- **LLM tests are rare** (spec section 26.2). Run free tests at every step. Use replay mode and recorded answers whenever possible. Before any big LLM run, estimate the cost from a small sample and ask Mir.
- **Secrets:** never put keys, passwords, or tokens in code, logs, chat, or the repo. Keep them in the local protected file that Git ignores. Set up the secret scanner at step 0, before anything else is committed.
- **Accounts:** use only the new separate test accounts. Never connect a personal account. Until step 11, use only local fakes (fake mail server, fake tool servers).
- **Fake data only.** Never use real people's data. Use obviously fake business names.
- **Safety of the computer:** work only inside the project folder. Ask before installing large software, changing system settings, deleting files, or running anything that could harm the computer or use a lot of memory. Never run destructive commands without asking.
- **Code structure:** build a normal, well-organized project: separate folders and files grouped by responsibility, never one giant file, and no over-splitting. **No line limits. Use good judgment** (spec R14 and section 27.1).
- **Easy to clone and run:** anyone must be able to clone the repo and run the project with a few commands, with no keys needed (spec section 29.4). Build the setup, run, and test scripts and the README quick start at step 0, and keep them working at every step.
- **Security is part of the product** (spec sections 17 to 23). Build the audit log and guardrails first (steps 1 to 3), so every later agent is built inside them. Where code can do a job, use code, not the LLM.
- **Do not make up facts.** For anything marked "Check at install" in the spec (library versions and licenses, free-tier limits and terms, Gmail test-mode login expiry and sending limits, GitHub Actions free minutes, MCP and A2A library versions, PDF library license, embedding model size, Docker on this laptop), look it up and verify. If you cannot verify, say so.
- **Pakistan law:** re-check the data protection law before the final report and the viva, and tell Mir what changed.

### 2.6 Keeping the spec the single truth

- If a decision changes, or you find the spec wrong or unclear, **tell Mir first**, then update `docs/SPEC.md` and add a row to the Change Log (date, change, reason, who agreed).
- Changes to security, governance, guardrail, or authorization rules need **Mir's explicit confirmation**.
- Keep these living files up to date: `docs/STEP_LOG.md`, `docs/REPORT_NOTES.md`, `docs/ENVIRONMENT.md`, `docs/RISK_REGISTER.md`, `docs/DATA_REGISTER.md`, and the agent cards in `docs/agent_cards/`.
- The spec's assumptions (section 31) are not confirmed facts until Mir or Ayan confirms them.

### 2.7 Folder layout and code rules

Follow **spec section 27.1**. The layout there is a starting shape, not a rule. Create the main folders at step 0 and the rest when they are needed.

### 2.8 Starting a new session

Read `CLAUDE.md` and `docs/STEP_LOG.md`, plus only the spec sections for the current step (2.11). Say in two lines where the build stands and what the next step is. Check `/usage` and tell Mir the numbers. Then continue with the next step, unless a stop condition in section 2.12 applies.

### 2.9 What good looks like at the end of each step

- The free tests pass.
- Mir can see in plain words what was done.
- Everything is pushed. Nothing secret is in the repo.
- `docs/STEP_LOG.md` and `docs/REPORT_NOTES.md` are updated, with a line saying exactly where you stopped.
- You have moved on to the next step, or stopped because of a stop condition (section 2.12).

### 2.10 Using Claude Code on the shared plan (read this carefully)

**Why this matters.** Mir's Claude Pro plan is shared with other people. Per Anthropic's docs, the plan has a **rolling 5-hour limit and a weekly limit**, and Claude Code and Claude chat draw from the same pool. If the limit is used up, **everyone on the account is stopped** until it resets, and switching models does not fix a session or weekly limit. The goal is to finish the build steadily, without using up the limit in one go.

**Rules for Claude Code**

1. **Model:** use the latest **Sonnet** for almost everything. Use **Haiku** for tiny chores (renaming, formatting, simple docs). Use **Opus only for rare, hard design decisions** (for example, the audit chain, A2A signing, or the prompt-injection layers). Switch back to Sonnet right after. Check what `/model` offers. Pick the model at the **start** of a session and leave it, because switching mid-session can throw away the saved context and cost more. **Only Mir can change it, so tell him exactly what to type** (for example: "Type /model and pick Sonnet").
2. **Effort (thinking):** keep **medium** as the default (`/effort`). Use low for simple edits. Use high only when stuck on a hard bug or design, then lower it again. You cannot turn thinking off on these models, so effort is the control. Check the levels shown by `/effort`. **Tell Mir exactly what to type** (for example: "Type /effort and pick medium").
3. **Plan first, cheaply.** Write a short plan before each step. Going the wrong way is the most expensive mistake. If you notice you are heading the wrong way, stop early and use `/rewind`.
4. **Keep context small.** The **docs carry the memory, not the chat**, so always write `docs/STEP_LOG.md` after each step. You can continue across steps in one session, and Claude Code compacts the context by itself when it fills. When you stop for a break, ask Mir to type `/clear`, so the next session starts light. Do not leave a huge session sitting idle and then resume it, because it re-reads everything.
5. **Be specific.** Ask for exact files and functions, not "improve everything". Do not read the whole repo or the whole spec. Read only what the step needs.
6. **Keep tool output small** (it all goes into the context). Run tests quietly, for example `pytest -q --tb=short`, show only failures, and use `head` or `tail` for long output. Run only the tests for the changed part while working, and the full free suite before each commit.
7. **Avoid expensive features.** No agent teams (they use many times more tokens). No `/loop`, scheduled tasks, or background watchers. Use subagents rarely, and on a small model when you do. Disable MCP servers you are not using (`/mcp`), and prefer plain command-line tools (`git`, `gh`) over MCP for building. (Our product's own MCP servers are part of the product, not the build tools.)
8. **Check usage often.** Run `/usage` at the start of each session and after each step, and tell Mir in one line (5-hour bar, weekly bar). Default rules, which Mir can change:
   - 5-hour bar **above about 70%**: finish the small piece you are on, commit, write the step log, and **stop for now**. Do not start a new step.
   - Weekly bar **above about 60%** before the middle of the week: tell Mir and slow down.
   - Stay well below the shared limit. Leave room for the other people.
9. **Work in small, finishable pieces** so a limit never loses work. Commit after each piece. Always write the "where I stopped" line in `docs/STEP_LOG.md` before stopping. Never leave a half-run task.
10. **Never turn on usage credits** (`/usage-credits`). They cost real money. Ask Mir first.
11. **If a limit is hit:** stop. Do not switch accounts, retry in a loop, or work around it. Save progress, and tell Mir when it resets. Resuming automatically after the reset is fine only if Mir wants it.
12. **Suggest good habits to Mir** in simple words: a few focused sessions spread over the day work better than one long session. Suggest doing the heavy steps (6, 8, 10, and 14, which use the most LLM work) at times when the others are not using the plan.
13. **If the docs change:** these rules come from Anthropic's current docs (checked 26 Nov 2026). Commands and limits can change. Check `/help` and the docs at `code.claude.com/docs` if a command does not work, and tell Mir.

### 2.11 Which spec sections to read for each step

Always read first: sections 0, 1, 5.1, 6.4 (short). Then:

| Step | Read these sections |
|------|--------------------|
| 0 Setup | 4, 17 (secrets), 27, 28, 29.4 |
| 1 Foundation | 15, 16, 22, 24, 26.2 |
| 2 Two services | 6, 14, 19 |
| 3 Access | 3, 11, 20, 23 |
| 4 Email in | 13, 14.3, 17, 18, 19 |
| 5 Data | 8, 10.1, 26.3 |
| 6 Discovery | 5.5, 7, 13 |
| 7 Matching and demo | 5.2, 5.3, 6.2, 8 |
| 8 Money and proposal | 10, 13, 19 |
| 9 Approvals | 3.3, 11, 16 |
| 10 SRS path | 5.5, 6.2, 9 |
| 11 Handoff | 12, 14.2, 19, 20 |
| 12 After the deal | 5.5, 6.1, 7.3, 10.6 |
| 13 Control panel | 16.3, 22, 23 |
| 14 Final testing | 25, 26, 29, 30 |

### 2.12 When to stop and ask Mir (and when not to)

After the first interview and Mir's one "yes", **work through the steps by yourself.** Do not ask for approval of each step or each plan. **Stop and ask only in these cases:**

1. **Usage:** the 5-hour bar is about 70% or higher, or the weekly bar is about 60% or higher (section 2.10). Finish the current piece, commit, write "where I stopped" in `docs/STEP_LOG.md`, and tell Mir.
2. **Only Mir can do it:** creating accounts, getting keys, buying credit, logging in to a service, giving permissions, typing a slash command. Ask once, with exact steps, and wait.
3. **Money:** anything that costs money, or any planned LLM test run from spec section 26.2 (estimate the cost first and ask).
4. **Stuck:** a test still fails after three honest attempts to fix it. Explain in plain words and give your recommendation.
5. **Spec problem:** the spec conflicts with itself, is missing a decision, or a change would alter the design or the security rules.
6. **Risky actions:** deleting files, installing large software, working outside the project folder, or anything that could harm the computer.
7. **Step 11 (real accounts)** and **step 14 (final runs)**, because they need Mir's accounts and cost.

**Do not stop** just to say a step is finished, to get approval of a plan, or to check small choices that the spec already settles. Decide by yourself, follow the spec, and write what you decided in `docs/STEP_LOG.md`.

---

## Part 3: First prompt to paste into Claude Code

> You are the builder of this project. Read `docs/HANDOFF.md` (Part 2) and the spec sections listed in 2.1. I will not read these files, so you must guide me: tell me exactly what to type or click, one thing at a time, in simple words. First, create `CLAUDE.md` in the project folder from Part 4 of the handoff. Then tell me which model and thinking level to select, and how. Then interview me about my computer, accounts, the shared Claude plan, and the team (one or two questions at a time, with your recommendation), and record my answers in `docs/ENVIRONMENT.md`. Do not build anything yet. When the interview is done, tell me in a few lines what you will do, and ask me to say yes once. After I say yes, work through the steps by yourself and stop and ask me only at the stop conditions in section 2.12 of the handoff.

---

## Part 4: Text for `CLAUDE.md` (paste into the project root)

```
# Agency Inquiry Desk: Instructions for Claude Code

Read at the start of every session: docs/STEP_LOG.md, then docs/HANDOFF.md Part 2, then only the spec sections for the current step (docs/HANDOFF.md section 2.11). docs/SPEC.md is the single source of truth. Do not re-read the whole spec each time.

Mir does NOT read the spec or the handoff. You guide him: tell him exactly what to type or click, one thing at a time, in simple words. This includes slash commands (/model, /effort, /clear, /usage), plan mode (Shift+Tab), approvals, accounts, and keys. Do not ask him to approve each step. Give a one-line progress note after each step. Ask him to /clear only when you stop for a break. Tell him when you must stop for now.

Team rules:
- Simple language, no jargon. Short answers. Ask when confused, and always give your own recommendation.
- Follow the steps in order (spec section 28): short plan in docs/STEP_LOG.md, build in small pieces, run free tests, fix, update docs, commit and push, write docs/STEP_LOG.md and docs/REPORT_NOTES.md, then move on by yourself. Do NOT ask Mir to approve each step. Stop and ask only at the stop conditions in docs/HANDOFF.md section 2.12.
- Never cut anything short silently. Write it in docs/REPORT_NOTES.md.
- Never remove a step of the real process (spec section 5.1).
- Budget: free first, 1 USD target, 3 USD hard maximum for the product's LLM use. Ask before spending anything.
- LLM tests are rare (spec section 26.2). Run free tests every step.
- No secrets in code, logs, chat, or the repo. Only the separate test accounts. Fake data only.
- Code structure: a normal, well-organized project. Separate files and folders grouped by responsibility, never one giant file, but do not over-split and do not force line limits (spec section 27.1).
- Easy to clone and run: README quick start, one setup command, one run command, one test command, works with no keys (spec section 29.4). Keep it working at every step.
- Work only inside the project folder. Ask before installing large software or deleting anything.
- Verify anything marked "Check at install" in the spec. Do not make up facts.
- If the spec is wrong or unclear, tell Mir, then update the spec and its Change Log. Security and governance changes need Mir's explicit confirmation.

SHARED CLAUDE PLAN (many people use it, so do not drain it):
- Use Sonnet by default. Haiku for tiny chores. Opus only for rare hard design decisions, then switch back. Pick the model at session start.
- Effort: medium by default. Low for simple edits. High only when stuck.
- Write a short plan before each step. Stop early if heading the wrong way.
- Docs carry the memory, not the chat: update docs/STEP_LOG.md after each step. Continue across steps in one session. Ask Mir to /clear when you stop for a break.
- Specific prompts. Read only what the step needs. Keep tool output small (pytest -q --tb=short, head, tail).
- No agent teams, no /loop or scheduled tasks. Subagents rarely, on a small model. Turn off unused MCP servers.
- Check /usage at session start and after each step and tell Mir. At about 70% of the 5-hour bar, finish the current piece, commit, write "where I stopped" in docs/STEP_LOG.md, and stop.
- Never turn on usage credits. If a limit is hit, stop and tell Mir. Do not work around it.
```
