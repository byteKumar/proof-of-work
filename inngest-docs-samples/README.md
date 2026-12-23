# Inngest docs: six TypeScript samples that don't compile against inngest 4.28.1, with a patch

I was reading Inngest's `step.fetch()` example and noticed the parallel-requests sample
reads a variable called `response` that the sample never defines. That made me wonder how
many other samples had drifted from the v4 SDK, so I type-checked every TypeScript sample on
the live docs pages. Six samples on five pages fail for reasons that come from the sample
itself, and `fix.patch` fixes all six. Each fixed sample compiles with zero errors.

Not affiliated with Inngest. I only read public pages and the public
[inngest/website](https://github.com/inngest/website) repository. Nothing here uses an
account or an API key.

![The parallel step.fetch() sample on the live page](evidence/fetch-example-live.png)

## What is broken

All errors are from `tsc` 5.9.3 against `inngest@4.28.1` (the current npm release), docs
at commit `607ee2d` of `inngest/website`. Each one was checked on the live page on Dec 23 2026.

| Page (live URL) | Sample | tsc error before | After the patch |
|---|---|---|---|
| [/docs/reference/typescript/v4/functions/rate-limit](https://www.inngest.com/docs/reference/typescript/v4/functions/rate-limit) | "Send at most one email for multiple alerts" reads `event.user.email`, which v4 removed (the v3-to-v4 guide moves it into `event.data`). The `key` example in the options table uses `event.user.email` too. | TS2339: Property 'user' does not exist | 0 errors |
| [/docs/durable-execution/durable-agents/human-in-the-loop](https://www.inngest.com/docs/durable-execution/durable-agents/human-in-the-loop) | "Add approval gates inside a tool loop": `messages` is inferred as `{ role: "user" }[]`, then the loop pushes `role: "tool"` | TS2322: Type '"tool"' is not assignable to type '"user"' (x2) | 0 errors |
| [/docs/features/inngest-functions/error-retries/inngest-errors](https://www.inngest.com/docs/features/inngest-functions/error-retries/inngest-errors) | "Standard errors": reads `event.itemId` instead of `event.data.itemId`, and calls `step.run` without taking `step` from the handler | TS2339: Property 'itemId' does not exist (x2), TS2304: Cannot find name 'step' | 0 errors |
| same page | "Attempt counter": handler takes `{ attempt }` and then calls `step.run` | TS2304: Cannot find name 'step' | 0 errors |
| [/docs/examples/fetch](https://www.inngest.com/docs/examples/fetch) | "Parallelize HTTP requests": the step callback takes a `file` argument nobody passes, and reads `response`, which doesn't exist (the array is `responses`) | TS2554: Expected 3 arguments, but got 2 | 0 errors |
| [/docs/faq](https://www.inngest.com/docs/faq) | The `fetch` rebinding answer creates `new Inngest({ fetch })` without the required `id` | TS2345: Argument ... is not assignable | 0 errors |

Exact compiler output for every sample, before and after, is in
[`tests/ts/ts_results.json`](tests/ts/ts_results.json).

## The fix

[`fix.patch`](fix.patch) applies to `inngest/website` at `607ee2d` with `patch -p1` (or
`git apply` from the repository root). It changes 5 `.mdx` files and touches only the code
inside the six samples, plus the one `event.user.email` in the rate-limit options table:

- rate-limit: the example payload now carries `user_email` inside `data`, and the sample sends to `event.data.user_email`; the `key` example uses `event.data.email`
- human-in-the-loop: `messages` is declared as `{ role: "user" | "tool"; content: string }[]`
- inngest-errors: `event.data.itemId`, and `step` is taken from the handler arguments in both samples
- fetch: the step reads every response, `responses.map((response) => response.json())`, and no longer takes an argument
- faq: `id: "my-app"` added

## Check it yourself

Needs Node 22 and Python 3.10+.

```sh
git clone https://github.com/byteKumar/proof-of-work && cd proof-of-work/inngest-docs-samples
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
check/download.sh                      # the 5 pages at 607ee2d, from raw.githubusercontent.com, 1 request a second
tests/make_fixed.sh                    # copy them and apply fix.patch
(cd tests/ts && npm install && python3 check_ts.py)
```

The last command prints `6 of 6 changed TypeScript blocks: fail before, compile after`.

To repeat the whole-docs pass (about 500 MB download, since the repository archive
includes the site's media):

```sh
check/download_all_docs.sh
python check/scan.py --all
(cd tests/ts && python3 compile_all.py --all)
```

## How the whole-docs pass works

The docs repository has 456 `.mdx` pages under `pages/docs`. 89 of them are old pages that
`redirects.mjs` now sends to new URLs, so no reader sees them; those are skipped, along
with the v3 reference and the migration guides, which show old APIs on purpose. The
remaining live pages hold 1,047 inline TypeScript samples and 73 inline Python samples, on
233 pages
([`check/results.json`](check/results.json)).

- **Python**: every `inngest` import, attribute and keyword argument in the 73 samples
  resolves against `inngest==0.5.21`. No problems found.
- **TypeScript**: [`tests/ts/compile_all.py`](tests/ts/compile_all.py) compiles each sample as
  its own module against `inngest@4.28.1`. Helper names a sample leaves to the reader
  (`callLLM`, `db`, ...) are declared `any`, but names the SDK hands the function (`step`,
  `event`, `attempt`) never are. 380 samples are fragments that don't parse on their own
  (`...` placeholders, JSX), 519 compile with no errors, and 148 report errors
  ([`tests/ts/compile_all_results.json`](tests/ts/compile_all_results.json)). I went through
  the reports, the SDK-related error codes first. Most come from context a snippet leaves out:
  types and middleware defined in an earlier block, framework types, or names a page sets up
  in prose. The six above are the ones I confirmed where the sample itself is wrong; I did not
  read every one of the 148 line by line, so there may be more.

## Also noticed, not fixed here

- Pages that `redirects.mjs` sends elsewhere still exist as `.mdx` files, and several no
  longer match the SDK. Examples: `ai-patterns/human-in-the-loop.mdx` still uses the v3
  `createFunction(options, trigger, handler)` form, and `guides/handling-idempotency.mdx`
  has a JavaScript object inside its Python tab. Readers never land on them, but the
  `!snippet` search, agents reading the repository, and `docs-markdown` lookups that bypass
  `resolveDocsPath` could still pick them up. Deleting them may be simpler than fixing them.
- `/docs/durable-execution/primitives/metadata` and `step-subscribe` document `step.metadata()`
  and `step.subscribe()`, which are not in `inngest@4.28.1`'s types. That may be intended
  (a newer release), so I left them alone.

## Method

Read-only. The five pages and `redirects.mjs` were read from the public repository through
raw.githubusercontent.com and one repository archive download. The live pages were each
fetched once to confirm the samples are still there, plus one screenshot. No forms, no
login, no API keys, nothing sent to Inngest's servers or the dev server, no security testing.

## Limits

- `tsc` shows the sample's types are right, not that it behaves correctly at runtime. None
  of the samples were run against an Inngest server.
- "Six" is my judgment of which compiler reports come from the sample itself, not a number
  the script produces, and I did not read all 148 reports in full.

## About

Chaman Kumar, MS Computer Science at Northeastern (December 2026). Before this I was an SDE
intern on Amazon Redshift and a software engineering co-op at Hydrow (Node.js, NestJS,
TypeScript, Jest). [GitHub](https://github.com/byteKumar) · [LinkedIn](https://www.linkedin.com/in/chamankumar5)

Built by Chaman Kumar with AI-assisted tooling.
