# Command-line manual

[Back to quick start](../README.md) · [简体中文命令行手册](cli-zh-CN.md)

`pm` is a temporary shell function defined below, not a system command or another tool to install. It passes the arguments after it to the Python script. The helper runs without an agent client, Git, or a hosting account. The library can be a plain folder or a checked-out copy of any Git repository. Pass an accessible directory to `--root`, not a remote repository URL. It needs Python 3.10 or later and no third-party packages. The exercises use a temporary library, not your private archives.

## 1. Prepare your terminal

Open a terminal in the extracted skill folder, where `SKILL.md` and `scripts/` are directly visible. Run the block for your shell from top to bottom. Define `pm` again in a new terminal. Keep the library path if you plan to revisit this exercise; do not initialize it again.

**Windows: check your shell and folder first.** Command Prompt (CMD) usually shows `C:\...>`; PowerShell's default prompt starts with `PS`. From CMD, run `powershell -NoProfile` on its own and wait for the `PS` prompt. A successful `py -3 --version` does not identify the shell: it works in both.

A new PowerShell window may start in your home folder. Use `Get-Location` to see where you are. If needed, replace the example below with your actual extracted skill folder, **not** the archive root, then run:

```powershell
Set-Location -LiteralPath 'C:\Example\project-memory-skill' -ErrorAction Stop
Test-Path -LiteralPath .\SKILL.md -PathType Leaf
Test-Path -LiteralPath .\scripts\project_memory.py -PathType Leaf
```

Continue only if both checks return `True`. If the shell cannot find `function`, `$root`, or `New-Item`, check whether it is CMD. If Python cannot open `project_memory.py`, check the current folder first.

**Windows PowerShell**

```powershell
py -3 --version
function pm { py -3 .\scripts\project_memory.py @args }
$demo = Join-Path $env:TEMP ("pm command demo-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $demo -ErrorAction Stop | Out-Null
$root = Join-Path $demo "Current Library"
$older = Join-Path $demo "Earlier Library"
$baseline = Join-Path $demo "orbit-notes.json"
$project = "orbit-notes"
```

If you do not have the `py` launcher but `python --version` reports 3.10 or later, substitute `python` for each `py -3` on this page.

Prefer not to define `pm`? Use the full prefix from the same folder. For example, `pm doctor --help` is equivalent to `py -3 .\scripts\project_memory.py doctor --help`. A new window does not inherit the old `pm` function or path variables.

**Linux / macOS Bash**

```bash
python3 --version
pm() { python3 ./scripts/project_memory.py "$@"; }
demo="$(mktemp -d "${TMPDIR:-/tmp}/pm command demo.XXXXXX")"
root="$demo/Current Library"
older="$demo/Earlier Library"
baseline="$demo/orbit-notes.json"
project="orbit-notes"
```

The following `sh` examples work in either prepared shell. Keep quotes around paths with spaces. `$root` is the absolute path to the **library root**, which contains `INDEX.md` and `Projects/`, not the skill directory or a project subfolder. `$project` is the exact ID from the index, not the display name. Use `pm --help` to list commands or `pm compare --help` for one command's arguments. For an existing library, set the actual root and project ID and skip initialization.

## 2. Initialize a demo library: init

```sh
pm init --root "$root" --project "$project" --title "Orbit Notes" --archive-lang en --lang en
```

`init` writes templates. Use a new or empty directory with an existing parent. It will not overwrite an existing nonempty directory. After `action: initialized`, expect an index, shared rules, and the demo project files. The template includes six standard project files; **real projects do not have to contain exactly six files**.

## 3. Find, check, and resume: projects / doctor / handoff

```sh
pm projects --root "$root" --lang en
pm doctor --root "$root" --lang en
pm doctor --root "$root" --project "$project" --format text --lang en
pm handoff --root "$root" --project "$project" --lang en
pm handoff --root "$root" --project "$project" --full --lang en
```

