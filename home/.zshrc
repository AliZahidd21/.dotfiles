export ZSH="$HOME/.oh-my-zsh"

# Use Starship if installed; otherwise fall back cleanly to a minimal Oh-My-Zsh prompt
if command -v starship >/dev/null 2>&1; then
    ZSH_THEME=""
else
    ZSH_THEME="minimal"
fi

plugins=(
    git
    zsh-autosuggestions
    zsh-syntax-highlighting
)

source $ZSH/oh-my-zsh.sh

# Initialize Starship prompt when available
if command -v starship >/dev/null 2>&1; then
    eval "$(starship init zsh)"
fi

# Random Pokemon sprite paired with minimal dark fastfetch
if [[ -o interactive ]]; then
    pokemon-colorscripts --no-title -s -r | fastfetch -c "$HOME/.config/fastfetch/config-minimal.jsonc" --logo-type file-raw --logo-height 10 --logo-width 5 --logo -
fi

# Modern file listing aliases
if command -v eza >/dev/null 2>&1; then
    alias ls='eza --icons --group-directories-first'
    alias l='eza -l --icons --group-directories-first'
    alias la='eza -a --icons --group-directories-first'
    alias lla='eza -la --icons --group-directories-first'
    alias lt='eza --tree --icons --level=2'
else
    alias ls='lsd'
    alias l='ls -l'
    alias la='ls -a'
    alias lla='ls -la'
    alias lt='ls --tree'
fi

if command -v batcat >/dev/null 2>&1; then
    alias cat='batcat --paging=never --theme=base16'
elif command -v bat >/dev/null 2>&1; then
    alias cat='bat --paging=never --theme=base16'
fi

# >>> juliaup initialize >>>

# !! Contents within this block are managed by juliaup !!

path=('/home/alii/.juliaup/bin' $path)
export PATH

# <<< juliaup initialize <<<
export PATH="$HOME/.cargo/bin:$PATH"

. "$HOME/.local/bin/env"

# Added by Antigravity CLI installer
export PATH="/home/alii/.local/bin:$PATH"
export PATH="$PATH:$HOME/flutter/bin"

export PATH=$PATH:/home/alii/.spicetify
