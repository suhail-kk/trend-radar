# Daily DSA

**One problem. Every day.** A small Python application that generates one original, interview-oriented Python DSA challenge each day with Gemini, saves an append-only JSON archive, and presents it in a responsive static website.

The generator runs locally or in GitHub Actions. The website needs only a browser and static file hosting. There is no database, authentication, backend framework, frontend package installation, or build step.

## Features

- All 27 requested DSA topics rotate, with an approximate 40% Easy / 45% Medium / 15% Hard distribution.
- Each challenge includes typed starter code, explained examples, progressive hints, a full solution, justified complexity, and at least five distinct test inputs.
- Daily IDs, numbering and dates are assigned by Python, using `Asia/Kolkata` for the daily boundary.
- Pydantic, AST, signature, JSON type-shape and duplicate checks run before atomic storage. Invalid results do not replace the archive.
- Three API attempts at most, bounded backoff, no automatic model switching, and no repeated request when today's challenge exists.
- Light/dark themes, search, filters, ten-item archive pages, previous/next navigation, and copy buttons.
- Solved status, actual completion dates, current streak, and theme persist in browser LocalStorage.
- Accessible native controls, responsive layouts, safe text rendering, and visible loading, empty and error states.

## Stack and layout

Python 3.12+, the official `google-genai` SDK, Pydantic 2, JSON, GitHub Actions, and plain HTML/CSS/JavaScript. Python and SDK dependencies are only needed for generation; the frontend has zero package dependencies.

```text
daily-dsa/
├── .github/workflows/
│   ├── daily-challenge.yml
│   └── pages.yml                 # Optional Pages deployment
├── data/
│   ├── challenges.json           # Initially []
│   └── challenges.schema.json    # Storage JSON Schema
├── scripts/
│   ├── generate_challenge.py
│   ├── schema.py                 # Pydantic contract and API schema
│   └── validator.py
├── prompts/challenge_prompt.txt
├── tests/
│   ├── fixtures.py
│   ├── test_validator.py
│   ├── test_generator.py
│   └── check_browser.py          # Optional real Chrome integration checks
├── index.html
├── styles.css
├── app.js
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Local setup and generation

Run these commands **inside the `daily-dsa` directory**:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Use `python3` if that is your Python command. On Windows, activate with `.venv\Scripts\activate`.

Create an API key in [Google AI Studio](https://aistudio.google.com/api-keys), then set environment variables in your shell:

```bash
export GEMINI_API_KEY="your-key-here"
export GEMINI_MODEL="gemini-3.1-flash-lite"
python scripts/generate_challenge.py
```

`GEMINI_MODEL` is optional; empty or unset uses `gemini-3.1-flash-lite`. Only Flash/Flash-Lite model names are accepted. The generator uses the Gemini Developer API, never chooses a fallback model, and does not enable grounding, tools or code execution.

Alternatively, copy `.env.example` to `.env`, fill it in, and explicitly load it before generation. The app does **not** load `.env` automatically; no dotenv package is needed. In a POSIX shell, use:

```bash
set -a
. ./.env
set +a
python scripts/generate_challenge.py
```

Keep the key only in your environment or GitHub Secrets. `.env` is ignored by Git. No credential is required by, or embedded in, the frontend. Provider messages, response bodies, and validation payloads are not printed in error logs.

To validate existing data and check today's availability without contacting Gemini:

```bash
python scripts/generate_challenge.py --check
```

The archive starts empty intentionally. No paid or live API request is made during installation or tests. Your first successful generation creates `dsa-0001`. Running again on the same India calendar date skips the API call, even if a key is no longer configured. Missed days are not backfilled.

## Open the website locally

No dependency installation is required to view existing challenges:

```bash
python -m http.server 8000
```

Open **http://localhost:8000**. To bind only to your own machine, add `--bind 127.0.0.1`. Opening `index.html` via `file://` will not reliably work because the browser fetches `data/challenges.json`.

Refresh after generation to load the updated archive. The newest available challenge appears first, even when a daily run was missed. Its label says “Today's challenge” only when its generation date is today in India. Hints open individually. Solutions and tests remain hidden until **Show solution** is pressed, and reset to hidden when switching challenges. They are already present in the public JSON; this is a study convenience, not access control.

