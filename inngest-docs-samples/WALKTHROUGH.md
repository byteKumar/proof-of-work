# Walkthrough (for Chaman, before any Inngest call)

## What this is
A docs fix for Inngest. I type-checked every TypeScript code sample on their live docs
against the current SDK (`inngest@4.28.1`) and found six samples, on five pages, that don't
compile because the sample itself is wrong. `fix.patch` fixes them. The test compiles each
changed sample before and after: all six fail before and compile with 0 errors after.

## How it works, in four steps
1. **Get the pages.** The docs are `.mdx` files in the public `inngest/website` repo.
   `check/download.sh` fetches the five pages at commit `607ee2d` from raw.githubusercontent.com.
2. **Pull out the code.** `check/scan.py` walks each page and pulls every fenced code block
   (```ts, ```python ...). Blocks that are `!snippet:` includes are skipped, since those
   point at separately tested files.
3. **Compile each sample on its own.** `tests/ts/compile_all.py` writes each sample to its
   own `.ts` file with a two-line prelude (`import { Inngest }` and `const inngest = new Inngest(...)`)
   and runs `tsc`. Docs leave helpers like `callLLM` undefined, so for every "Cannot find name X"
   error the script adds `declare const X: any` and compiles again. The exception is names the
   SDK gives the handler (`step`, `event`, `attempt`): if one of those is missing, the sample forgot
   to destructure it, which is a real bug.
4. **Before and after.** `tests/make_fixed.sh` applies `fix.patch` to a copy;
   `tests/ts/check_ts.py` compiles only the blocks the patch changed, in both versions.

## Key design choices
- **Skip pages nobody sees.** 89 old `.mdx` files are 308-redirected by `redirects.mjs`. My
  first pass flagged several of them (v3-style `createFunction` calls, a JavaScript object in a
  Python tab), and when I checked the live site those URLs redirected to new pages that were
  already correct. So the scan now reads the redirect pairs (as text, without running their
  code) and skips those files. Lesson: check what's live before reporting.
- **`any` for helpers, never for SDK names.** That keeps the compiler honest about the SDK
  while ignoring code the docs leave to the reader on purpose.
- **Fragments are set aside, not fixed.** `tsc` stops type-checking the whole program if any
  file has a syntax error, so samples with `...` placeholders are removed first (380 of 1,047).

## The six bugs in one line each
- rate-limit (v4 reference): `event.user.email`, but v4 removed `event.user`, so use `event.data`.
- human-in-the-loop: `messages` is inferred as user-only and then gets `role: "tool"` pushed in.
- inngest-errors "Standard errors": `event.itemId` should be `event.data.itemId`, and `step` isn't destructured.
- inngest-errors "Attempt counter": `step` isn't destructured.
- examples/fetch: reads an undefined `response` and passes no argument to a callback that takes one.
- faq: `new Inngest({ fetch })` without the required `id`.

## Five questions an interviewer might ask
1. **Why compile instead of running the samples?** Running needs an Inngest server and real
   services (Slack, OpenAI). Compiling catches API drift (renamed or removed fields) with no
   network, and it's cheap enough to run in CI on every docs change.
2. **How did you avoid false positives?** Three filters: skip redirected pages, skip
   fragments that don't parse, and declare reader-supplied helpers as `any` so the only
   errors left are about the SDK or the sample's own logic. Then I read the reports by hand;
   the README says I didn't read every one of the 148 in full.
3. **Why did `event.user` break?** v4 removed it: the field wasn't saved in the event store,
   so replays saw an empty object. The v3-to-v4 migration guide says to move those fields into
   `event.data`.
4. **What would you do next?** Run `compile_all.py` in their docs CI, failing only on errors in
   SDK-related codes (TS2339 or TS2554 on Inngest types, missing `step`/`event`), and delete the
   redirected `.mdx` files so they can't drift.
5. **How long did it take and what tools?** One working session. I used AI-assisted tooling
   for the scripts and checked each finding against the live page and the compiler output
   myself.
