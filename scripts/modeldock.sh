#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
用法 / Usage: scripts/modeldock.sh <start|stop|restart|status|logs|help>

  start                构建并启动 / Build and start in the background
  stop                 停止服务 / Stop services
  restart              使用现有镜像重启 / Restart without rebuilding images
  status               查看全部容器状态 / Show all container states
  logs [OPTIONS] [SERVICE...]
                       查看日志，默认最近 100 行 / Show logs, defaulting to the last 100 lines
  help                 显示帮助 / Show help

日志示例 / Logs example: scripts/modeldock.sh logs -f api worker
EOF
}

action=${1:-help}
case "$action" in
    help|-h|--help)
        usage
        exit 0
        ;;
    start|stop|restart|status)
        if (( $# != 1 )); then
            usage >&2
            exit 2
        fi
        ;;
    logs) ;;
    *)
        printf '未知命令 / Unknown command: %s\n' "$action" >&2
        usage >&2
        exit 2
        ;;
esac
shift

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if ! docker compose version >/dev/null 2>&1; then
    printf '%s\n' '需要 Docker 和 Compose v2 / Docker and Compose v2 are required.' >&2
    exit 1
fi
if [[ ! -f .env ]]; then
    printf '%s\n' '请将 .env.example 复制为 .env 并配置管理员密码。 / Copy .env.example to .env and set the admin password.' >&2
    exit 1
fi

case "$action" in
    start)   exec docker compose up --build -d ;;
    stop)    exec docker compose stop ;;
    restart)
        docker compose stop
        exec docker compose up -d --no-build
        ;;
    status)  exec docker compose ps -a ;;
    logs)    exec docker compose logs --tail=100 "$@" ;;
esac