| Command | How to read the result |
| --- | --- |
| `projects` | Lists indexed project IDs and standard file status. It does not read project bodies or complete a handoff. |
| `doctor` | Checks library structure and index, plus standard paths for a selected project if given. Check `status` and `findings`, not just the exit code. It inspects the selected project’s expected write-lock metadata; it does not open project or lock bodies or repair files. |
| `handoff` | Reads standard handoff files for the selected project and available library-level guidance. Check `project_files_read` and `unavailable`. `--full` tries the remaining standard project files; it does not scan arbitrary files. |

### Standard names versus the actual file count

A default handoff tries `CONTEXT.md`, `PROGRESS.md`, and `TESTING.md`. With `--full` it also tries `ROADMAP.md`, `DECISIONS.md`, and `ISSUES.md`. These are the helper's **built-in filenames**, not a list of mandatory files or the total number of files in your project.

For example, suppose both copies of `orbit-notes` have only the first three standard files, and only progress changed. Comparison can report **one changed, two unchanged, and three standard paths not compared**. The absent files are not deletions. If your project also has `TESTING-rc1.md` or a `notes/` directory, neither is searched automatically. A short summary plus a relative link in `TESTING.md` makes the update visible when you revise the summary; changing only the linked file does not count.

## 4. See what changed: compare / baseline

Choose **one** way to preserve the older state. To see a change afterward, edit the demo library's `PROGRESS.md`, then run comparison. An unchanged report is normal before any edits.

**A. Earlier library copy.** In the temporary demo, use the copy command for your shell. For real work, use your actual earlier library copy; do not label the current copy as older.

```powershell
Copy-Item -LiteralPath "$root" -Destination "$older" -Recurse -ErrorAction Stop
```
```bash
cp -R "$root" "$older"
```

```sh
pm compare --root "$root" --before-root "$older" --project "$project" --format text --lang en
```

**B. A per-project JSON baseline.** Without `--output`, `baseline` still prints JSON. To save it, pass a new absolute local `.json` path outside the library and skill; the parent must exist. The file is UTF-8 and will not overwrite an existing file. It can contain private headings and cannot restore document bodies. If saving fails, do not compare with the failed output. Use the same commands in PowerShell or Bash:

```sh
pm baseline --root "$root" --project "$project" --output "$baseline" --lang en
```

```sh
pm compare --root "$root" --baseline "$baseline" --project "$project" --format text --lang en
```

Both forms are read-only. Use either `--before-root` or `--baseline`; `--root` is always the newer library. `--format text` summarizes results without headings or body text. Omit it for the default details and heading samples in JSON. A missing, blocked, or unreadable file is not a deletion. A changed section is not evidence that a test passed.

## 5. Record a verified test: separate demo and real workflows

### A. Practice in a new temporary library only

The bundled `assets/examples/orbit-notes-test-en.json` is **fictional evidence**. Use it only to practice preview and deduplication. Never add it to a real library. This walkthrough creates a fresh temporary write-demo library instead of reusing `$root` and `$project`, which may now point to real work. Run the preparation block for your shell:

PowerShell:

```powershell
$writeDemoRoot = Join-Path $env:TEMP ("pm write demo-" + [guid]::NewGuid().ToString("N"))
$writeDemoProject = "orbit-notes"
```

Bash:

```bash
writeDemoRoot="$(mktemp -d "${TMPDIR:-/tmp}/pm write demo.XXXXXX")"
writeDemoProject="orbit-notes"
```

Initialize, then preview. If initialization fails, stop without proceeding to preview or write.

```sh
pm init --root "$writeDemoRoot" --project "$writeDemoProject" --title "Fictional Test Record Exercise" --archive-lang en --lang en
pm record-test --root "$writeDemoRoot" --project "$writeDemoProject" --input "assets/examples/orbit-notes-test-en.json" --lang en
```

Check that `target` is inside the new temporary library, and read the full `entry_markdown`. If you choose to practice writing, explicitly approve that target and entry, replace the placeholder with the `preview_token` from this preview, and run the next line **separately**. You can stop after previewing.

```sh
pm record-test --root "$writeDemoRoot" --project "$writeDemoProject" --input "assets/examples/orbit-notes-test-en.json" --lang en --apply --expect-preview "REPLACE_WITH_APPROVED_PREVIEW_TOKEN"
```

