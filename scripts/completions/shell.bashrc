# to be loaded like: bash --rcfile ass/scripts/completions/shell.bashrc -i
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

[ -f "$HOME/.bashrc" ] && source "$HOME/.bashrc"
source "$SCRIPT_DIR/manage.py.bash"
source "$SCRIPT_DIR/remote.py.bash"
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
