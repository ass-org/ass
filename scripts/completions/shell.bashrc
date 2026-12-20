# to be loaded like: bash --rcfile ass/scripts/completions/shell.bashrc -i
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$SCRIPT_DIR/manage.py.bash"
source "$SCRIPT_DIR/remote.py.bash"
if [ -n "${ASS_PS1:-}" ]; then
    PS1="$ASS_PS1"
elif [ -z "${PS1:-}" ] || [ "$PS1" = '\s-\v\$ ' ]; then
    PS1='\u@\h:\w\$ '
fi
export PS1="(ass-shell) $PS1"
cat <<'HINT'
==============================================================================
 ASS Workspace Shell
------------------------------------------------------------------------------
  * Completion : ass/manage.py <Tab><Tab>
  * Help       : ass/manage.py <subcommand> --help
  * Remote     : ass/remote.py --help (config: ass/meta/remote.local.toml)
  * Docs       : ass/README.md and ass/docs/dev-manual/environment_setup.md
==============================================================================
HINT
