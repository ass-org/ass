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

    local actions="doctor setup tree version clean build test codesign install bundle verify lint docs qa package"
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
                opts+=" --dist --from-source --repos-only"
                ;;
            build|install|codesign|clean|version)
                opts+=" --dist --install-prefix"
                ;;
            test)
                opts+=" --dist --without-gpu --valgrind --functional --stress"
                ;;
            bundle)
                opts+=" --dist --source-only-bundle --format --overwrite"
                ;;
            verify)
                opts+=" --dist --from-source --clean --without-gpu"
                ;;
            lint)
                opts+=" --clang-format --clang-tidy --cppcheck --vulture --licenses --staged --install-hooks"
                ;;
            qa)
                opts+=" --sbom --spdx --sloccount --wide --details"
                ;;
            package)
                opts+=" --debian --ubuntu --fedora --arch --gentoo --opensuse --alpine --distro-version --pkg-version"
                ;;
            doctor)
                opts+=" --dist --skip-build-checks"
                ;;
        esac
        COMPREPLY=($(compgen -W "$opts" -- "$cur"))
        return 0
    fi

    local projects
    projects="$(_ass_manifest_projects) all"
    if [[ "$action" == "lint" || "$action" == "qa" || "$action" == "package" ]]; then
        projects+=" ass"
    fi
    COMPREPLY=($(compgen -W "$projects" -- "$cur"))
}

complete -F _ass_manage_py manage.py ./manage.py