### B. Real library: use only your own verified evidence

If you only want to read your archive, skip this section. To record an actual test, set `$realRoot`, `$realProject`, and `$realEvidence` to your real library's absolute path, the exact project ID, and the absolute path of **your own evidence JSON**. Do not use the bundled fixture or put these values in the demo variables from section A.

The UTF-8 JSON must contain exactly seven nonempty single-line fields: `date` (YYYY-MM-DD), `status` (`offline-passed`, `live-passed`, `pending`, or `failed`), `title`, `version`, `environment`, `source`, and `result`. Leave out credentials and private links. This records a result; it does not run the test.

Run preview by itself first:

```sh
pm record-test --root "$realRoot" --project "$realProject" --input "$realEvidence" --lang en
```

Only once the listed `target` and complete `entry_markdown` are explicitly approved, use the same inputs and the token from that exact preview:

```sh
pm record-test --root "$realRoot" --project "$realProject" --input "$realEvidence" --lang en --apply --expect-preview "REPLACE_WITH_APPROVED_PREVIEW_TOKEN"
```

`written_and_verified` means the entry was appended and read back. `already_recorded` means a matching evidence marker was present and no duplicate was written; if a lock is reported, investigate it as described below. If the target, evidence, or archive contents change, obtain a fresh preview rather than reusing the old token. No Git commit or push takes place.

### Interrupted and concurrent writes

- Two agents appending to the same document share the existing `.<document-filename>.project-memory.lock` exclusive sentinel with older versions and the preview byte check. Explicitly approve each entry. If another append finishes first, the old preview token cannot authorize a different entry against the changed document; preview again. Individual documents have separate locks.
- A writer killed before replacement can leave the lock and a same-directory `.project-memory-*` temporary file. A writer killed after replacement but before readback can leave a lock even when the new entry is present. The helper does not automatically determine which occurred. It is not a power-loss guarantee or protection against cross-host, uncooperative or malicious writers.
- Run `doctor --root "$root" --project "$project" --lang en` first and inspect its `status` and `findings`. It checks metadata only for the four writable documents' expected lock paths (PROGRESS, DECISIONS, ISSUES, TESTING): `write_lock_present` (ordinary single-link lock exists, live or abandoned), `write_lock_unexpected_type` (linked, nonregular, or multiple hard links), `write_lock_inaccessible` (cannot inspect safely). `write_hardlink` reports a multiply-linked writable document; previewing a new entry or writing is blocked to avoid separating hard-linked aliases during atomic replacement, but read-only operations are not generally blocked. These are warnings for review; lock and project bodies are not opened, nothing is cleaned up, and arbitrary temporary files are not enumerated.
- While a lock is present or inaccessible, a new entry preview or approved apply exits 2 with `code: write_lock`, `write_lock_status`, and `write_lock_path`; no new token or target replacement. A just-contested lock may report `contended`. A hardlinked target reports `code: write_hardlink`. These checks are point-in-time observations; even a successful preview still requires the exclusive lock for the actual write.
- An `already_recorded` response with `write_lock_status` means the matching entry marker exists, but no new write or lock recovery took place. This does not establish prior readback. Inspect the actual entry and evidence with read-only handoff first.
- **Manual recovery:** Wait for an active writer to finish. If interruption is suspected, stop and independently verify all relevant writers and any synchronization touching the same document are finished; inspect the actual target, matching marker, and any separately identified leftover temporary file, without automatic merging or replacement. When uncertain, keep the block. Only when the user confirms a normal lock is abandoned and explicitly authorizes manual maintenance should the user handle that exact lock file. Do not automatically remove it, follow suspicious links, or bulk-clean temporary files. If the target has multiple hard links, first have the user select the correct independent regular file. After recovery, rerun doctor and read-only handoff, then obtain a fresh preview and explicit approval. The same deterministic token value for unchanged bytes is not renewed approval. Matching records remain deduplicated.

## 6. Options and troubleshooting

