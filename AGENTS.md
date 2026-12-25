# AGENTS.md — ASS Build Orchestrator (`ass`)

## Minimum Supported Toolchain Versions (Strict Compatibility Floor)

All scripts and build helpers in `ass/` and per-project `scripts/` must remain compatible with these minimum versions:

- **Python `3.9+`**: `manage.py`, `remote.py`, `gui_runner.py`, and `manage_lib/` target Python 3.9+ (using `manage_lib/core/toml_compat.py` with `tomli` fallback on Python < 3.11) with no other third-party pip packages.
- **Bash `3.2+`**: macOS ships `/bin/bash` 3.2. Never use Bash 4+ features (`${var,,}`, `${var^^}`, `declare -A`, `mapfile`/`readarray`, `|&`, `&>>`) in any `.sh` script; use POSIX tools (`tr`, `awk`, `sed`) instead. On Windows, scripts run under Git Bash (`C:\Program Files\Git\bin\bash.exe`) — **never introduce PowerShell (`.ps1`)**.
- **Git `2.20+`**, **CMake `3.16+`**, **Meson `1.0+`** (Linux/SteamRT4), **Xcode `16+`** (macOS 15+), **MSBuild / VS 2022+** (Windows 10+ x64).
- **C11 (`gnu11`) / C++17 (`gnu++17`)** across GCC, Clang, Apple Clang, and MSVC.
- **Never add repo root `.` to C++ `include_dirs`**: On case-insensitive filesystems (macOS APFS, Windows NTFS), `-I.` causes libc++/STL `#include <version>` to resolve to the repo-root `VERSION` file instead of the C++ standard header.

## Build System Invariants

- **`manage.py` and `remote.py`**: hard work was done to make them usable for every software production task that is not writing code
- **Workspace code search (`ass/scripts/code_search.sh`)**: use `ass/scripts/code_search.sh [grep_opts] <pattern>` to search across all tracked and untracked (non-ignored) files of every `ass*` repository in the workspace at once (skips `build-*`, `third_party`, `prebuilt`, etc. via `git ls-files`).
- **`manage.py` Action lifecycle**: `doctor` → `setup` → `build` → `test` → `codesign` → `install` → `bundle`. Use `setup --repos-only` when producing source-only bundles.
- **`remote.py`**: always use direct `remote.py <host> <action>` subcommands (`sync`, `doctor`, `setup`, `build`, `test`, `install`, `bundle`, `verify`, `lint`, `docs`) rather than wrapping `manage.py` inside `remote.py <host> cmd`.
- **Separation in `scripts/manage_lib/`**:
  - Generic multi-project orchestration lives in `manage_lib/core/` (`model`, `manifest`, `dispatch`, `actions`, `utils`, `tree`, `versioning`), `manage_lib/builders/` (`build_helpers`, `xcode_gen`, `msbuild_gen`), and `manage_lib/quality/` (`license_headers`).
  - ASS-specific runtime staging, externals, third-party, and l10n live in `manage_lib/ass/` (`ass_runtime`, `externals`, `third_party`, `l10n`).
- **Integrity & Security** (tracked in `specs/requirements/security.toml` as `REQ-SEC-013`):
  - Every external download (`meta/externals.toml`, `ass-sdl/meta/sdl.toml`, `ass-assets/meta/*_manifest.json`, `ass-ffmpeg/ffmpeg.version`) must pin a `sha256` digest and write to an `unverified-<name>` temporary file before atomic rename on hash match (or unlink on failure).
  - Never disable TLS verification (`curl -k`, `--insecure`, `verify=False`, etc.).
  - Never invoke `sudo` or require root nor ask password inside `manage.py` or `remote.py`.

## Documentation & Writing Style

Apply these rules to all Markdown documentation and specification files (written in English):

- **No default section numbering**: Do not prefix Markdown headings with numbers (`## 1. Title`) unless ordering is strictly procedural.
- **No horizontal rules**: Do not insert `---` separators between sections.
- **No numeric filename prefixes**: Do not prefix filenames with numbers (prefer `roadmap.md` over `08-roadmap.md` for new files).
- **No em-dashes for clauses**: Do not use `—` to separate clauses inside a sentence; use commas, parentheses, or split into shorter sentences.
- **Avoid ampersands**: Spell out `and` instead of `&` in prose and headings.
- **Concise Mermaid nodes**: Keep Mermaid diagram node labels to at most 4 words (avoid multi-line or prose-heavy node text).
- **MkDocs (Python-Markdown) formatting**: Leave a blank line before every list, table, or fenced code block; indent nested list items and continuation blocks (sub-lists, code blocks) by **4 spaces** (2-space indents are flattened); wrap bare URLs in `<...>` or `[label](url)`; never link to source files outside `docs/`/`specs/` (use backticks instead).
- **List item line-length budget**: Target **88 characters or fewer** for level-1 bullet items (excluding indentation and `- `), subtracting **8 characters per deeper nesting level** (`80` for level 2, `72` for level 3, etc.) so items render on a single line in MkDocs; exceptions up to **160 characters** are allowed when clearly more relevant, after considering a short introductory list followed by a dedicated detail paragraph.
- **Doxygen Markdown (`*/docs/index.md`)**: Avoid wrapping backticks or parentheses inside `**...**` (Doxygen emits literal `**`); use `<strong>...</strong>` or keep `**...**` on plain words only.
- **Prefer unordered lists for topic items**: When list items follow the `**Topic**: explanation` pattern, use `-` bullets instead of numbered lists (`1.`, `2.`).
- **Concise nested bullets over prose walls**: For architecture and process summaries, prefer compact 4-space nested bullet hierarchies (short fact at level 1, implementation details at level 2) over long paragraphs.
- **Step-by-step shell procedures**: For multi-command setup guides, prefer short lead-in lines followed by fenced `sh` blocks (and plain fenced blocks for config snippets or terminal transcripts) over deeply nested numbered lists.
- **Central specs**: Place product, functional, technical, security, and performance requirements in `specs/` (`./manage.py specs all --check`), keeping `AGENTS.md` concise and focused on day-to-day invariants.
- **FSF and GNU philosophy**: always say "GNU/Linux" and "Free Software" not "Linux" or "Open Source". FLOSS (Free/Libre and Open Source Software) is acceptable.
