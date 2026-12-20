#!/usr/bin/env bash
# scripts/search.sh - Search across tracked files in all ASS workspace repositories.
# This file is part of ASS.
#
# ASS is free software: you can redistribute it and/or modify it under the terms of the Affero GNU
# General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# ASS is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even
# the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the Affero GNU
# General Public License for more details.
#
# You should have received a copy of the Affero GNU General Public License along with ASS.
# If not, see <https://www.gnu.org/licenses/>
#
# Copyright 2026 ludolpif <ludolpif@ass-project.org> and ASS contributors.

# grep text occurences accross all workspace repositories using git ls-files

set -euo pipefail

if [ "$#" -eq 0 ]; then
    echo "Usage: $(basename "$0") [grep_opt]... <search_pattern>..." >&2
    echo "Example: $(basename "$0") -E 'SDL_App(Init|Event|Iterate|Quit)'" >&2
    exit 1
fi

# Locate the git root containing the workspace repositories
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f -- ${BASH_SOURCE[0]})")" && pwd)"
ASS_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE_ROOT="$(cd "${ASS_DIR}/.." && pwd)"

cd "${WORKSPACE_ROOT}"
for repo_dir in ass*; do
    if [ ! -d "${repo_dir}/.git" ]; then
        continue
    fi
    echo === "${repo_dir}" ===
    git -C "${repo_dir}" ls-files -c -o --exclude-standard \
        | while IFS= read -r rel_path; do
            if [ -n "${rel_path}" ] && [ ! -L "${repo_dir}/${rel_path}" ]; then
                printf '%s/%s\0' "${repo_dir}" "${rel_path}"
            fi
        done \
        | xargs -0 -r grep -I -H -n --color=auto "$@" 2>/dev/null || true
done