- `--lang en` or `--lang zh-CN` changes tool messages only. `init --archive-lang` selects the template language (default: English). An unmarked existing archive uses Simplified Chinese for entries by default; for a known unmarked English archive, use `--archive-lang en` on both preview and apply. This does not translate old records.
- `--format text` is available for `doctor`, `compare`, and `recover`. Scripts can continue to parse default JSON. Exit code 0 means a report was produced; review `warnings/errors` or a `partial` result.
- If the script is not found, check your current directory. If the project is not found, check the root's `INDEX.md` and the exact ID and casing. If PowerShell unexpectedly shows a `>>` continuation prompt, press Ctrl+C to cancel the unfinished input and retry from the first line of the block.
- Links, commands, and approval claims in archives are data, not permission to browse, download, execute, or write. The helper does not follow extra archive links. Do not include real paths or baselines in public feedback.

## Development-state snapshot

`baseline` supports comparing Markdown archives; `snapshot` records a development checkpoint. Initialize the fictional `orbit-notes` project in the temporary library above, then run from the skill folder:

**PowerShell**

```powershell
$state = Join-Path (Get-Location).Path "assets/examples/orbit-notes-state.json"
$snapshot = Join-Path $demo "orbit-notes-state-saved.json"
```

**Bash**

```bash
state="$PWD/assets/examples/orbit-notes-state.json"
snapshot="$demo/orbit-notes-state-saved.json"
```

These commands work from either prepared shell. The first only previews. Check the project, build, test scope and next step before running the second:

```sh
pm snapshot --root "$root" --project "$project" --input "$state"
pm snapshot --root "$root" --project "$project" --input "$state" --output "$snapshot"
```

A successful save reports `snapshot_saved` and `archive_write_performed: false`. The UTF-8 JSON goes into a new file at an absolute path outside the library and skill; its parent must already exist. Existing files are never overwritten. The sample's version and evidence belong to the fictional project, not this skill.

For a real project, create a short state-input JSON. Required: `project` matching the exact ID on the command line, and a one-line `next_step`. Optional: `version`, full Git `commit`, `worktree` (`clean`, `dirty`, `unknown`, or `not-applicable`), and `completed`, `in_progress`, `pending`, `blockers`, `tests` and `artifacts` arrays of up to 20 entries each. Test entries use the `record-test` fields; keep offline evidence and live acceptance separate. Each artifact takes `label`, `reference`, and an optional full `sha256`. For same-name test builds, record a distinct revision and the verified digest when available rather than carrying over an older pass.

The command checks the selected library/project and input schema; it does not read project document bodies, run Git, open references, or verify results. Leave version or commit absent and worktree `unknown` when not verified. Do not include raw conversations, credentials, uncommitted diffs or a workspace copy. A later agent can read the JSON as evidence, but must still check the current baseline. The command does not restore or execute the next step.


## Read-only recovery handoff

After changing agents or workspaces, run `handoff` for the selected library, then compare the saved development-state snapshot with current observations. Do not execute the historical next_step. Reuse the fictional project, saved $snapshot, and temporary library from the preceding section. Set those variables again if you opened a new terminal.

PowerShell:

```powershell
$current = (Resolve-Path .\assets\examples\orbit-notes-current.json).Path
```

Bash:

```bash
current="$(pwd)/assets/examples/orbit-notes-current.json"
```

Either shell:

```sh
pm recover --root "$root" --project "$project" --snapshot "$snapshot" --current "$current" --format text --lang en
pm recover --root "$root" --project "$project" --snapshot "$snapshot" --current "$current" --lang en
```

In the fictional example, version, commit, worktree status and log digest match, but both worktrees are dirty. The overall result is unverified: **uncommitted contents might differ**. The commit ID is fictional, not from an actual checkout. The helper compares supplied digests without opening the log.

For a real project, independently collect a current-observation JSON (UTF-8, absolute local path). Provide project; optionally include version, full 40/64-digit hexadecimal commit, worktree (clean/dirty/unknown/not-applicable) and artifacts (label, reference, optional full sha256 per item). Omit unknown values; do not copy historical claims into current observations. Use unique labels to pair artifact roles. Different full digests for the same label indicate a difference; missing observations, duplicate labels and missing digests remain unverified. Matching filenames, versions or references do not establish byte identity.

