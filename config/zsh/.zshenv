typeset -U PATH path
path=(
    "$HOME/.local/bin"
    "$HOME/.cargo/bin"
    "$HOME/.local/share/pnpm/bin"
    "$path[@]"
)

export PATH
