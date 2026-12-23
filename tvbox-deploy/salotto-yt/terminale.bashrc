# Shell del terminale aperto dal menu TvBoxEight.
[ -f ~/.bashrc ] && . ~/.bashrc
bind -x '"\e[5000~": exit'
echo "Terminale del mini PC (utente $USER, $(hostname -I | cut -d' ' -f1))."
echo "Per tornare alla TV: tasto Indietro del telecomando al prompt, oppure scrivi exit."
echo