**Mark as solved** records the current completion timestamp, not the challenge's publication date. Multiple completions on one day count as one streak day. A streak stays active if the most recent completion was today or yesterday in the browser's local timezone; an older gap resets it to zero. Marking unsolved removes that completion. Progress is browser-specific and clearing site storage removes it. Unavailable storage falls back to tab-only memory and displays a notice.

The GitHub link automatically resolves the repository on a standard `owner.github.io/repository/` Pages URL. For local hosting or a custom domain, set `repo-link` in `index.html` to your repository URL; its initial value points to GitHub's home page.

## GitHub Actions

1. Create a repository and push this directory as its root, including `data/challenges.json` and `.github/`.
2. Under **Settings → Secrets and variables → Actions → Secrets**, create `GEMINI_API_KEY`.
3. Optionally create the repository **variable** `GEMINI_MODEL` to override the default model.
4. Under **Settings → Actions → General → Workflow permissions**, allow read/write repository contents. Organization policies or branch protections may also need to permit bot commits.
5. Open **Actions → Daily DSA challenge → Run workflow**, select the default branch, and run it once.

The schedule is `30 0 * * *`: **06:00 Asia/Kolkata / 00:30 UTC**, daily. GitHub may delay cron execution; it is not a guaranteed exact-time scheduler. Scheduled workflows run on the default branch; this workflow also restricts manual runs to that branch. Keep workflows enabled and monitor failures.

The job checks out the latest default branch, installs dependencies, runs mocked tests, checks today's archive inside the generator before using credentials, and generates only when needed. A fixed concurrency group serializes runs; a local exclusive lock protects simultaneous local generator processes. A JSON commit is created only when the archive changes, such as `feat(challenge): add daily DSA challenge #001`. Pushes use the built-in `GITHUB_TOKEN`, never a personal token.

On failure, the job fails visibly and preserves the checked-out archive. No empty replacement or placeholder challenge is committed. If a push is rejected by a concurrent human update, the workflow does not force-push or blindly merge archives; rerun it against the latest default branch.

## Optional GitHub Pages

1. Push the project to GitHub and select **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Create the Actions repository variable `ENABLE_PAGES` with the value `true`.
3. Run **Actions → Publish Daily DSA → Run workflow** on the default branch.
4. Open the deployment URL shown by that workflow.

The optional Pages workflow uploads only `index.html`, `styles.css`, `app.js`, and `data/challenges.json`. It also runs after a successful daily generation, so bot commits reach the site even though pushes using `GITHUB_TOKEN` do not trigger ordinary push workflows. It deploys the latest default-branch checkout and is skipped unless `ENABLE_PAGES=true`. No API key is provided to the deployment job. With Pages disabled, collection and local viewing still work.

## Data contract and validation

`data/challenges.json` is an ordered array. Each record contains:

- `id`, `challenge_number`, `date`, `title`, `slug`, `difficulty`, `topic`, `tags`.
- `problem_statement`, `input_format`, `output_format`, `constraints`, `examples`, `hints`, `starter_code`.
- `solution`: `language`, `function_name`, `approach`, `code`, `explanation`, `steps`, time/space complexity and explanations.
- `test_cases`, and `solution_verification: "structural-only; not execution-verified"`.

The storage schema is [data/challenges.schema.json](data/challenges.schema.json). The authoritative Pydantic models and structured API schema are in [scripts/schema.py](scripts/schema.py). The API schema keeps field names and object structure but leaves variable JSON values unconstrained and omits length/pattern bounds to stay within Gemini’s schema complexity limit. The prompt requests at most six nested collection levels; the full Pydantic contract and signature/type checks still run locally. Metadata is excluded from the API schema and assigned locally.

Every example/test uses an `input` object keyed by the function's argument names, and a native JSON `expected_output`. For example, `{"input":{"nums":[1,2],"limit":3},"expected_output":2}`. Do not encode lists/numbers as strings. The public function signature uses typed primitives, `list[T]`, `dict[str,T]`, and optional unions. JSON object keys must be strings. The starter and solution must have identical synchronous function signatures with required named parameters.

Linked lists are arrays of values passed as Python lists. Trees are level-order arrays, with JSON `null` mapping to Python `None` for missing children; the problem must specify how child slots are assigned. Graphs use zero-based adjacency lists or explicitly documented edge lists. Required conversions into internal node objects belong inside the solution; public arguments and returns remain JSON-compatible. Input/output descriptions must document representations, indexing and tie-breaking.

