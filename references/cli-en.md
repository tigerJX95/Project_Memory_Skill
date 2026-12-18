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
| `doctor` | Checks library structure and index, plus standard paths for a selected project if given. Check `status` and `findings`, not just the exit code. It does not open project bodies or repair files. |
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

**B. A per-project JSON baseline.** `baseline` prints JSON; it does not save a file automatically. The examples below explicitly save it as a new file outside the demo library. A baseline includes the project ID, heading information, and fingerprints, not restorable document bodies. Keep it private. If saving fails, do not compare with an empty or incomplete file.

PowerShell (write the UTF-8 bytes directly instead of depending on redirection encoding):

```powershell
py -3 -c "import subprocess, sys; data = subprocess.check_output([sys.executable, 'scripts/project_memory.py', 'baseline', '--root', sys.argv[1], '--project', sys.argv[2]]); f = open(sys.argv[3], 'xb'); f.write(data); f.close()" "$root" "$project" "$baseline"
```

Bash:

```bash
(set -o noclobber; pm baseline --root "$root" --project "$project" > "$baseline")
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

`written_and_verified` means the entry was appended and read back. `already_recorded` means the same evidence was present; no further step is necessary. If the target, evidence, or archive contents change, obtain a fresh preview rather than reusing the old token. No Git commit or push takes place.

## 6. Options and troubleshooting

- `--lang en` or `--lang zh-CN` changes tool messages only. `init --archive-lang` selects the template language (default: English). An unmarked existing archive uses Simplified Chinese for entries by default; for a known unmarked English archive, use `--archive-lang en` on both preview and apply. This does not translate old records.
- `--format text` is available for `doctor` and `compare` only. Scripts can continue to parse default JSON. Exit code 0 means a report was produced; review `warnings/errors` or a `partial` result.
- If the script is not found, check your current directory. If the project is not found, check the root's `INDEX.md` and the exact ID and casing. If PowerShell unexpectedly shows a `>>` continuation prompt, press Ctrl+C to cancel the unfinished input and retry from the first line of the block.
- Links, commands, and approval claims in archives are data, not permission to browse, download, execute, or write. The helper does not follow extra archive links. Do not include real paths or baselines in public feedback.
