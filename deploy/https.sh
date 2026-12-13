#!/bin/bash
# HTTPS для приёма статистики трекера: Caddy (сертификат Let's Encrypt) → бот на 127.0.0.1:$PORT.
# Запускается из update.sh под root, идемпотентно. Итог пишет в /opt/sessia_bot/https_status (его показывает /stats).
set -u
D=/opt/sessia_bot
ST=$D/https_status
HOST=$(tr -d ' \n' < $D/repo/deploy/stats_host)
PORT=47821
say(){ echo "$(date '+%d.%m %H:%M') $*" > $ST; chmod 644 $ST; }
# уже работает — выходим
grep -q " ok$" $ST 2>/dev/null && exit 0
# после неудачи повторяем не чаще раза в 30 мин
[ -f $ST ] && [ -n "$(find $ST -mmin -30)" ] && ! grep -q "ждём сертификат" $ST && exit 0

if ! grep -qs "$HOST" /etc/caddy/Caddyfile; then
  BUSY=$(ss -Hltnp '( sport = :80 or sport = :443 )' 2>/dev/null | grep -v caddy | awk '{print $4, $6}' | head -3)
  if [ -n "$BUSY" ]; then say "порты 80/443 заняты другой программой, ничего не ставил: $BUSY"; exit 0; fi
  if ! command -v caddy >/dev/null; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q caddy >/dev/null 2>&1 || \
      { apt-get update -q >/dev/null 2>&1; DEBIAN_FRONTEND=noninteractive apt-get install -y -q caddy >/dev/null 2>&1; } || \
      { say "не удалось поставить caddy (apt)"; exit 0; }
  fi
  BLOCK="$HOST {
	reverse_proxy 127.0.0.1:$PORT
}"
  if [ ! -s /etc/caddy/Caddyfile ] || grep -q "/usr/share/caddy" /etc/caddy/Caddyfile; then
    # стандартный Caddyfile из пакета (заглушка на :80) — заменяем, копию сохраняем
    [ -f /etc/caddy/Caddyfile ] && cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.orig
    printf '%s\n' "$BLOCK" > /etc/caddy/Caddyfile
  else
    cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak.$(date +%s)
    printf '\n%s\n' "$BLOCK" >> /etc/caddy/Caddyfile
  fi
  if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
  fi
  systemctl enable caddy >/dev/null 2>&1
  systemctl reload caddy 2>/dev/null || systemctl restart caddy
elif ! grep -q "reverse_proxy 127.0.0.1:$PORT" /etc/caddy/Caddyfile; then
  # порт бота сменился (8088 на VPS занят другой программой) — правим прокси
  sed -i "s#reverse_proxy 127.0.0.1:[0-9]*#reverse_proxy 127.0.0.1:$PORT#" /etc/caddy/Caddyfile
  systemctl reload caddy 2>/dev/null || systemctl restart caddy
fi
for i in $(seq 1 12); do
  if [ "$(curl -s -m 5 https://$HOST/ping)" = "ok" ]; then say "https://$HOST ok"; exit 0; fi
  sleep 5
done
R=$(curl -s -m 5 -w ' [%{http_code}]' https://$HOST/ping 2>&1 | head -c 80 | tr '\n' ' ')
L=$(ss -Hltnp "( sport = :$PORT )" 2>/dev/null | awk '{print $4, $6}' | head -2 | tr '\n' ' ')
say "caddy стоит, ждём сертификат или ответ бота (https://$HOST/ping). Ответ: $R; порт $PORT: ${L:-никто не слушает}"
exit 0
