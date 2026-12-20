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

# Bash completion for ass/remote.py

_ass_remote_hosts() {
    "${COMP_WORDS[0]}" _complete hosts 2>/dev/null
}

_ass_remote_projects() {
    "${COMP_WORDS[0]}" _complete projects 2>/dev/null
}

_ass_remote_py() {
    local cur prev words cword
    _init_completion 2>/dev/null || {
        cur="${COMP_WORDS[COMP_CWORD]}"
        prev="${COMP_WORDS[COMP_CWORD-1]}"
        words=("${COMP_WORDS[@]}")
        cword=$COMP_CWORD
    }

    local subcmds="build bundle clean clean-build cmd docs doctor fetch-artifacts fetch-captures functional-test install lint package profile qa setup sync test verify"
    local global_opts="-h --help --config -v --verbose --parallel"

    case "$prev" in
        --exclude-projects)
            COMPREPLY=($(compgen -W "$(_ass_remote_projects)" -- "$cur"))
            return 0
            ;;
        --config)
            COMPREPLY=($(compgen -f -- "$cur"))
            return 0
            ;;
        --dist)
            COMPREPLY=($(compgen -W "portable installer distro" -- "$cur"))
            return 0
            ;;
        --build-type)
            COMPREPLY=($(compgen -W "Debug RelWithDebInfo" -- "$cur"))
            return 0
            ;;
    esac

    local host=""
    local subcmd=""
    local i=1
    while ((i < cword)); do
        case "${words[i]}" in
            --config)
                ((i += 2))
                continue
                ;;
            -h|--help|-v|--verbose|--parallel)
                ((i++))
                continue
                ;;
            *)
                if [[ -z "$host" ]]; then
                    host="${words[i]}"
                elif [[ -z "$subcmd" ]]; then
                    subcmd="${words[i]}"
                    break
                fi
                ((i++))
                ;;
        esac
    done

    if [[ -z "$host" ]]; then
        if [[ "$cur" == -* ]]; then
            COMPREPLY=($(compgen -W "$global_opts" -- "$cur"))
        else
            COMPREPLY=($(compgen -W "$(_ass_remote_hosts) all list" -- "$cur"))
        fi
        return 0
    fi

    if [[ "$host" == "list" ]]; then
        return 0
    fi

    if [[ -z "$subcmd" ]]; then
        if [[ "$cur" == -* ]]; then
            COMPREPLY=($(compgen -W "$global_opts" -- "$cur"))
        else
            COMPREPLY=($(compgen -W "$subcmds" -- "$cur"))
        fi
        return 0
    fi

    if [[ "$cur" == -* ]]; then
        local opts="-h --help"
        case "$subcmd" in
            sync)
                opts+=" --exclude-projects"
                ;;
            build|bundle|clean|docs|doctor|install|lint|setup|test)
                opts+=" --gui --timeout --dist --from-source --build-type"
                ;;
            profile)
                opts+=" --gui --timeout --dist --build-type --perf --tracy --freq --out"
                ;;
            qa)
                opts+=" --gui --timeout --dist --from-source --build-type --sbom --spdx --sloccount --wide --details"
                ;;
            package)
                opts+=" --gui --timeout --dist --from-source --build-type --debian --ubuntu --fedora --arch --gentoo --opensuse --alpine --distro-version --pkg-version"
                ;;
            verify|clean-build)
                opts+=" --dist --from-source --build-type --fetch"
                ;;
            functional-test)
                opts+=" --no-fetch"
                ;;
        esac
        COMPREPLY=($(compgen -W "$opts" -- "$cur"))
        return 0
    fi

    if [[ "$subcmd" == "sync" ]]; then
        COMPREPLY=($(compgen -W "$(_ass_remote_projects) all" -- "$cur"))
        return 0
    fi

    if [[ "$subcmd" != "cmd" && "$subcmd" != "fetch-artifacts" && "$subcmd" != "fetch-captures" && "$subcmd" != "functional-test" ]]; then
        COMPREPLY=($(compgen -W "$(_ass_remote_projects) all" -- "$cur"))
    fi
}

complete -F _ass_remote_py remote.py ./remote.py
