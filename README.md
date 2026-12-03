![DeepSeek Team banner](https://raw.githubusercontent.com/kirill31337/deepseek-team/main/assets/deepseek-team-banner-4b37ec05.jpg)

# DeepSeek Team

**English** | [Русский](https://github.com/kirill31337/deepseek-team/blob/main/README.ru.md)

[![PyPI version](https://img.shields.io/pypi/v/deepseek-team?cacheSeconds=300)](https://pypi.org/project/deepseek-team/) [![Tests on main](https://img.shields.io/github/actions/workflow/status/kirill31337/deepseek-team/test.yml?branch=main&label=tests)](https://github.com/kirill31337/deepseek-team/actions/workflows/test.yml) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](#prerequisites) [![Linux](https://img.shields.io/badge/platform-Linux-lightgrey)](#prerequisites) [![MIT license](https://img.shields.io/badge/license-MIT-green)](https://github.com/kirill31337/deepseek-team/blob/main/LICENSE)

**DeepSeek Flash subagents inside your Codex, Claude Code or Qwen (DSH) session.**

Delegate implementation, tests and documentation from your existing Codex, Claude Code or Qwen (DeepSeek Harness) session. The coordinator plans bounded assignments, reviews worker changes and checks, and integrates accepted results.

The coordinator assesses worker quality separately from problems in the brief, context or environment. A private lessons journal helps improve later assignments.

```bash
pipx install deepseek-team
```

Requires Linux, Python 3.11+ and [pipx](https://pipx.pypa.io/latest/how-to/install-pipx.html). Then [set up your API key, hooks and project](#quick-start).

[Install](#install) · [Quick start](#quick-start) · [How delegation works](#how-routing-works) · [Docs](#further-reading) · [PyPI](https://pypi.org/project/deepseek-team/)

![Workflow diagram: a user request, the Codex or Claude coordinator, DeepSeek Flash workers, then review and integration](https://raw.githubusercontent.com/kirill31337/deepseek-team/main/assets/deepseek-team-demo.gif?v=fc55527882e4)

*Workflow illustration with `full-access` enabled.*

This README follows the `main` branch. Install the latest released package from [PyPI](https://pypi.org/project/deepseek-team/) and see [Releases](https://github.com/kirill31337/deepseek-team/releases/latest) for version notes. It installs the single `deepseek-team` executable.

Workers use the `deepseek-flash` model and a separate **DeepSeek API key**. By default the coordinator chooses the reasoning effort (`low`, `high` or `max`) for each assignment; you can also save a fixed level. `low` suits bounded or mechanical work, `high` is the normal case, and `max` covers difficult debugging, cross-file reasoning and adversarial review. If no level is selected, the worker runs with `high`. The legacy value `medium` is still accepted as an alias of `high`, so old settings and commands keep working. See the DeepSeek [thinking mode guide](https://api-docs.deepseek.com/guides/thinking_mode/) when reasoning depth matters.

Fresh installations use **read-only** access: workers inspect the project and report their findings. To let them change files inside isolated development copies, explicitly enable `full-access`.

## Prerequisites

- **Linux.** Native Windows and macOS are not supported.
- **Python 3.11 or newer** and **Git** on `PATH`.
- **Codex CLI and/or Claude Code CLI** on `PATH`, normally configured. Install whichever coordinator you intend to use; `both` covers both. For the **Qwen (DSH)** coordinator, a DeepSeek Harness installation with an existing profile (`$DSH_HOME/profiles`, default `~/.dsh`) is enough: its workers use the package-native DeepSeek loop, so no Codex/Claude CLI is required; see the [DSH guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/DSH.md). `all` prepares all three coordinators.
- **Bubblewrap** (`bwrap`) and a working Linux OS sandbox. Every worker needs it before any credential is read, and it cannot be turned off.

On Ubuntu, `setup --with-sandbox` can install the required system components (see below). On other distributions, install Bubblewrap and any AppArmor prerequisites with your own package manager first, then check `deepseek-team sandbox status`.

## Install

The package is published on [PyPI](https://pypi.org/project/deepseek-team/), so install the released package by name. [pipx](https://pipx.pypa.io/latest/how-to/install-pipx.html) keeps the CLI in its own environment and is the recommended route:

```bash
sudo apt-get install pipx      # Ubuntu, once
pipx ensurepath
# Open a new terminal so PATH is refreshed.
pipx install deepseek-team
```

Compact alternatives, if you already prefer another manager:

```bash
# uv
uv tool install deepseek-team

# pip inside a virtual environment only
python3 -m venv ~/venvs/deepseek-team
. ~/venvs/deepseek-team/bin/activate
python -m pip install deepseek-team
```

To install from a local checkout instead:

```bash
git clone https://github.com/kirill31337/deepseek-team.git
cd deepseek-team
pipx install .
```

## Quick start

`setup` prepares your user-level integration. `init` then attaches the Git project where you want to use delegation.

```bash
# 1. Prepare the user-level integration for Codex. --no-key defers the credential.
deepseek-team setup --runtime codex --no-key

# 2. Store the DeepSeek API key. The prompt is hidden; the key is never echoed.
deepseek-team auth set

# 3. Attach a project so its coordinator reads the delegation instructions.
cd /path/to/project
deepseek-team init --coordinator codex .

# 4. Optional: allow implementation inside an isolated development copy.
deepseek-team config set --project --access full-access

# 5. Confirm local readiness. This stays offline: no key is read and no request is sent.
deepseek-team doctor --runtime codex --offline
```

A few notes:

- `--no-key` deliberately defers authentication so `setup` never prompts for or reads a secret. Store the key separately with `deepseek-team auth set`, or omit `--no-key` on a terminal when you are ready.
- Fresh access defaults are **read-only**. Step 4 lets Auto delegate implementation by explicitly granting write access. Full-access means a private, owned development copy, not the host system. When `setup` finishes it explains this and prints the opt-in command; the notice changes nothing by itself.
- On Ubuntu, the very first setup may need to install the sandbox package and a named AppArmor profile. Use `deepseek-team setup --runtime codex --with-sandbox --no-key` for that explicit, administrator-authorized step. Ordinary setup never invokes `sudo`; on other distributions install the system prerequisites yourself.
- For Claude Code, substitute `claude` for `codex` in `--runtime` and `--coordinator`, or pass `both` to prepare both coordinators. For Qwen inside the DeepSeek Harness, use `qwen` (or `all` for every coordinator); the DSH bridge plugin and the shared `AGENTS.md` block are described in the [DSH guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/DSH.md).
- Codex owns native hook trust: review and trust the installed hook once with `/hooks`. In Claude Code, start a fresh session and check `/hooks` there. The package cannot trust hooks for you, and after an update you should restart the session so refreshed guidance loads. For Qwen (DSH), reload the DSH profile or restart DSH so the bridge plugin loads, then start a new session.
- Attached projects keep their own managed blocks: on each session start and prompt, an explicitly attached project checks and, when stale, updates both existing `AGENTS.md` and `CLAUDE.md` blocks from the current packaged template and effective settings. Unattached projects are never created, scanned or registered.
- Starting with 0.8.12, when you launch Codex or Claude Code from a common parent directory, select one explicitly attached repository with `DEEPSEEK_TEAM_PROJECT_ROOT=/absolute/repo/root`. This selects the DeepSeek hook context only: it does not make Codex or Claude Code discover child or native instructions automatically. Keep using the real project directory for tool and worker commands, and pass `--path` to coordination commands. An attached, enabled target without a bound selection keeps showing selection guidance, a workdir in a different repository cannot reuse another plan, and an ambiguous working-directory change stays unscoped. The variable never attaches a project, widens access or changes the mandatory OS sandbox.
- `setup` refreshes only managed blocks that already exist in the nearest ancestor Git repository. Unrelated ancestor Git metadata without an owned block is ignored, while a real corrupt-control error in an owned block is still reported.
- A runtime can opt into a shorter **linked** bootstrap by placing the standalone
  `guidance:linked` marker on its own line **inside** its existing managed block, using the
  same comment prefix as that block's `managed-block:start` marker. Place it after the
  existing `original:...` metadata line; keep the first two block lines unchanged. A marker outside the
  owned block - in your own text or a fenced example - has no effect. The package then
  regenerates a compact (under 4 KB) block that mandates reading the human-maintained
  `docs/agents/delegation.md` at the repository root and points at the live
  `deepseek-team status` and `config show --effective --instructions --runtime codex|claude|qwen`
  commands instead of embedding an effective-profile snapshot.
- Before enabling linked mode in a project, upgrade to 0.8.8 or newer and create a nonempty,
  regular, UTF-8 `docs/agents/delegation.md` at the repository root that holds the actual
  required delegation protocol - not an empty stub - and keep it under version control. The
  package validates that guide but never generates or updates its content, so the guide stays
  a human-maintained responsibility across later upgrades. Activating the mode with a missing,
  empty, non-UTF-8, symlinked or escaping guide fails and leaves the owned files unchanged.
- Run `init` to intentionally regenerate that project's block. The marker then survives
  `init`, config refresh and automatic session refresh, so the mode persists until you delete
  it, and `detach` works in both modes. Projects without the marker keep the default full mode.
  The exact marker is shown in the [0.8.8 release notes](https://github.com/kirill31337/deepseek-team/blob/main/docs/releases/0.8.8.md).

## Private worker storage

Worker copies and lock files normally live under `~/.local/state/codex-deepseek`.
In 0.8.10, `setup`, the session/prompt bootstrap and `doctor --offline` check this
storage before model execution, including coordinated **read-only** work. Missing
state and `workspaces` directories are created with mode `700`, and a temporary
local allocation probe is removed afterwards. No provider key is read by this check.

The directories must belong to the current user and have mode `700`. Symbolic
links, including a `workspaces` link to an otherwise private directory, are
rejected with a specific diagnostic. Existing entries are never chmodded,
deleted, adopted or relocated to repair this error.

Starting with 0.8.11, no environment variable is required. When the default root
is unusable (for example, its `workspaces` child is a symbolic link), setup,
offline doctor and the next enabled project bootstrap can select a new private
directory under your home and save the choice in
`~/.config/deepseek-team/storage/selection.json` (`XDG_CONFIG_HOME` is respected).
All commands and coordinator stores then use that saved root across sessions
and package upgrades. A healthy default needs no replacement.

Automatic recovery holds the old allocator lock while checking all live slots
and FIFO tickets and saving the selection. Active workers or waiters prevent a
switch; retry after they finish. A linked, foreign-owned or inaccessible old
root cannot prove inactivity and remains an explicit diagnostic. Old copies,
links, permissions, ledgers and ticket files are preserved. Old task IDs,
routing history and lessons are not migrated; bootstrap opens new work in the
selected root. A broken saved selection is reported, never silently replaced.

For automatic preparation without variables:

```bash
deepseek-team setup --runtime codex --no-key
deepseek-team doctor --runtime codex --offline
```

For `worker`, `workspace` commands and `doctor`, an explicit `--state-dir` has
priority over the optional `DEEPSEEK_TEAM_STATE_DIR`, then the saved automatic
selection, then the historical default. Explicit overrides are never changed by
automatic recovery. A command override changes only that command's worker storage, not the
coordination ledger. Use one storage root for concurrent workers. Changing
`DEEPSEEK_TEAM_STATE_DIR` does **not** migrate old task IDs, copies, routing history
or lessons: preserve the old root and register new coordination work in the new
root. Package installation alone does not run setup or relocate data.

## Workspace lifecycle and cleanup

One logical job (`job_id`) owns one stable workspace through preparation, failed
processes, checks and API errors, review gaps without a PID, `needs-rework`, explicit
resume and linked corrections. Every execution run has a distinct `attempt_id`.
Implementation never retries automatically. A successful process only means the
result is **awaiting review**: the coordinator integrates the accepted changes and
verifies them before final acceptance.

Final acceptance explicitly closes the job lease and immediately removes the
workspace checkout, its `.git`, `.deepseek-tools` and owned temporary environments.
Rejecting, cancelling or abandoning a job finalizes it the same way. Compact job,
attempt, check, exit and `work_inode` history, the final binary and untracked
`changes.patch`, diagnostics, provenance and lessons are preserved; no checkout or
runtime tree is archived, and there is no TTL backlog. The parent feature may
continue after a job is finalized.

Repeated `coordination use` feedback remains available. `--disposition needs-rework`
keeps the copy, while adding `--final` makes that accepted or rejected disposition
finalize the job. Finalization can also be requested explicitly:

```bash
deepseek-team coordination finalize --task TASK_ID --assignment ASSIGNMENT_ID \
  --evidence "reviewed and integrated" [--cancel]
deepseek-team workspace finalize WORKSPACE_ID
deepseek-team workspace cancel WORKSPACE_ID
deepseek-team workspace recover WORKSPACE_ID
deepseek-team workspace resume WORKSPACE_ID
deepseek-team workspace list
deepseek-team workspace history WORKSPACE_ID
```

`workspace recover` and `workspace resume` repair ownership/state only and never
start a model run. A failed attempt continues explicitly with
`worker --workspace WORKSPACE_ID --resume-after-failure` in the same workspace
inode. A succeeded result that needs a substantive correction gets
`needs-rework` first, then a newly planned linked assignment using the same
still-unfinalized `--workspace WORKSPACE_ID`.

An assignment that has not started can be cancelled without creating a workspace or
running a model:

```bash
deepseek-team coordination cancel --path PROJECT --task TASK_ID \
  --assignment ASSIGNMENT_ID --evidence TEXT
```

The command accepts only a planned assignment with no workspace, job, attempt or start
marker, and no prepared or worker changes. An active launch or queue ticket refuses with
code `75`; stop that pending process first.
History records a cancellation before start, releases pending scope, makes no fictional
execution, check, cost or quality record, and repeating it is idempotent. `base_head`
remains immutable. After assignments are finished or cancelled, their outcomes recorded
and the task completed, the next `UserPromptSubmit` opens a new task at the current
`HEAD`; do not rebase an existing task or create its task ID by hand.

Ordinary cancellation, finalization and GC first attempt the existing safe result
capture. If capture fails, the copy and any unknown state remain preserved. Discard
requires real user authorization to lose this copy's work; the coordinator never infers
it or adds `--discard-result` automatically:

```bash
deepseek-team workspace cancel WORKSPACE_ID --discard-result --reason TEXT
deepseek-team coordination finalize --path PROJECT --task TASK_ID \
  --assignment ASSIGNMENT_ID --cancel --discard-result --evidence TEXT
```

Discard is valid only for cancellation, never acceptance. It requires a non-empty reason
or evidence, still performs ownership, inode, mount, symlink and liveness checks, and is
available only for the named capture failures `git_integrity_mismatch`,
`capture_too_large`, `capture_unavailable` and `capture_failed`. Unknown capture faults
preserve the copy for inspection. A capture that succeeds keeps result schema 1 even if
the flag was supplied.

An uncaptured result uses result schema 2 with `capture.status="discarded"`,
`capture.reason_code` and `patch=null`; it never satisfies acceptance or integration. An
existing `changes.patch` is not overwritten and is listed under `historical_artifacts`
with its `file`, `bytes`, `sha256`, `attempt_id` and `provenance`. Provenance is
`verified_attempt` only when durable history links those bytes to that attempt; otherwise
it is `legacy_unattributed` with no attempt ID. The file's name or a fresh hash never
makes it the current patch. Existing checks, diagnostics and history stay at their paths;
arbitrary files are not treated as evidence. Current status, history, completion,
finalization and GC read schemas 1 and 2; an unknown schema is refused safely, and a
0.10.5 binary does not support schema 2, so downgrading is not a recovery route. Once a discard
request is durable, a crash during cleanup resumes cleanup from `job_finalization_request`
without another model run or capture.

Plan validation reports all independent structural and enum errors before any partial
routing or ledger write, leaves text on `stderr`, exits `64`, and names the deliverable
and changed fields without dumping values. Malformed TOML, unreadable, symlink, hardlink,
directory or special settings files fail with a controlled exit `78` before the provider;
a missing settings file keeps the normal fallback.

`gc --dry-run` is the default and explains every keep or delete decision with
measured allocated bytes and inodes. `gc --apply` performs only the reported safe
deletions:

```bash
deepseek-team gc [--dry-run | --apply] [--state-dir PATH] [--all-roots] [--json]
```

GC protects workspaces during creation, preparation, start, import, review and
verification, together with live leases and locks. Historical task status is not a
lease. After an upgrade, `setup` and `init` use the same provider-free collector on
known owned roots while preserving user guides and delegation configuration.
Unsafe or uncertain cleanup is reported and kept; deletion is never guessed from
mtime alone.

## What gets delegated

Auto delegation admits suitable work immediately; it does not wait for prior history to accumulate. A task is a good candidate when it is:

- small or medium, with low or medium risk;
- localized to a known or partially known place, with local or component-level coupling;
- clear about acceptance, with a way to check the result.

Implementation needs an executable check - tests, a build or a reproducer. Review, research and documentation tasks may use manual acceptance criteria instead. Unknown costs never block eligible work, and missing or uncertain quality history never blocks an eligible task. Measured economics that do not justify delegation, or a sufficiently supported poor local quality history for a task class, can keep the task with the coordinator; as that evidence ages out, admission resumes.

Every delegated subtask - even a small read-only search or review - is planned and routed before another agent is assigned; in Auto a resolved worker decision means DeepSeek. The coordinator's own native subagents are an explicit exception that needs a recorded reason and either a native capability a DeepSeek worker cannot reach or an explicit user request.

The coordinator also treats an unknown task attribute as unknown: it registers a bounded diagnostic instead of claiming a safe implementation, and it batches independent, eligible scopes into one plan before duplicating that work.

## How routing works

The coordinator classifies each task before execution. Routing, quality estimates and review use that recorded context:

- **Classifier - the coordinator, before execution.** The coordinator records what the task is on a structured *feature card*: kind, domain, operation, localization, coupling, risk, scope size, clarity and verification. Unspecified attributes stay `unknown` instead of being guessed, and protected work - architecture, security, integration, final verification, secret signing and production - stays with the coordinator.
- **Admission and router.** Admission checks the task criteria, access, cooldown, measured economics and learned local quality, then the router chooses worker or coordinator within those rules. Auto admits eligible bounded work immediately, and access is never widened automatically.
- **Estimator.** Comparable recorded cases produce a rubric-based quality estimate with an uncertainty interval. It is a descriptive estimate from real cases, not a calibrated probability of success on your code, and it never predicts a universal delegation percentage.
- **Reviewer and feedback.** After checking the real diff and the declared checks, the coordinator records the observed outcome and, separately, the worker's *graded quality*: `met`, `minor_gaps`, `major_gaps`, `unusable` or neutral `unassessable`, attributed to the worker, shared, coordinator, environment or unknown. A brief, context or requirements gap does not lower worker quality on its own, and only worker/shared `major_gaps` or `unusable` count toward a failure pause.

Recorded outcomes - clean successes included - go into a private, per-project, append-only **lessons journal** kept outside Git. The coordinator reviews it when due (10 distinct newly reviewed or updated cases, or 3 distinct rework cases with the same task kind and a known cause) and may apply bounded, versioned, advisory rules that improve later briefs; a review may also explicitly change nothing. There is no model training and no background model call, and public benchmark evidence is used only when it is explicitly imported - public results are never scraped or bundled automatically.

Inspect the local state without changing it:

```bash
deepseek-team routing schema --json                 # feature-card values, requirements and defaults
deepseek-team routing status --path PROJECT --json
deepseek-team routing stats --path PROJECT           # quality by category; --json for full counts
deepseek-team lessons status --path PROJECT --json
deepseek-team lessons review --path PROJECT --json  # review bundle only; nothing is applied
```

`routing schema --json` prints the machine-readable feature-card contract to use when planning. Auto requires the structured semantic feature card to be registered before execution; unspecified attributes stay `unknown` rather than being invented. `routing stats` groups the coordinator's recorded worker outcomes by task category and is read-only; `lessons review --json` only prints the review bundle for the coordinator to act on. The [routing guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/ROUTING.md) and the [delegation lessons guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/DELEGATION_LESSONS.md) cover the full evidence rules and payloads.

Access is independent of effort and history:

- **Read-only** (fresh default): workers inspect and report, and cannot modify the project.
- **Full-access** (explicit): workers implement, run local checks and write documentation inside an isolated copy owned by the job.

Workers never commit, push, publish, deploy, touch production services or spawn further agents. Those remain coordinator actions.

## Waiting for an accepted deliverable

To plan an API contract, a client, and compatibility tests together, give both consumers
the following dependency:

```json
{"dependencies": [{"kind": "deliverable", "value": "api-contract"}]}
```

The id refers to a deliverable in the same task and may appear later in the plan.
Planning rejects unknown ids, self-references and cycles. A coordinator or native-agent
result needs a current `accepted` outcome. A worker result needs an explicit
`incorporated` or `reproduced` review.

A worker launch waiting for acceptance exits with code `75`. Admission rechecks
after a queue wait. Run `deepseek-team coordination status --task TASK_ID` to see
which result is pending or stale. With `--json`, the top-level `blocked_by` map
lists the prerequisite id and reason for each blocked consumer. Retry the launch
once the prerequisite has current acceptance.

The dependency controls launch order. Each assignment keeps its own scope and access.
To supply an accepted file to a worker, use the committed task base or explicitly
import the file into its workspace with `workspace import`.

## Asking for help in a session

Once setup and attachment are done, you do not run workers by hand. Ask in your normal coordinator session, in plain language:

> Implement the new cache layer under `src/cache/`. Delegate the independent implementation and its tests to DeepSeek workers, run the test suite inside the worker copies, and integrate only what you have verified. Keep the public API stable and show me the final diff before you commit.

The coordinator splits that into bounded assignments, runs them through the worker queue and reports the accepted work.

Final-summary guidance ships with the package for Codex, Claude Code and Qwen (DSH). While DeepSeek Team is enabled, summaries of performed work include short bullets separating the coordinator's personal work from accepted DeepSeek results, including any rework or failed attempts, and then an approximate coordinator/DeepSeek split in whole-number percentages labelled **“subjective estimate, not measured.”** The split reflects accepted scope and complexity with review and rework; it is never derived from call, task, file, line, token or time counts and is not router feedback. Session start injects the current policy for every coordinator runtime; when a block refresh changes or fails, the next prompt supplies fresh guidance so a stale loaded block does not linger. Updating the package refreshes hook guidance, each attached project refreshes its own blocks at the next session or prompt, and `setup` refreshes the blocks in its current repository. Run `init` only to attach a project for the first time or to deliberately repair its blocks.

## Current defaults

| Setting | Current default | Notes |
| --- | --- | --- |
| Delegation | `auto` | Chooses the executor per task; no fixed quota. |
| Access | `auto` -> read-only in Auto | Full-access enables isolated implementation. |
| Model | `deepseek-flash` | Fixed for all workers. |
| Effort | `auto` | Coordinator picks `low`/`high`/`max` per assignment; `medium` is a legacy alias of `high`. |
| Workers | `8` | Configurable 1-64; further jobs queue FIFO. |
| Total timeout | unlimited | An explicit timeout also includes queue time. |

Inspect or change the settings per project:

```bash
deepseek-team config show --effective
deepseek-team config set --project --max-workers 8
deepseek-team on      # enable delegation for this project
deepseek-team off     # disable it without deleting settings
deepseek-team status  # show the saved and effective state
```

The optional manual **25/50/75** profiles are target distributions, not measured quotas. Saved manual profiles retain priority over Auto, while recorded outcomes continue to inform learning. With `access=auto`, profile 25 uses read-only and profiles 50/75 use full-access. An explicitly saved `read-only` setting always takes priority. See the [routing guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/ROUTING.md) for how admission, evidence and feedback work.

The package ships the delegation rules and the managed blocks. Each project keeps its own access, manual profile, `effort`, `max_workers` and `off` state, and its private lessons journal stays local, so an upgrade refreshes the shipped rules but never changes those saved choices, exports full-access settings or learned rules, or promises an identical delegation split.

## Isolation

<a id="workspace-and-branch-hygiene"></a>

Workers require the Linux OS sandbox with Bubblewrap. Full-access work runs in an owned development copy with restricted filesystem and network access. Read-only and full-access workers have different filesystem, credential and network limits. A worker copy remains outside the project until its job is explicitly finalized; finalization removes that checkout and its owned temporary environments while preserving the compact evidence described above. The coordinator retains architecture, security decisions, final verification and integration. See [Hardening](https://github.com/kirill31337/deepseek-team/blob/main/docs/HARDENING.md) for the exact rules.

<a id="preflight-and-recovery"></a>

Before allocating a copy, the coordinator can run an optional read-only preflight over the committed source: `deepseek-team workspace check --json` reads only committed `HEAD` names and modes, calls no model, creates no copy, and exits `0` when eligible or `78` when blocked. A failed or interrupted job keeps its copy for inspection with `deepseek-team workspace show WORKSPACE_ID`; continuation stays explicit, and cleanup follows the lifecycle and guarded GC rules above. See [Hardening](https://github.com/kirill31337/deepseek-team/blob/main/docs/HARDENING.md) for the full preflight and recovery rules.

## Preparing a toolchain and re-verifying

Workers see only their owned copy, the runtime prefixes they need and a temporary HOME inside a sparse namespace - never the host root, your HOME or installed SDKs. A launcher that works in your shell can therefore fail inside the worker namespace when a sibling target is missing. Preparation copies an explicitly selected toolchain into the owned copy so it is genuinely visible there, and the declared smoke probes decide readiness before the provider key is read.

```bash
# Declarative preparation: copy a JDK read-only and declare a smoke probe.
deepseek-team workspace prepare WORKSPACE_ID \
  --tool JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
  --env 'JAVA_HOME={workspace}/.deepseek-tools/JAVA_HOME' \
  --env 'PATH={workspace}/.deepseek-tools/JAVA_HOME/bin' \
  --probe 'java -version' \
  --save-project

# Re-run the declared checks without spending another model call.
deepseek-team workspace verify WORKSPACE_ID --check 'java -version' --timeout 120
```

- `--tool NAME=HOST_DIR` copies a selected software directory into `.deepseek-tools/NAME`, bound read-only inside the namespace. `--copy SOURCE=REL_DEST` copies explicit non-secret files or caches; caches stay writable in the copy. `--env NAME=VALUE` accepts only `JAVA_HOME`, `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `GRADLE_USER_HOME`, `M2_HOME`, `KOTLIN_HOME` and `PATH`, each rooted in the workspace with the literal `{workspace}` placeholder.
- `--cache-dir REL_DIR` declares a repeatable writable cache root inside the copy and writes an exact anchored exclusion. An environment variable alone does not exclude files. The root cannot be the project root, `.git`, `.deepseek-tools`, a credential-like path or contain tracked files; declare it before execution and do not expand the set afterwards. Cache contents stay out of the result patch but still count as check and preparation inputs, so large or unknown inputs can prevent reuse.
- `--probe COMMAND` runs only inside the worker namespace, before any model key; a failed probe stops the job. `--save-project` records a private recipe that replays these declarations into a later copy and never executes or replays host commands. The legacy `workspace prepare ID -- COMMAND ARG ...` form is unchanged and still runs on the coordinator host.
- `--save-project --cache-max-bytes BYTES --cache-max-inodes COUNT` sets the aggregate shared-cache ceiling for the save operation (defaults `2147483648`/`200000`, positive decimal values only). Limits are not persisted in the recipe; replay reads cached entries without reapplying the old limit.
- `worker --check-timeout SECONDS` sets one limit for each managed check. It accepts finite fractional values with `0 < SECONDS <= 86400` and defaults to `1800` (30 minutes) for a new job; zero, negative, NaN and infinity are rejected before a slot, copy or credential. The same value applies to baseline and post checks, clamped by the remaining total deadline. `worker --timeout` remains the total deadline including queue time. The used value is recorded in attempt and reuse evidence; resume inherits the last started attempt, while an explicit override starts a new attempt and invalidates reuse. Readiness and security probes keep their own limits.
- `workspace verify ID [--check COMMAND] [--timeout SECONDS] [--json]` rebuilds the prepared environment, reruns the declared or supplied checks and appends evidence. It never loads the provider key, starts a relay or starts a model, and it preserves the original worker result. Output is capped at 65,536 bytes per stream, redacted, and kept owner-only under the workspace's private `diagnostics/` directory.
- Checks are captured as a baseline before the model runs, so an already-red suite does not block a bugfix assignment. A failed project check stays neutral `unknown` until the coordinator reviews the actual diff and evidence.

Saved recipes refer to a finite immutable content cache rather than one execution
tree. Every saved tool and copy is snapshotted from its prepared destination; the
recipe cannot fall back to a mutable host copy. Each active workspace still
materializes its declared tools independently inside the existing sandbox mapping,
and mutable files are never hardlinked. Saved and prepared copies both consume
storage, while identical cache content is deduplicated. A missing or stale cache
entry stops replay with actionable re-preparation guidance. A known missing
payload invalidates the stale recipe under its lock; incomplete or corrupt cache
entries and their recipe are preserved for inspection. Legacy
version-1 recipes that name mutable host sources are preserved but refused on
fresh replay; re-run preparation with the matching `--tool` and/or `--copy`
declarations and `--save-project` to snapshot them.
Recipe version 2 records `cache_dirs`; version 1 is read as an empty list, and an
unknown version is preserved rather than deleted. Without an explicit `--timeout`,
`workspace verify` uses the check limit recorded by the last started execution attempt
and does not change the limit inherited by a later resume or correction.
A legacy execution attempt without a saved limit retains its historical 120 seconds.
Use `--check-timeout 1800` to continue it with the new limit.
Allocation reserves aggregate bytes and inodes with free margins under the
configured storage root and `TMPDIR`; `/mnt/data` is not a portable default.

For an offline JDK/Gradle/Kotlin build, prepare the selected JDK and optional
standalone `KOTLIN_HOME`, copy only Gradle wrapper distributions and dependency
caches into a workspace-rooted `GRADLE_USER_HOME` (never all of `~/.gradle`, global
`gradle.properties`, `init.d`, daemon, signing or credentials), probe
`java`/`javac`/`./gradlew --offline --version`, and verify with the real
`./gradlew --offline --no-daemon` build. Kotlin Gradle plugin dependencies must
already be in those caches. Realistic Java, Android, Gradle and Kotlin recipes, the
Java/security materialization rules and the evidence causes are in the [toolchain guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/TOOLCHAINS.md).

## Diagnostics

```bash
deepseek-team doctor --runtime codex --offline   # local readiness; no key read
deepseek-team hooks status --runtime codex       # whether managed hooks are installed
deepseek-team sandbox status                     # Bubblewrap and AppArmor backend
deepseek-team auth status                        # whether a saved key exists
```

These checks make no provider requests. Local readiness does not validate the key with DeepSeek; live worker requests use your DeepSeek API account.

## Update and uninstall

From 0.12.0 onward, `deepseek-team update` upgrades the installed package through the same manager and then refreshes already configured coordinator hooks from the new package in a fresh process:

```bash
deepseek-team update --runtime auto
deepseek-team update --json          # one JSON report on stdout; notices on stderr
deepseek-team update --manager uv --version 0.12.0 --runtime both
```

It supports pip inside a virtual environment, pipx and uv, and accepts `--manager auto|pip|pipx|uv`, `--runtime auto|codex|claude|qwen|both|all` (default `auto`), `--version VERSION` and `--json`. Ambiguous, editable or local-source installations, and a conflicting explicit manager, are refused before replacement with recovery guidance. Exit status `0` means the package update and hook refresh completed; `3` means they completed with `status` `action_required` and entries in `required_actions`; `78` means failure, including an incomplete post-upgrade refresh. The report includes `schema_version`, `version`, `status`, `hooks`, `required_actions` and `requires_user_action`.

Existing installations must upgrade once through the manager they already use, because the `update` command appears only with the new package:

```bash
pipx upgrade deepseek-team
# or: uv tool upgrade deepseek-team
# or, inside an activated venv: python -m pip install --upgrade deepseek-team

deepseek-team hooks refresh --runtime auto --notify --json
deepseek-team setup --runtime codex --no-key   # optional full setup/hook refresh
deepseek-team doctor --runtime codex --offline
```

A wheel has no standard post-install callback, so pip, pipx or uv output alone cannot print a DeepSeek Team notice. Direct-manager upgrades are followed by a first-use refresh the next time DeepSeek Team runs, but scripts and AI agents must run the explicit `deepseek-team hooks refresh --runtime auto --notify --json` from the newly installed package before reporting completion, even when noninteractive or using `--json`. Relay every pending `required_actions` entry and state that user confirmation remains pending; JSON stdout stays one valid object while notices may also be written to stderr. A `--notify` refresh, and any changed hook definition, asks you to start a new session and review DeepSeek Team in `/hooks`, approving native trust if prompted. DeepSeek Team cannot grant that trust for you, and trust remains pending until you review it.

`setup` updates the selected user-level hooks and refreshes both managed instruction files (`AGENTS.md` and `CLAUDE.md`) in the repository you run it from when they are already attached. Every other attached project refreshes its own blocks automatically on its next session or prompt, so repeating `init` in each existing project is no longer required; run `init` only to attach a project for the first time or to deliberately repair its managed blocks. Only the package-owned blocks are rewritten, so your own instruction text and saved settings are preserved. Installing or upgrading with pip, pipx or uv does not run setup automatically; the new package refreshes already configured hooks on first use. Run `setup` when you want a full setup pass. A project that stays closed refreshes when you next open it. Keep one install channel per machine; a local-clone pipx installation is refreshed with `pipx install --force .` from the updated clone.

To remove DeepSeek Team, detach each project before uninstalling. If you also want to delete the saved DeepSeek key, run `deepseek-team auth remove` while the command is still installed.

```bash
deepseek-team detach --coordinator codex /path/to/project   # for each attached project
deepseek-team reset --runtime codex                         # remove managed integration
pipx uninstall deepseek-team
```

`detach` preserves your own instruction content, and `reset` removes only the package-owned provider block and hooks; your primary authentication and unrelated configuration are kept. Saved keys are **not** deleted by uninstall. For uv use `uv tool uninstall deepseek-team`; for a venv use its `python -m pip uninstall deepseek-team`. Substitute `claude`, `qwen`, `both` or `all` for `codex` wherever your runtime differs; `reset --runtime qwen` removes only the owned bridge block from the DSH profile patch.

## Further reading

- [DSH guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/DSH.md) - the Qwen coordinator inside the DeepSeek Harness: bridge plugin, event coverage and profile loading.
- [Routing guide](https://github.com/kirill31337/deepseek-team/blob/main/docs/ROUTING.md) - classifier, router, admission, evidence and feedback.
- [Overhead contract](https://github.com/kirill31337/deepseek-team/blob/main/docs/OVERHEAD_CONTRACT.md) - shipped software guarantees and agent recommendations for check reuse, preparation memory, waiting and review.
- [Delegation lessons](https://github.com/kirill31337/deepseek-team/blob/main/docs/DELEGATION_LESSONS.md) - the private journal, review cadence and bounded advisory rules.
- [Hardening](https://github.com/kirill31337/deepseek-team/blob/main/docs/HARDENING.md) - coordinator and worker boundaries, preflight and recovery.
- [Toolchains](https://github.com/kirill31337/deepseek-team/blob/main/docs/TOOLCHAINS.md) - prepare SDKs/JDKs, smoke probes, recipes, baseline and re-verification.
- [Publishing](https://github.com/kirill31337/deepseek-team/blob/main/docs/PUBLISHING.md) - release-maintainer details.
- [Releases](https://github.com/kirill31337/deepseek-team/releases) - version notes for every release.
- Russian README: [README.ru.md](https://github.com/kirill31337/deepseek-team/blob/main/README.ru.md)

## License

[MIT](https://github.com/kirill31337/deepseek-team/blob/main/LICENSE), copyright 2026 kirill31337.