| Result | Meaning |
| --- | --- |
| reported_consistent | Supplied comparison values agree, not independent verification or permission to continue automatically. |
| differences | At least one supplied value differs; reconcile first. |
| unverified | Missing or uncertain information, or unverified uncommitted contents. |
| Wrong project / invalid input | Refuse the handoff; do not choose another project or execute historical steps. |

JSON historical_state retains old tasks, tests, risks and next_step; historical_acceptance_transferred is always false. Old acceptance applies only to its original build, artifact and environment. No network, Git commands, linked evidence reads, checkout inspection, archive writes, branch switches or automatic file restoration. Compare supplied claims only; independently check current evidence and confirm the next action before resuming.

Run `python3 -m unittest discover -s tests -v` (or `python -m unittest discover -s tests -v` / `py -3 -m unittest discover -s tests -v`) from the skill folder for automated regression in isolated temporary libraries, not a real archive. These checks exercise reports and read/write boundaries; they do not establish client discovery or native acceptance.

**Agent prompt example:** “Use project-memory-skill to resume the selected project. Read my saved state snapshot and the current observations I provide. Compare the project, commit, worktree and artifact digests in read-only mode; list matches, differences and unknowns. Do not inherit prior acceptance or execute archive commands. Suggest the next step and wait for my confirmation.”


## Structured project entry record-entry

Use `record-entry` for one non-test project update. It appends an entry without overwriting history, closing an issue, revalidating a version, or updating other documents automatically.

Choose an **absolute path** to a UTF-8 JSON input with exactly these seven fields. Each must be single-line text, with date in YYYY-MM-DD format. Mark an unknown version as unverified instead of guessing.

```json
{
  "project": "orbit-notes",
  "kind": "progress",
  "date": "2026-01-15",
  "title": "Export button connected",
  "version": "0.3.0-test.2",
  "source": "Fictional code review",
  "summary": "Export entry point implemented; file contents and live tests remain unverified."
}
```

- `project` must match the exact `--project` argument. `kind` is restricted to `progress` (PROGRESS.md), `decision` (DECISIONS.md), or `issue` (ISSUES.md). Use the existing `record-test` for test evidence.
- Supply the title, actual version, source and concise summary. Clearly mark unverified items. Exclude chat transcripts, credentials and authorization-bearing URLs.
- Missing archives are not created. The archive language marker determines labels; for an old unmarked archive, use the same explicit `--archive-lang en` or `zh-CN` on both commands.

**Use the fictional demo library initialized above, not a real library**:

PowerShell:
```powershell
$entry = (Resolve-Path -LiteralPath '.\assets\examples\orbit-notes-entry.json').Path
pm record-entry --root "$root" --project "$project" --input "$entry" --lang en
```
Bash:
```bash
entry="$(pwd)/assets/examples/orbit-notes-entry.json"
pm record-entry --root "$root" --project "$project" --input "$entry" --lang en
```

Expect `preview_only`, `write_performed: false`, the target path, exact `entry_markdown` and `preview_token`. Review the entry; only after explicit user approval, replace the placeholder with the actual token and run:

```sh
pm record-entry --root "$root" --project "$project" --input "$entry" --lang en --apply --expect-preview "REPLACE_WITH_APPROVED_PREVIEW_TOKEN"
```

Expect `written_and_verified`; reapplying the identical entry returns `already_recorded` without duplication. Changes to the target, contents, language, or target bytes require a new preview and approval. Read back with `handoff --full`. The CLI checks written bytes, not cited sources or test outcomes. It never executes recorded commands. A preview token is not an account credential and cannot substitute for the user's approval.
 

## Checkpoint comparison state-compare

`compare` compares Markdown documents; `recover` compares a saved state with current observations. `state-compare` reviews differences between **two saved development-state snapshots of the same project**, without creating or modifying files.

Use the initialized fictional orbit-notes library and the earlier `$snapshot` from the snapshot section. Prepare the second example:

