#!/usr/bin/env bash
set -euo pipefail
umask 077

CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
script=$PWD/scripts/dev.sh
state_dir=$PWD/data/dev
pid_file=$state_dir/supervisor.pid
venv=$PWD/.venv/bin

usage() {
    cat <<'EOF'
用法 / Usage: scripts/dev.sh <start|stop|restart|status|logs|help>

  start                         迁移、初始化并启动 / Migrate, initialize, and start
  stop                          停止开发进程 / Stop development processes
  restart                       重启开发进程 / Restart development processes
  status                        查看运行状态 / Show running status
  logs [-f] [api|worker|web|manager]
                                查看开发日志 / Show development logs

使用配置中的 PostgreSQL 和 Redis。日志位于 data/dev/。
Uses the configured PostgreSQL and Redis. Logs are in data/dev/.
EOF
}

process_start_time() {
    local stat fields
    { IFS= read -r stat < "/proc/$1/stat"; } 2>/dev/null || return 1
    # The command name in parentheses can contain spaces and parentheses.
    read -r -a fields <<< "${stat##*) }"
    [[ ${fields[0]} != Z ]] || return 1
    printf '%s\n' "${fields[19]}"
}

supervisor_pid() {
    local pid started
    { read -r pid started < "$pid_file"; } 2>/dev/null || return 1
    [[ $pid =~ ^[0-9]+$ && -n $started && $(process_start_time "$pid") == "$started" ]] || return 1
    printf '%s\n' "$pid"
}

supervise() {
    local -a children=()
    local child result=0
    # Job control gives each service and its descendants a separate process group.
    set -m
    cleanup() {
        trap '' TERM INT
        for child in "${children[@]}"; do
            kill -TERM -- "-$child" 2>/dev/null || true
        done
        for child in "${children[@]}"; do
            wait "$child" 2>/dev/null || true
        done
        rm -f -- "$pid_file"
    }
    trap cleanup EXIT
    trap 'exit 0' TERM INT

    printf '%s %s\n' "$BASHPID" "$(process_start_time "$$")" > "$pid_file.tmp"
    mv -f -- "$pid_file.tmp" "$pid_file"

    "$venv/modeldock-worker" >> "$state_dir/worker.log" 2>&1 &
    children+=("$!")
    "$venv/modeldock-api" >> "$state_dir/api.log" 2>&1 &
    children+=("$!")
    npm run dev --prefix web -- --host 127.0.0.1 >> "$state_dir/web.log" 2>&1 &
    children+=("$!")

    wait -n "${children[@]}" || result=$?
    printf '开发进程退出（状态 %s），正在停止其余进程。 / A development service exited (%s); stopping the others.\n' "$result" "$result"
}

stop_dev() {
    local pid deadline
    if ! pid=$(supervisor_pid); then
        printf '%s\n' '开发服务已停止。 / Development services are stopped.'
        return 0
    fi
    kill -TERM "$pid"
    deadline=$((SECONDS + 40))
    while supervisor_pid >/dev/null; do
        if (( SECONDS >= deadline )); then
            printf '%s\n' '等待停止超时，请查看日志。 / Stop timed out. Check the logs.' >&2
            return 1
        fi
        sleep 0.2
    done
    printf '%s\n' '开发服务已停止。 / Development services are stopped.'
}

start_dev() {
    local ports launcher deadline
    if supervisor_pid >/dev/null; then
        printf '%s\n' '开发服务已在运行。 / Development services are already running.'
        return 0
    fi
    if [[ ! -x $venv/modeldock-api || ! -x web/node_modules/.bin/vite ]] || ! command -v npm >/dev/null; then
        printf '%s\n' '请先按 README 安装开发依赖。 / Install the development dependencies from the README first.' >&2
        return 1
    fi

    ports=$("$venv/python" - <<'PY'
import os
import socket

from dotenv import dotenv_values
from modeldock.config import get_settings

api_port = get_settings().port
web_port = int(os.getenv("MODELDock_WEB_PORT") or dotenv_values(".env").get("MODELDock_WEB_PORT") or 5173)
if not 1 <= web_port <= 65535 or web_port == api_port:
    raise SystemExit("API 和 Web 需要不同的有效端口。 / API and Web require distinct valid ports.")
for host, port in [("0.0.0.0", api_port), ("127.0.0.1", web_port)]:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError as error:
            raise SystemExit(f"端口 {port} 不可用 / Port {port} unavailable: {error}") from None
print(api_port, web_port)
PY
    ) || return 1
    read -r MODELDock_PORT MODELDock_WEB_PORT <<< "$ports"
    export MODELDock_PORT MODELDock_WEB_PORT

    if ! ("$venv/alembic" upgrade head && "$venv/modeldock-init") >> "$state_dir/manager.log" 2>&1; then
        printf '%s\n' '数据库准备失败，请查看 logs manager。 / Database setup failed. See logs manager.' >&2
        return 1
    fi

    setsid "$script" __supervise </dev/null >> "$state_dir/manager.log" 2>&1 8>&- &
    launcher=$!
    deadline=$((SECONDS + 30))
    while kill -0 "$launcher" 2>/dev/null; do
        if curl --noproxy '*' --fail --silent --max-time 1 \
            "http://127.0.0.1:$MODELDock_WEB_PORT/health/ready" >/dev/null; then
            printf '工作台 / Console: http://127.0.0.1:%s\nAPI: http://127.0.0.1:%s\n' "$MODELDock_WEB_PORT" "$MODELDock_PORT"
            return 0
        fi
        (( SECONDS < deadline )) || break
        sleep 0.2
    done
    printf '%s\n' '开发服务启动失败，请查看 logs。 / Development startup failed. See logs.' >&2
    stop_dev >&2
    return 1
}

action=${1:-help}
case "$action" in
    help|-h|--help) usage ;;
    __supervise) supervise ;;
    start|stop|restart)
        if (( $# != 1 )); then usage >&2; exit 2; fi
        mkdir -p -- "$state_dir"
        exec 8> "$state_dir/control.lock"
        flock 8
        case "$action" in
            start) start_dev ;;
            stop) stop_dev ;;
            restart) stop_dev && start_dev ;;
        esac
        ;;
    status)
        if (( $# != 1 )); then usage >&2; exit 2; fi
        if pid=$(supervisor_pid); then
            printf '开发服务管理进程运行中 / Development supervisor is running (PID %s)\n' "$pid"
        else
            printf '%s\n' '开发服务已停止。 / Development services are stopped.'
            exit 1
        fi
        ;;
    logs)
        shift
        options=(-n 100)
        if [[ ${1:-} == -f ]]; then options+=(-f); shift; fi
        if (( $# > 1 )); then usage >&2; exit 2; fi
        case "${1:-all}" in
            all) files=("$state_dir"/*.log) ;;
            api|worker|web|manager) files=("$state_dir/$1.log") ;;
            *) usage >&2; exit 2 ;;
        esac
        if [[ ! -f ${files[0]} ]]; then
            printf '%s\n' '暂无开发日志。 / No development logs are available.' >&2
            exit 1
        fi
        exec tail "${options[@]}" -- "${files[@]}"
        ;;
    *) usage >&2; exit 2 ;;
esac
