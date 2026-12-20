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

# Bash completion for ass/manage.py

_ass_manifest_projects() {
    "${COMP_WORDS[0]}" _complete projects 2>/dev/null
}

_ass_manage_py() {
    local cur prev words cword
    _init_completion 2>/dev/null || {
        cur="${COMP_WORDS[COMP_CWORD]}"
        prev="${COMP_WORDS[COMP_CWORD-1]}"
        words=("${COMP_WORDS[@]}")
        cword=$COMP_CWORD
    }

    local actions="build bundle clean codesign debug docs doctor install lint package profile qa setup specs test tree verify version"
    local global_opts="-h --help -v --verbose"

    local action=""
    local i
    for ((i = 1; i < cword; i++)); do
        case "${words[i]}" in
            -h|--help|-v|--verbose) ;;
            *)
                if [[ " $actions " == *" ${words[i]} "* ]]; then
                    action="${words[i]}"
                fi
                break
                ;;
        esac
    done

    if [[ -z "$action" ]]; then
        if [[ "$cur" == -* ]]; then
            COMPREPLY=($(compgen -W "$global_opts" -- "$cur"))
        else
            COMPREPLY=($(compgen -W "$actions" -- "$cur"))
        fi
        return 0
    fi

    case "$prev" in
        --dist)
            COMPREPLY=($(compgen -W "portable installer distro" -- "$cur"))
            return 0
            ;;
        --format)
            COMPREPLY=($(compgen -W "dir tar.xz zip" -- "$cur"))
            return 0
            ;;
    esac

    if [[ "$cur" == -* ]]; then
        local opts="-h --help -v --verbose"
        case "$action" in
            setup)
                opts+=" --dist --from-source --repos-only --sync"
                ;;
            build)
                opts+=" --dist --from-source --build-type --jobs --configure-only --use-ide --sanitize --tracy"
                ;;
            install|codesign|clean|version)
                opts+=" --dist --install-prefix"
                ;;
            test)
                opts+=" --dist --without-gpu --valgrind --functional --stress --sanitize --coverage"
                ;;
            bundle)
                opts+=" --dist --source-only-bundle --format --overwrite"
                ;;
            verify)
                opts+=" --dist --from-source --clean --without-gpu"
                ;;
            lint)
                opts+=" --clang-format --clang-tidy --cppcheck --vulture --ruff --licenses --abi --staged --install-hooks"
                ;;
            qa)
                opts+=" --sbom --spdx --sloccount --wide --details"
                ;;
            specs)
                opts+=" --check --matrix --impact --staged --ai-prompt --out"
                ;;
            package)
                opts+=" --debian --ubuntu --fedora --arch --gentoo --opensuse --alpine --distro-version --pkg-version"
                ;;
            profile)
                opts+=" --perf --tracy --freq --out --build-type"
                ;;
            debug)
                opts+=" --renderdoc --gdb --lldb --build-type"
                ;;
            doctor)
                opts+=" --dist --skip-build-checks --dev"
                ;;
            docs)
                opts+=" --serve"
                ;;
        esac
        COMPREPLY=($(compgen -W "$opts" -- "$cur"))
        return 0
    fi

    if [[ "$action" == "docs" ]]; then
        COMPREPLY=($(compgen -W "all mkdocs doxygen sdk desktop tx" -- "$cur"))
        return 0
    fi

    local projects
    projects="$(_ass_manifest_projects) all"
    if [[ "$action" == "lint" || "$action" == "qa" || "$action" == "package" || "$action" == "specs" ]]; then
        projects+=" ass"
    fi
    COMPREPLY=($(compgen -W "$projects" -- "$cur"))
}

complete -F _ass_manage_py manage.py ./manage.py
