# Q&A cheat sheet for the viva

**Why not one prompt?** One prompt cannot read an inbox, use tools, enforce approvals or keep an audit trail.

**Why two services?** The Front Desk talks to the client; the Back Office never does. A signed message of 12 fixed types is the only way across, so a tricked agent cannot reach the client or the tools.

**What stops an attack?** Code checks first, then an Input Guard with no tools, fixed fields with length limits, an output check by a different model, and a human approval. Result: 25 of 25 code attacks stopped; 32 AI-layer attacks wait for the live run.

**Who approves what?** Anything sent to a client, the SRS and the handoff need a human. Approval is bound to the exact content hash, so a changed document is refused.

**What happens in an emergency?** The owner presses stop: everything halts and every agent key is cancelled. Resume needs the password from the last 5 minutes. A wrong password ends the session on purpose.

**Can anyone change the log?** The audit log is a hash chain with a checkpoint. A changed or cut record is detected (test_audit.py). Limit: someone who controls the whole machine could still replace it.

**Did it use real AI?** Yes, free Gemini, fake data only, 113 calls on the 20 dev clients, 0 USD. Batch 2 ran almost entirely on the small model because the strong models hit limits.

**What are the limits?** See docs\REPORT.md, section 5. Main ones: fake data, tests written by the builder, GitHub and Calendar are fakes, only Input Guard and Discovery were run on the 20 clients, 10 sealed clients not run.

**What next?** Real GitHub, Calendar and Gmail, the sealed clients, Roman Urdu and Urdu, phone and WhatsApp clients.

**Why PKR and English only?** The agency is in Pakistan. English only keeps the first version testable.