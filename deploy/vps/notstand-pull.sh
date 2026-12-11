#!/usr/bin/env bash
# Bring /srv/notstand to the tip of the configured branch (NOTSTAND_BRANCH, default master).
# Runs as user notstand from notstand-pull.timer. On any failure the old files stay in place
# and Caddy keeps serving them; the error is in: journalctl -u notstand-pull
set -euo pipefail
repo=https://github.com/HeosSacer/nationaler-notstand.git
branch=${NOTSTAND_BRANCH:-master}
cd /srv/notstand

if [ ! -d .git ]; then
  git init --quiet
  git config core.logAllRefUpdates false   # no reflog, so old daily data can be pruned
fi

if [ "$branch" != master ]; then
  rc=0
  git ls-remote --exit-code --heads "$repo" "$branch" >/dev/null || rc=$?
  if [ "$rc" -eq 2 ]; then       # 2 = the branch does not exist (any other code is a real error)
    echo "branch $branch no longer exists, serving master"
    branch=master
  elif [ "$rc" -ne 0 ]; then
    exit "$rc"
  fi
fi

git fetch --quiet --depth 1 "$repo" "$branch"
if [ "$(git rev-parse -q --verify HEAD || true)" != "$(git rev-parse FETCH_HEAD)" ]; then
  git reset --quiet --hard FETCH_HEAD
  git log -1 --format="now serving $branch at %h (%cs): %s"
fi
