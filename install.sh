#!/usr/bin/env bash
# Установка и обновление бота Pamir Go на Ubuntu/Debian-сервере.
#
# Установка или обновление (одна команда):
#   curl -fsSL https://raw.githubusercontent.com/Said240705/pamir-go-bot/main/install.sh | sudo bash
#
# Скрипт:
#   - ставит Python 3.12 отдельно от системы (через uv), системный Python не трогает;
#   - скачивает код в /opt/pamirgo, при повторном запуске обновляет его;
#   - один раз спрашивает токен бота и хранит его в /opt/pamirgo/.env (доступ только root);
#   - запускает бота как службу systemd "pamirgo" с автозапуском после перезагрузки.
# VPN и другие службы на сервере не затрагиваются.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/Said240705/pamir-go-bot.git}"
BRANCH="${BRANCH:-main}"
APP_DIR=/opt/pamirgo
SRC_DIR="$APP_DIR/app"
DATA_DIR="$APP_DIR/data"
ENV_FILE="$APP_DIR/.env"
SERVICE=pamirgo
DEFAULT_ADMIN_IDS="8611932242"

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mОшибка: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "запустите через sudo (или под root)"
command -v systemctl >/dev/null || die "нужна система с systemd (Ubuntu/Debian)"

say "Устанавливаю нужные пакеты (git, curl)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git curl ca-certificates >/dev/null

say "Готовлю папки и пользователя pamirgo"
id -u "$SERVICE" >/dev/null 2>&1 || useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin "$SERVICE"
mkdir -p "$APP_DIR" "$DATA_DIR" "$APP_DIR/bin"

say "Скачиваю код бота"
if [ -d "$SRC_DIR/.git" ]; then
    git -C "$SRC_DIR" fetch -q --depth 1 origin "$BRANCH"
    git -C "$SRC_DIR" reset -q --hard FETCH_HEAD
else
    rm -rf "$SRC_DIR"
    git clone -q --depth 1 --branch "$BRANCH" "$REPO_URL" "$SRC_DIR" \
        || die "не удалось скачать код. Репозиторий должен быть Public."
fi

say "Ставлю Python 3.12 и библиотеки (1–2 минуты)"
export UV_INSTALL_DIR="$APP_DIR/bin" UV_NO_MODIFY_PATH=1
export UV_PYTHON_INSTALL_DIR="$APP_DIR/python" UV_CACHE_DIR="$APP_DIR/.cache"
if [ ! -x "$APP_DIR/bin/uv" ]; then
    curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
fi
UV="$APP_DIR/bin/uv"
"$UV" venv -q --allow-existing --python 3.12 "$APP_DIR/venv"
"$UV" pip install -q --python "$APP_DIR/venv/bin/python" -r "$SRC_DIR/requirements.txt"

if [ ! -f "$ENV_FILE" ]; then
    say "Настройка бота"
    echo "Вставьте токен бота от @BotFather (символы не будут видны) и нажмите Enter:"
    read -rs BOT_TOKEN </dev/tty
    echo
    BOT_TOKEN="$(printf '%s' "$BOT_TOKEN" | tr -d '[:space:]')"
    [[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || die "это не похоже на токен. Запустите команду ещё раз."
    echo "Telegram ID админов через запятую [Enter = $DEFAULT_ADMIN_IDS]:"
    read -r ADMIN_IDS </dev/tty || true
    ADMIN_IDS="${ADMIN_IDS:-$DEFAULT_ADMIN_IDS}"
    umask 077
    cat > "$ENV_FILE" <<EOF
BOT_TOKEN=$BOT_TOKEN
ADMIN_IDS=$ADMIN_IDS
DATABASE_URL=sqlite+aiosqlite:///$DATA_DIR/bot.db
EOF
    umask 022
    unset BOT_TOKEN
else
    say "Настройки уже есть ($ENV_FILE) — оставляю как есть"
fi
chown root:root "$ENV_FILE"
chmod 600 "$ENV_FILE"
chown -R "$SERVICE:$SERVICE" "$DATA_DIR"

say "Создаю службу $SERVICE"
cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=Pamir Go Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
User=$SERVICE
Group=$SERVICE
WorkingDirectory=$SRC_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$APP_DIR/venv/bin/python -m pamirgo
Restart=always
RestartSec=5
MemoryMax=300M
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA_DIR

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable -q "$SERVICE"
systemctl restart "$SERVICE"
sleep 6

if systemctl is-active -q "$SERVICE"; then
    say "Готово! Бот запущен ✅"
    journalctl -u "$SERVICE" -n 5 --no-pager -o cat || true
    cat <<'EOF'

Полезные команды:
  Логи бота:          journalctl -u pamirgo -n 50 --no-pager
  Перезапуск:         systemctl restart pamirgo
  Обновить бота:      та же команда установки ещё раз
  Сменить токен:      rm /opt/pamirgo/.env и команда установки ещё раз
EOF
else
    journalctl -u "$SERVICE" -n 30 --no-pager -o cat || true
    die "бот не запустился. Пришлите скриншот текста выше."
fi
