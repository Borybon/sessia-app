#!/bin/bash
# Запускается таймером: тянет main, при изменениях в bot/ ставит зависимости и перезапускает бота.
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
if $G diff --name-only "$OLD" "$NEW" | grep -q '^bot/'; then
  systemctl restart sessia-bot
fi
