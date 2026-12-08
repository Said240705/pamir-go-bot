#!/usr/bin/env bash
# Pamir Go — включение Mini App на своём сервере.
#
# Запуск (после install.sh):
#   curl -fsSL https://raw.githubusercontent.com/Said240705/pamir-go-bot/main/webapp.sh | sudo bash
#
# Что делает:
#   - один раз спрашивает имя на DuckDNS и токен DuckDNS (хранятся только на сервере, доступ только root);
#   - направляет имя.duckdns.org на IP этого сервера;
#   - ставит Caddy с модулем DuckDNS: он сам получает и продлевает бесплатный HTTPS-сертификат
#     через DNS, поэтому порты 80/443, занятые VPN, не мешают;
#   - выбирает свободный порт: 443, если он свободен, иначе 8443 и т.д.;
#   - прописывает WEBAPP_URL боту и перезапускает его. Бот сам ставит кнопку «Pamir Go» в меню чата.
set -euo pipefail

BASE=/opt/pamirgo
ENV_FILE="$BASE/.env"
CADDY_DIR="$BASE/caddy"
CADDY_BIN="$BASE/bin/caddy"
SERVICE=pamirgo-web

die() { echo "Ошибка: $*" >&2; exit 1; }
say() { echo "==> $*"; }

[ "$(id -u)" -eq 0 ] || die "запустите через sudo"
[ -f "$ENV_FILE" ] || die "сначала установите бота командой install.sh"
command -v ss >/dev/null || apt-get install -y -qq iproute2 >/dev/null

env_get() { grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2- || true; }
env_set() {
  if grep -qE "^$1=" "$ENV_FILE"; then sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"; else echo "$1=$2" >> "$ENV_FILE"; fi
}
port_busy() { ss -Hltn "( sport = :$1 )" | grep -q .; }

mkdir -p "$CADDY_DIR" "$BASE/bin"
chmod 700 "$CADDY_DIR"

# ---------- DuckDNS ----------
SECRETS="$CADDY_DIR/duckdns.env"
if [ -f "$SECRETS" ]; then
  # shellcheck disable=SC1090
  . "$SECRETS"
  say "Беру сохранённые данные DuckDNS: $DUCKDNS_NAME.duckdns.org"
else
  [ -r /dev/tty ] || die "нужен интерактивный терминал"
  read -r -p "Имя на DuckDNS (только то, что до .duckdns.org, например pamirgo): " DUCKDNS_NAME < /dev/tty
  DUCKDNS_NAME="${DUCKDNS_NAME%%.duckdns.org}"
  [[ "$DUCKDNS_NAME" =~ ^[a-z0-9-]+$ ]] || die "имя может содержать только латинские буквы, цифры и дефис"
  read -r -s -p "Токен DuckDNS (вставьте и нажмите Enter, символы не отображаются): " DUCKDNS_TOKEN < /dev/tty
  echo
  [[ "$DUCKDNS_TOKEN" =~ ^[0-9a-f-]{36}$ ]] || die "токен не похож на токен DuckDNS (36 символов вида xxxxxxxx-xxxx-...)"
  printf 'DUCKDNS_NAME=%s\nDUCKDNS_TOKEN=%s\n' "$DUCKDNS_NAME" "$DUCKDNS_TOKEN" > "$SECRETS"
  chmod 600 "$SECRETS"
fi
DOMAIN="$DUCKDNS_NAME.duckdns.org"

say "Направляю $DOMAIN на этот сервер"
answer=$(curl -fsS "https://www.duckdns.org/update?domains=$DUCKDNS_NAME&token=$DUCKDNS_TOKEN&ip=" || true)
if [ "$answer" != "OK" ]; then
  rm -f "$SECRETS"
  die "DuckDNS не принял имя или токен. Проверьте их на duckdns.org и запустите команду ещё раз."
fi

# ---------- порты ----------
systemctl stop "$SERVICE" 2>/dev/null || true   # чтобы свой же Caddy не считался «занятым»
PUBLIC_PORT=""
for p in 443 8443 2053 2083 2087 2096; do
  if ! port_busy "$p"; then PUBLIC_PORT=$p; break; fi
done
[ -n "$PUBLIC_PORT" ] || die "нет свободного порта для HTTPS (443, 8443, 2053, 2083, 2087, 2096 заняты)"

