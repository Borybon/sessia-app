#!/bin/bash
# Запускается таймером: тянет main, при изменениях в bot/ или index.html перезапускает бота (новый ?v= в кнопке Mini App).
set -eu
D=/opt/sessia_bot
cd $D/repo
G="sudo -u sessiabot git"
OLD=$($G rev-parse HEAD)
$G fetch -q origin main
$G reset -q --hard origin/main
NEW=$($G rev-parse HEAD)
bash $D/repo/deploy/https.sh || true
[ "$OLD" = "$NEW" ] && exit 0
if $G diff --name-only "$OLD" "$NEW" | grep -q '^bot/requirements.txt'; then
  sudo -u sessiabot $D/venv/bin/pip install -q -r bot/requirements.txt
fi
if $G diff --name-only "$OLD" "$NEW" | grep -qE '^(bot/|index.html)'; then
  systemctl restart sessia-bot
fi