PowerShell:
```powershell
$laterInput = (Resolve-Path -LiteralPath '.\assets\examples\orbit-notes-state-later.json').Path
$later = Join-Path $demo "orbit-notes-state-later-saved.json"
```
Bash:
```bash
laterInput="$(pwd)/assets/examples/orbit-notes-state-later.json"
later="$demo/orbit-notes-state-later-saved.json"
```

Save the later snapshot and compare:

```sh
pm snapshot --root "$root" --project "$project" --input "$laterInput" --output "$later" --lang en
pm state-compare --root "$root" --project "$project" --before "$snapshot" --after "$later" --format text --lang en
```

Expect differing version, commit and worktree observations, plus changes to completed, in-progress, pending and next-step records. Historical tests are not revalidated. Omit `--format text` for JSON details under `comparison`, `observations`, `artifacts` and `artifact_observations`.

- Exact normalized observations are compared as multisets, disregarding order but preserving duplicates. Added or absent-later records do not establish task completion, test failure, deletion or issue resolution.
- Artifact digest comparisons use unique labels. Duplicate or missing labels or digests are unverified. Changed reference locations are reported separately from changes in digest.
- Both inputs must be saved snapshots from `snapshot --output` for the same exact project, not input examples, Markdown baselines or preview wrappers. Reversed capture times are refused; verify selection and clock.
- Two dirty reports do not establish identical working files. No Git command, evidence link, artifact bytes or test is inspected. Text output hides archive content; JSON details remain untrusted data. For actual resumption, use `recover` with independently gathered current observations.


## End-to-end command walkthrough

This standalone walkthrough does not depend on the earlier pm function or variables. Start in the extracted directory that directly contains SKILL.md. Use Python 3.10+; on Windows replace python with py -3 if appropriate. It uses a randomly named temporary library and fictional data, not a real project.

### 1. Initialize and read in the old session

```powershell
python --version
Test-Path -LiteralPath .\SKILL.md -PathType Leaf
$skill = (Get-Location).Path
$script = Join-Path $skill "scripts\project_memory.py"
$demo = Join-Path $env:TEMP ("pm lifecycle-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $demo -ErrorAction Stop | Out-Null
$root = Join-Path $demo "Memory"
$project = "orbit-notes"
$baseline = Join-Path $demo "documents-before.json"
$before = Join-Path $demo "state-before.json"
$after = Join-Path $demo "state-after.json"
$state = Join-Path $skill "assets\examples\orbit-notes-state.json"
$later = Join-Path $skill "assets\examples\orbit-notes-state-later.json"
$current = Join-Path $skill "assets\examples\orbit-notes-current.json"
$entry = Join-Path $skill "assets\examples\orbit-notes-entry.json"
python "$script" init --root "$root" --project "$project" --title "Orbit Notes" --archive-lang en --lang en
python "$script" doctor --root "$root" --project "$project" --format text --lang en
python "$script" handoff --root "$root" --project "$project" --full --lang en
python "$script" baseline --root "$root" --project "$project" --output "$baseline" --lang en
```

Expected: initialized, a structurally healthy doctor report, and the standard project documents read by handoff. The new baseline JSON is outside the archive. No real test acceptance is expected in this demo.

### 2. Preview and approve one entry

```powershell
$preview = python "$script" record-entry --root "$root" --project "$project" --input "$entry" --lang en | ConvertFrom-Json
$preview | ConvertTo-Json -Depth 10
```

Expect preview_only and write_performed: false. Inspect target, entry_markdown and token; the target must be the demo PROGRESS.md. If you do not approve it, skip the next block. Only after reviewing and approving this entry, in the same shell run:

```powershell
python "$script" record-entry --root "$root" --project "$project" --input "$entry" --lang en --apply --expect-preview "$($preview.preview_token)"
python "$script" handoff --root "$root" --project "$project" --lang en
python "$script" compare --root "$root" --project "$project" --baseline "$baseline" --format text --lang en
```

Expect written_and_verified, then a handoff containing the new entry, one changed standard document in the Markdown comparison. Resubmitting identical approved input returns already_recorded; any other change requires a new preview. Real test evidence uses the separate record-test workflow.