LOCAL_PORT=$(env_get WEBAPP_PORT)
if [ -z "$LOCAL_PORT" ]; then
  for p in 8080 8081 8088 18080; do
    if ! port_busy "$p"; then LOCAL_PORT=$p; break; fi
  done
  [ -n "$LOCAL_PORT" ] || die "нет свободного локального порта для приложения"
fi
say "HTTPS-порт: $PUBLIC_PORT, внутренний порт приложения: $LOCAL_PORT"

# ---------- Caddy ----------
if [ ! -x "$CADDY_BIN" ]; then
  arch=$(dpkg --print-architecture)
  case "$arch" in amd64|arm64) ;; *) die "архитектура $arch не поддерживается" ;; esac
  say "Скачиваю Caddy с модулем DuckDNS (около 40 МБ)"
  curl -fsSL "https://caddyserver.com/api/download?os=linux&arch=$arch&p=github.com%2Fcaddy-dns%2Fduckdns" -o "$CADDY_BIN.tmp"
  chmod 755 "$CADDY_BIN.tmp"
  mv "$CADDY_BIN.tmp" "$CADDY_BIN"
fi
"$CADDY_BIN" list-modules 2>/dev/null | grep -q "dns.providers.duckdns" || die "в Caddy нет модуля DuckDNS — удалите $CADDY_BIN и запустите снова"

if [ "$PUBLIC_PORT" = 443 ]; then SITE="https://$DOMAIN"; else SITE="https://$DOMAIN:$PUBLIC_PORT"; fi

cat > "$CADDY_DIR/Caddyfile" <<EOF
{
	# Порт 80 не трогаем (может быть занят VPN): сертификат получаем через DNS DuckDNS.
	auto_https disable_redirects
	admin off
	storage file_system $CADDY_DIR/data
}

$SITE {
	tls {
		dns duckdns {env.DUCKDNS_TOKEN}
		resolvers 1.1.1.1 8.8.8.8
	}
	encode gzip
	reverse_proxy 127.0.0.1:$LOCAL_PORT
}
EOF
"$CADDY_BIN" fmt --overwrite "$CADDY_DIR/Caddyfile" >/dev/null 2>&1 || true
XDG_DATA_HOME="$CADDY_DIR" XDG_CONFIG_HOME="$CADDY_DIR" DUCKDNS_TOKEN="$DUCKDNS_TOKEN" \
  "$CADDY_BIN" validate --config "$CADDY_DIR/Caddyfile" --adapter caddyfile >/dev/null \
  || die "Caddy не принял настройки"
chown -R pamirgo:pamirgo "$CADDY_DIR"
chmod 600 "$SECRETS"

cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=Pamir Go Mini App (Caddy HTTPS)
After=network-online.target
Wants=network-online.target

[Service]
User=pamirgo
Group=pamirgo
EnvironmentFile=$SECRETS
Environment=XDG_DATA_HOME=$CADDY_DIR XDG_CONFIG_HOME=$CADDY_DIR
ExecStart=$CADDY_BIN run --config $CADDY_DIR/Caddyfile --adapter caddyfile
Restart=always
RestartSec=5
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$CADDY_DIR
MemoryMax=200M

[Install]
WantedBy=multi-user.target
EOF

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  say "Открываю порт $PUBLIC_PORT в фаерволе ufw"
  ufw allow "$PUBLIC_PORT/tcp" >/dev/null
fi

# ---------- бот ----------
env_set WEBAPP_URL "$SITE"
env_set WEBAPP_PORT "$LOCAL_PORT"

systemctl daemon-reload
systemctl enable -q "$SERVICE"
systemctl restart "$SERVICE"
systemctl restart pamirgo

say "Жду HTTPS-сертификат (обычно до 2 минут)"
ok=""
for _ in $(seq 1 36); do
  if curl -fsS --max-time 5 "$SITE/healthz" >/dev/null 2>&1; then ok=1; break; fi
  sleep 5
done

if [ -n "$ok" ]; then
  cat <<EOF

✅ Mini App работает: $SITE
   Откройте чат с ботом в Telegram — слева от поля ввода появилась кнопка «Pamir Go».
   Если кнопки нет, закройте и снова откройте чат.

   Журнал HTTPS:  journalctl -u $SERVICE -n 50 --no-pager
EOF
else
  cat <<EOF

⚠️  Сайт пока не отвечает по HTTPS. Пришлите в чат вывод команды:
   journalctl -u $SERVICE -n 40 --no-pager
EOF
  exit 1
fi
