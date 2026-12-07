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
    # Give tmux command text as data. A trailing semicolon in a command
    # argument would otherwise be parsed as a tmux command separator.
    printf '%s' "$1" | tm load-buffer -b mc-command -
    tm paste-buffer -d -b mc-command -t "$target:" \; send-keys -t "$target:" Enter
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

follow_logs() (
    command -v tail >/dev/null || fail 'tail is missing from PATH'
    tail -n 100 -F -- logs/latest.log &
    tail_pid=$!
    # SSH stdin stays open for the life of the log subscription.
    trap 'kill "$tail_pid" 2>/dev/null || true; wait "$tail_pid" 2>/dev/null || true' EXIT
    trap 'exit 0' HUP INT TERM
    while IFS= read -r _; do :; done
)

catalog() {
    local log=logs/latest.log file_id size current_id line stream reader
    local page=1 next total=0 complete=0 bytes=0
    local header='NeoEssentials Help \(Page ([0-9]{1,3})/([0-9]{1,3})\)'
    local footer='Use /help ([0-9]{1,3}) for the next page, or /help <command> for details\.$'
    running || fail 'Managed server is stopped'
    read -r file_id size < <(stat -Lc '%d:%i %s' -- "$log" 2>/dev/null) ||
        fail 'Minecraft log is not ready'
    send help
    # Follow the same snapshot between pages so fast replies are never lost.
    exec {stream}< <(exec timeout 22s tail -c "+$((size + 1))" -f -s 0.1 -- "$log" 2>/dev/null 9>&-)
    reader=$!
    while IFS= read -r -t 4 -u "$stream" line; do
        bytes=$((bytes + ${#line} + 1))
        (( bytes <= 262144 )) || break
        printf '%s\n' "$line"
        [[ $line == *'[Server thread/INFO]'* ]] || continue
        if [[ $line =~ $header && ${BASH_REMATCH[1]} == "$page" ]]; then
            total=$((10#${BASH_REMATCH[2]}))
        elif (( total > 0 )) && [[ $line =~ $footer ]]; then
            if (( page == total )); then
                complete=1
                break
            fi
            next=$((10#${BASH_REMATCH[1]}))
            if (( next == page + 1 )); then
                page=$next
                total=0
                send "help $page"
            fi
        fi
    done
    exec {stream}<&-
    kill "$reader" 2>/dev/null || true
    wait "$reader" 2>/dev/null || true
    if (( (total > 0 || page > 1) && ! complete )); then
        fail 'Minecraft help pagination was interrupted; try again'
    fi
    current_id=$(stat -Lc '%d:%i' -- "$log" 2>/dev/null) || fail 'Minecraft log is not ready'
    [[ $file_id == "$current_id" ]] || fail 'Minecraft log rotated during help; try again'
}

suggest() {
    local id prefix response attempt
    read -r id prefix || fail 'Expected a completion request'
    [[ $id =~ ^[a-f0-9]{32}$ && $prefix =~ ^[A-Za-z0-9_-]+$ && ${#prefix} -le 8192 ]] ||
        fail 'Invalid completion request'
    [[ -f mods/mcclient-completion.jar ]] || fail 'Completion mod is not installed'
    running || fail 'Managed server is stopped'
    mkdir -p -m 700 -- .mcclient-suggestions
    response=".mcclient-suggestions/$id"
    touch -- "$response.request"
    trap "rm -f -- $response.request $response $response.tmp" EXIT
    send "mcclient_complete $id $prefix"
    # Release the console lock while Brigadier computes suggestions.
    exec 9>&-
    for ((attempt = 0; attempt < 40; attempt++)); do
        if [[ -f $response ]]; then
            cat -- "$response"
            return
        fi
        sleep 0.1
    done
    fail 'No response from the completion mod'
}

[[ $# == 1 ]] || fail 'Usage: serverctl.sh status|logs|logs-live|catalog|suggest|start|stop|restart|command'
case "$1" in
    status|start|stop|restart|command|catalog|suggest)
        command -v tmux >/dev/null || fail 'tmux is missing from PATH'
        ;;
esac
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
    logs-live)
        follow_logs
        ;;
    start|stop|restart|command|catalog|suggest)
        if [[ $1 == command ]]; then
            IFS= read -r command || fail 'Expected one command line on stdin'
            [[ -n ${command//[[:space:]]/} && ! $command =~ [[:cntrl:]] ]] ||
                fail 'Expected a nonempty command without control characters'
        fi
        umask 077
        exec 9>.serverctl.lock
        command -v flock >/dev/null || fail 'flock is missing from PATH'
        flock -x -w 8 9 || fail 'Another server operation is in progress. Try again shortly.'
        case "$1" in
            start) start ;;
            stop) stop ;;
            restart) stop && start ;;
            catalog) catalog ;;
            suggest) suggest ;;
            command)
                running || fail 'Managed server is stopped'
                send "$command"
                echo 'command sent'
                ;;
        esac
        ;;
    *) fail 'Unknown action' ;;
esac