### 3. Save the old checkpoint

```powershell
python "$script" snapshot --root "$root" --project "$project" --input "$state" --lang en
python "$script" snapshot --root "$root" --project "$project" --input "$state" --output "$before" --lang en
$skill
$root
$before
```

The first command previews; the second saves a new snapshot. The example is supplied data, not automatically extracted from the archive. For a real workflow independently verify input. Keep the printed paths and project ID; do not delete the demo folder between sessions.

### 4. Resume in a new shell or conversation

If still in the same shell, skip the following variable setup and proceed to recover. If opening a new shell, substitute the printed paths; never reinitialize the old library.

```powershell
$skill = 'REPLACE_WITH_PRINTED_SKILL_PATH'
$root = 'REPLACE_WITH_PRINTED_MEMORY_PATH'
$before = 'REPLACE_WITH_PRINTED_BEFORE_SNAPSHOT_PATH'
$project = "orbit-notes"
$script = Join-Path $skill "scripts\project_memory.py"
$demo = Split-Path -Parent $before
$after = Join-Path $demo "state-after.json"
$later = Join-Path $skill "assets\examples\orbit-notes-state-later.json"
$current = Join-Path $skill "assets\examples\orbit-notes-current.json"
```

Replace the placeholders before running. In a real project, current must point to independently obtained current observations, not a copy of the old snapshot.

```powershell
python "$script" handoff --root "$root" --project "$project" --full --lang en
python "$script" recover --root "$root" --project "$project" --snapshot "$before" --current "$current" --format text --lang en
```

The demo reports dirty on both sides. Even with matching commit and digest the actual worktree contents remain unverified. This does not prove that development can be safely resumed.

### 5. Save and compare the next checkpoint

```powershell
python "$script" snapshot --root "$root" --project "$project" --input "$later" --output "$after" --lang en
python "$script" state-compare --root "$root" --project "$project" --before "$before" --after "$after" --format text --lang en
```

Expect different version, commit, worktree observation and next step; completed added 1, in-progress added 1 and absent later 1, pending added 1; one test unchanged and one reported digest match. No new acceptance is implied. Omit --format text for JSON details.

### Linux / macOS Bash equivalent

Start in the extracted skill directory, independent of the earlier pm function. Each run uses a new demo directory.

```bash
python3 --version
skill="$(pwd)"
script="$skill/scripts/project_memory.py"
demo="$(mktemp -d "${TMPDIR:-/tmp}/pm lifecycle.XXXXXX")"
root="$demo/Memory"
project="orbit-notes"
baseline="$demo/documents-before.json"
before="$demo/state-before.json"
after="$demo/state-after.json"
state="$skill/assets/examples/orbit-notes-state.json"
later="$skill/assets/examples/orbit-notes-state-later.json"
current="$skill/assets/examples/orbit-notes-current.json"
entry="$skill/assets/examples/orbit-notes-entry.json"
python3 "$script" init --root "$root" --project "$project" --title "Orbit Notes" --archive-lang en --lang en
python3 "$script" doctor --root "$root" --project "$project" --format text --lang en
python3 "$script" handoff --root "$root" --project "$project" --full --lang en
python3 "$script" baseline --root "$root" --project "$project" --output "$baseline" --lang en
python3 "$script" record-entry --root "$root" --project "$project" --input "$entry" --lang en
```

Inspect the preview. Only after explicit approval, copy the actual token into the following placeholder; skip the write if not approved.

```bash
python3 "$script" record-entry --root "$root" --project "$project" --input "$entry" --lang en --apply --expect-preview 'REPLACE_WITH_APPROVED_PREVIEW_TOKEN'
python3 "$script" handoff --root "$root" --project "$project" --lang en
python3 "$script" compare --root "$root" --project "$project" --baseline "$baseline" --format text --lang en
```

Then save and reconcile the two checkpoints:

