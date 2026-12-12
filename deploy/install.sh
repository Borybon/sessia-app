#!/bin/bash
# Однократная установка на VPS (под root): sudo bash install.sh <BOT_TOKEN>
set -euo pipefail
TOKEN="${1:?нужен токен бота}"
D=/opt/sessia_bot
id sessiabot >/dev/null 2>&1 || useradd -r -m -d $D -s /usr/sbin/nologin sessiabot
apt-get install -y -q git python3-venv >/dev/null
[ -d $D/repo/.git ] || sudo -u sessiabot git clone -q https://github.com/Borybon/sessia-app $D/repo
sudo -u sessiabot python3 -m venv $D/venv
sudo -u sessiabot $D/venv/bin/pip install -q -r $D/repo/bot/requirements.txt
umask 077; printf 'BOT_TOKEN=%s\n' "$TOKEN" > $D/repo/.env; chown sessiabot $D/repo/.env
cat > /etc/systemd/system/sessia-bot.service <<U
[Unit]
Description=Sessia Telegram bot
After=network-online.target
[Service]
User=sessiabot
WorkingDirectory=$D/repo
ExecStart=$D/venv/bin/python bot/main.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
U
cat > /etc/systemd/system/sessia-update.service <<U
[Unit]
Description=Pull sessia-app and restart bot if changed
[Service]
Type=oneshot
ExecStart=/bin/bash $D/repo/deploy/update.sh
U
cat > /etc/systemd/system/sessia-update.timer <<U
[Unit]
Description=Check sessia-app updates every 2 min
[Timer]
OnBootSec=1min
OnUnitActiveSec=2min
[Install]
WantedBy=timers.target
U
systemctl daemon-reload
systemctl enable --now sessia-bot sessia-update.timer
systemctl --no-pager status sessia-bot | head -5
