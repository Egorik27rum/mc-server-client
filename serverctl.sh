#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
socket=mc-server-client
session=mc-server
target="=$session"
stop_timeout=${MC_STOP_TIMEOUT:-120}

tm() { tmux -L "$socket" -f /dev/null "$@"; }
running() { tm has-session -t "$target" 2>/dev/null; }
fail() { printf '%s\n' "$*" >&2; exit 1; }

# Detect Java already launched directly from this server directory.
unmanaged() {
    local proc name
    for proc in /proc/[0-9]*; do
        if { read -r name < "$proc/comm"; } 2>/dev/null &&
            [[ $name == java && $(readlink "$proc/cwd" 2>/dev/null) == "$PWD" ]]; then
            return 0
        fi
    done
    return 1
}

start() {
    if running; then
        echo 'already running'
        return
    fi
    if unmanaged; then fail 'Java is already running outside the managed tmux session'; fi
    [[ -r start.sh ]] || fail 'start.sh is missing or unreadable'
    # Multiple command arguments tell tmux to execute directly, without a login shell.
    tm new-session -d -s "$session" -c "$PWD" "$(command -v bash)" ./start.sh nogui 9>&-
    echo 'launch requested'
}

send() {
    tm send-keys -t "$target:" -l -- "$1" \; send-keys -t "$target:" Enter
}

stop() {
    if ! running; then
        if unmanaged; then fail 'Java is running outside the managed tmux session'; fi
        echo 'already stopped'
        return
    fi
    [[ $stop_timeout =~ ^[1-9][0-9]{0,4}$ ]] || fail 'Invalid MC_STOP_TIMEOUT'
    send stop
    local second
    for ((second = 0; second < stop_timeout; second++)); do
        if ! running && ! unmanaged; then
            echo 'stopped'
            return
        fi
        sleep 1
    done
    if ! running && ! unmanaged; then
        echo 'stopped'
        return
    fi
    fail 'Stop timed out. The process was left alone so world saving can finish.'
}

[[ $# == 1 ]] || fail 'Usage: serverctl.sh status|logs|start|stop|restart|command'
case "$1" in
    status)
        if running; then echo running
        elif unmanaged; then echo unmanaged
        else echo stopped
        fi
        ;;
    logs)
        # Follow the name so reconnects and Minecraft log rotation work.
        exec tail -n 100 -F -- logs/latest.log
        ;;
    start|stop|restart|command)
        if [[ $1 == command ]]; then
            IFS= read -r command || fail 'Expected one command line on stdin'
            [[ -n ${command//[[:space:]]/} && ! $command =~ [[:cntrl:]] ]] ||
                fail 'Expected a nonempty command without control characters'
        fi
        umask 077
        exec 9>.serverctl.lock
        flock -x 9
        case "$1" in
            start) start ;;
            stop) stop ;;
            restart) stop && start ;;
            command)
                running || fail 'Managed server is stopped'
                send "$command"
                echo 'command sent'
                ;;
        esac
        ;;
    *) fail 'Unknown action' ;;
esac