Validation checks required fields, allowed difficulty/topic, minimum examples/test counts, distinct test inputs, consistent expected outputs for repeated inputs, parseable Python AST, compatible signatures, and example/test types against annotations. IDs, dates and sequential archive order are verified. Duplicate detection includes normalized titles/statements, slugs, highly similar statements, and solution AST structure after removing identifier/literal differences. Bounded recent title/topic/problem context is also sent to Gemini, while checks run against the full local archive. Repetitive candidates are retried, never appended without passing validation.

These are **structural checks**, not a correctness proof or a guarantee of semantic originality. They cannot fully verify natural-language constraints, whether an edge case was chosen well, expected answers, algorithm correctness, complexity claims or hidden semantic duplicates. AST similarity can also reject genuinely different tasks with very similar implementations. All solutions are labeled **not execution-verified** in both JSON and the UI. Review before relying on them. No `exec`, `eval`, solution imports or generated-code execution is used; no unsafe “test runner” is included.

Writes use a temporary file in the same directory, flush to disk, and atomic replacement after checking that the archive has not changed. Failed generation, validation, API calls or replacement leave existing challenges intact. Do not manually modify the archive while generating. If a process is force-killed, remove `data/challenges.lock` only after confirming no generator is running, then retry.

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests mock Gemini responses and consume no API quota. They cover valid/invalid JSON, missing fields, duplicate detection, invalid difficulty/topic, syntax/signature/type errors, native JSON values, numbering, India dates, daily idempotency, distribution/rotation, retries/rate limits, locking, credential rejection and preservation on failures. SDK request configuration is checked without a network request.

For optional browser checks with installed Chrome:

```bash
python -m tests.check_browser
```

Set `CHROME_BIN` to your Chrome executable if it is not in the default macOS location or available as `google-chrome`. This uses `websockets`, already included by the SDK, to drive Chrome. Tests serve temporary fixtures and profiles, without modifying your real archive or browser data. They exercise filters, pagination, safe rendering, hidden hints/solutions, navigation, progress, streak dates, theme, reload persistence, mobile layout, and empty/error states. No Node.js or frontend package tooling is used.

## Free-tier limits and troubleshooting

The default `gemini-3.1-flash-lite` is listed with free-tier input/output in [Google's pricing documentation](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite). Availability and quotas depend on your project, region and current provider policy; check your project's limits in AI Studio. Free tier is not an uptime guarantee. A key attached to a billing-enabled project may incur charges: this app cannot enforce the account's billing tier. It never upgrades billing or automatically changes models. Keep billing disabled if free-only usage is required. See the [SDK](https://googleapis.github.io/python-genai/) and [structured output documentation](https://ai.google.dev/gemini-api/docs/structured-output) for API details.

| Symptom | What to check |
| --- | --- |
| Missing API key | Export `GEMINI_API_KEY` in the same shell, or configure the Actions secret. `.env` is not automatically loaded. |
| HTTP 400 / model unavailable | Confirm your configured Flash model supports structured outputs and is available to your key; set `GEMINI_MODEL` explicitly. No fallback is attempted. |
| HTTP 401/403 | Check API key validity, project access and regional restrictions. |
| HTTP 429 | The generator waits 15 then 30 seconds, then fails without changing data. Check quota and rerun later; it will not switch to paid service. |
| Invalid model response | At most three attempts are made. Check model capability and schema/prompt; existing JSON is preserved. |
| JSON archive invalid | Run `--check`, fix or restore the file from Git, then retry. Do not replace valid history with an empty array. |
| No challenges in the website | The initial archive is intentionally empty; generate the first challenge with your key. |
| Website fetch error | Use HTTP hosting, verify `data/challenges.json` is valid, and inspect the request in browser developer tools. |
| Changes not visible on Pages | Enable `ENABLE_PAGES=true`, select the Actions Pages source, and inspect the Publish workflow. |
| Progress disappeared | LocalStorage belongs to the browser and site origin; changing port, host or browser uses different storage. |
| Port 8000 is busy | Run `python -m http.server 8001` and visit localhost:8001. |

The project is ready for a configured API key and repository. Live generation, GitHub commits and public deployment require your account configuration; mocks do not verify live model output quality or service availability.
