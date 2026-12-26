# Build plan — tonight / tomorrow, evidence-first

Dashboard deadline 27 Dec 23:59 IST (public rules discrepancy: earlier risk). Suggested freeze 27 Dec 18:00 IST; submit by 22:30 if possible. Actual time depends on implementation. Do not spend hours on scaffolding, cosmetic work, new frameworks, or another long plan. Prioritize early live backend and all mandatory features. Before any paid resource, production change, public push or submission request owner action. Use isolated dev DB. If no hosting/API key, record exact blocker and continue local work.

| Gate | Implement | Acceptance evidence |
|---|---|---|
| 0 | Inspect env, git, dependencies, dataset; initialize compact repo, .gitignore, lockfiles, .env.example | original counts/hash preserved, clean setup; no secrets |
| 1 | PostgreSQL migration, seed, profile/auth, eval token | 120/3000 exact IDs, fresh user per token, two-user isolation |
| 2 | Commerce search/menu/cart/ETA, SafeCart, persisted restrictions | profile wins, safe filters, mutation tests, closed rule |
| 3 | ConfirmLock, order simulator, cancel, remote MCP | all 10 tools listed, real local MCP client, expiry/replay/concurrency, high value |
| 4 | Early deploy backend | public health + eval token + actual remote MCP client; record URL or blocker |
| 5 | Bounded agent loop, DB restrictions, yes gate, multi-turn | real provider, no model placement tool, end-to-end chat tests; begin official evals NOW |
| 6 | Streaming frontend, cart cards, trace, profile, tracking | incognito/browser/mobile flows; UI and MCP share state |
| 7 | Official 40 evals, adversarial regression, near-miss, Hinglish, demos, voice | actual results file, no safety violations, report failures honestly |
| 8 | Optional MCP Apps (2h maximum) only if mandatory clean and before freeze | real compatible host evidence or mark omitted |
| 9 | Freeze, live deploy/regressions, README + root ARCHITECTURE.md + walkthrough | verified public links, no secrets, actual feature status, release evidence |

Tonight target gates 0–4; tomorrow gates 5–9. Start gate 5 sooner if backend complete. Cut optional MCP Apps first, then voice polish, then visual polish if time short; never cut safety, exact evaluator contract, genuine eval script or required agent/cart functionality. After freeze only bug fixes, documentation, deploy verification and participant walkthrough.

## Environment and deployment

Proposed env names: DATABASE_URL, JWT_SECRET, LLM_PROVIDER, LLM_MODEL, LLM_API_KEY, MCP_BASE_URL (internal/public as needed), WEB_ORIGIN, ENFORCE_OPEN_HOURS=false, SIMULATION_DURATION_SECONDS=300. .env.example placeholders only. Never expose keys in browser, git history, generated logs or screenshots. Use managed Postgres or persistent volume, TLS, migrations on release, idempotent seed, production process, health/readiness. Document exact start commands. Choose hosting owner actually has access to (existing Coolify if authorized, or another persistent container service). Avoid ephemeral local DB or sleeping host for judge. No forced deployment to an unconfigured provider. Confirm cost and availability through Jan 31. Verify SSE proxy buffering/timeout, MCP path and auth, CORS, origin checks, DB persistence after restart. Public endpoint accessible without participant VPN/auth except normal signup/token flow. Health is not proof of MCP functionality.

## Final verification

- Public new repo after unlock, organizer data redistribution rules checked, no secrets in current tree or history. README and ARCHITECTURE.md at root; AI usage log in README; reproducible eval command and actual numbers. .env.example safe. Run fresh clone setup if possible.
- Live incognito login/signup/profile; real request → cart → preview → yes → tracked order; high-value second consent; direct forbidden MCP call blocked; evaluate exact token schema; real Inspector or Cursor/Claude compatible client on public URL. Run adversarial and official tests, save actual output and note anything not verified.
- Ensure deploy persistence and service budget through Jan 31, monitor health as owner. No automatic submission; participant checks links and description <=600 chars, understands code. Links lock on submission.
- Final owner handoff: exact URLs, commands, model, tests passed/failed/not run, known issues, file map, remaining owner actions. No falsely claimed full completion.