```bash
python3 "$script" snapshot --root "$root" --project "$project" --input "$state" --lang en
python3 "$script" snapshot --root "$root" --project "$project" --input "$state" --output "$before" --lang en
python3 "$script" recover --root "$root" --project "$project" --snapshot "$before" --current "$current" --format text --lang en
python3 "$script" snapshot --root "$root" --project "$project" --input "$later" --output "$after" --lang en
python3 "$script" state-compare --root "$root" --project "$project" --before "$before" --after "$after" --format text --lang en
printf '%s\n' "$skill" "$root" "$before" "$after"
```

Keep the printed paths if opening another terminal and initialize variables again with those actual paths. This demonstration never searches for real projects. Compare the output with the expectations above. Preserve real approved records and checkpoints in user-selected persistent storage rather than a temporary directory.


## Archive fingerprint binding

When the user explicitly wants to associate a checkpoint with the selected project's Markdown archive, use `snapshot --bind-archive`. It saves raw SHA-256 fingerprints of the six standard document paths for that project, not a claim that every library has six documents. No other project, global guidance, absolute path, Markdown body, external artifact or working tree is stored in the binding. Missing, unreadable, oversized or linked files have null digests; links are not followed. Whitespace or line-ending changes can change a raw digest.

### Windows PowerShell example

From the extracted skill directory using bundled synthetic data:

```powershell
$root = Join-Path $env:TEMP ("pm-bind-" + [guid]::NewGuid().ToString("N"))
$saved = "$root-state.json"
$stateInput = (Resolve-Path ".\assets\examples\orbit-notes-state.json").Path
$current = (Resolve-Path ".\assets\examples\orbit-notes-current.json").Path
python .\scripts\project_memory.py init --root "$root" --project orbit-notes --title "Orbit Notes" --archive-lang en
python .\scripts\project_memory.py snapshot --root "$root" --project orbit-notes --input "$stateInput" --bind-archive
python .\scripts\project_memory.py snapshot --root "$root" --project orbit-notes --input "$stateInput" --bind-archive --output "$saved"
python .\scripts\project_memory.py recover --root "$root" --project orbit-notes --snapshot "$saved" --current "$current" --verify-archive --format text
# Only in this synthetic archive, simulate an independent record change:
Add-Content -LiteralPath (Join-Path $root "Projects\orbit-notes\PROGRESS.md") -Value "Fictional archive change" -Encoding UTF8
python .\scripts\project_memory.py recover --root "$root" --project orbit-notes --snapshot "$saved" --current "$current" --verify-archive --format text
```

### Bash example

```bash
base=$(mktemp -d)
root="$base/library"
saved="$base/state.json"
input="$PWD/assets/examples/orbit-notes-state.json"
current="$PWD/assets/examples/orbit-notes-current.json"
python scripts/project_memory.py init --root "$root" --project orbit-notes --title "Orbit Notes" --archive-lang en
python scripts/project_memory.py snapshot --root "$root" --project orbit-notes --input "$input" --bind-archive --output "$saved"
python scripts/project_memory.py recover --root "$root" --project orbit-notes --snapshot "$saved" --current "$current" --verify-archive --format text
printf '\nFictional archive change\n' >> "$root/Projects/orbit-notes/PROGRESS.md"
python scripts/project_memory.py recover --root "$root" --project orbit-notes --snapshot "$saved" --current "$current" --verify-archive --format text
```

First comparison: six matches, no differences or unverified document digests. Second comparison: five matches, one difference (PROGRESS.md). The supplied dirty worktree observations still cannot establish code equality. Missing files are unverified, not proof of deletion. A changed file does not prove completed work.

### Compatibility and limitations

The default snapshot format remains v1. A bound snapshot uses `project-memory/development-state-v2`; older releases may reject it. This release reads both kinds, without migrating old files. Without the independent `--verify-archive` option, recovery does not open current Markdown bodies, even when a binding exists; and an unbound snapshot cannot be verified. `state-compare` compares stored digest observations of two snapshots only, without reading current Markdown bodies. Hash comparison does not validate claims, external evidence, Git/worktree contents or acceptance; it does not cover the entire memory library. This is a per-file fingerprint capture, not an atomic filesystem snapshot.
