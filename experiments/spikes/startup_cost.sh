#!/bin/sh
# CPU cost of starting an isolated interpreter like the harness does, with and without numpy.
# $1 = python executable, $2 = kit src dir
PY="$1"
SRC="$2"
for i in 1 2 3; do
  /usr/bin/time -p "$PY" -I -B -c "pass" 2>&1 | awk '/user|sys/ {s+=$2} END {printf "bare interpreter     user+sys %.3fs\n", s}'
done
for i in 1 2 3; do
  /usr/bin/time -p "$PY" -I -B -c "import sys; sys.path.insert(0, '$SRC'); import json, gc, random; import allin.bot, allin.protocol, allin.loading" 2>&1 | awk '/user|sys/ {s+=$2} END {printf "harness imports      user+sys %.3fs\n", s}'
done
for i in 1 2 3; do
  /usr/bin/time -p "$PY" -I -B -c "import sys; sys.path.insert(0, '$SRC'); import json, gc, random; import allin.bot, allin.protocol, allin.loading; import numpy" 2>&1 | awk '/user|sys/ {s+=$2} END {printf "+ import numpy       user+sys %.3fs\n", s}'
done
