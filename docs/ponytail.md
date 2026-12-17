# Ponytail: how we keep code small and tokens low

This project uses the **ponytail** skill (installed as the `ponytail` plugin) in **full** mode for all coding work. Ponytail means efficient, not careless: the best code is the code never written.

Turn it on: `/ponytail full` (default). Off: "stop ponytail". Related commands: `/ponytail-review` (diff review for over-engineering), `/ponytail-audit` (whole-repo bloat audit), `/ponytail-debt` (list every `ponytail:` shortcut).

## The ladder (stop at the first rung that works)
1. Does it need to exist at all? If the need is speculative, skip it and say so in one line.
2. Is it already in this codebase? Reuse the helper, type or pattern.
3. Does .NET's base library do it? Use it.
4. Does WPF, SQL Server or fo-dicom already cover it? (DB constraint over app code, WPF binding/validation over custom code.)
5. Does a dependency we already have solve it? Never add a new package for what a few lines can do.
6. Can it be one line? Make it one line.
7. Only then: the minimum code that works.

Read the task and the code it touches first. The ladder shortens the solution, never the understanding.

## Rules for this repo
- No interface with one implementation, no factory for one product, no repository wrapper over EF Core's `DbContext`.
- No scaffolding "for later". Phase N code is written in phase N.
- Fewest files possible; the shortest working diff wins.
- A bug fix goes in the shared function all callers route through, not in each caller.
- Mark deliberate shortcuts with a comment naming the limit and the upgrade path:
  `// ponytail: polls Dispatch table every 10 s; switch to a queue if volume grows`
- Non-trivial logic leaves one runnable check behind (e.g. a test in `PCare.Core.Tests`). Trivial one-liners need none.

## Never cut (ponytail does not apply here)
- Validation at trust boundaries: DICOM input, imported files, user forms.
- Error handling that prevents data loss: saving reports, bills, PNDT forms, backups.
- Security: password hashing, roles, secrets kept out of code, audit log.
- PNDT/legal records and medical-safety rules (pregnancy + CT/X-ray guard).
- Accessibility basics and anything the user explicitly asked for.

## Saving tokens in Claude Code sessions
- Read only the docs a task needs (see the table in `CLAUDE.md`), not all of `docs/`.
- Read files by line range or search with Grep when the target is known; don't dump whole files.
- Don't re-read a file right after editing it.
- Reply format: code first, then at most three short lines (what was skipped, when to add it). No feature tours.
- Use subagents only for genuinely parallel or wide searches; do small lookups directly.
- Run long commands (builds, DICOM test runs) in the background instead of polling.
