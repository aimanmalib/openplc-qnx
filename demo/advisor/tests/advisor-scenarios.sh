#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# The tank advisor on the QNX target, outside the PLC loop. scripts/qnx-advisor.sh runs this as root,
# with the tank program RUNNING and /dev/openplc at mode OPENPLC_ADVISOR_DEVFS_MODE. Plain sh (QNX ksh).
#
#   rule      the advisor, as ADV_ID (not root, no abilities), reads the tank and explains it (EN, MS)
#   refused   it opens the pump output and the stop input for writing: both refused (EACCES)
#   model     the same looks through a chat-completions endpoint (only when LLM_URL, LLM_MODEL and
#             LLM_KEY are in the env; the key is never printed)
#   no net    model mode with an endpoint that does not answer: the rule sentence stands, PLC RUNNING
#   killed    the advisor is stopped (SIGSTOP) and killed (SIGKILL) while it runs: the PLC keeps
#             scanning and regulating the tank
#
# Settings by env: DEVFS, ADV_DIR, TANK_DIR, PYTHON, ADV_ID, LOOKS, HOLD_S. PASS/FAIL/INFO lines;
# exit 1 on any FAIL. No timing figures are printed. Educational prototype, not for controlling real machinery.
D=${DEVFS:-/dev/openplc}
ADV_DIR=${ADV_DIR:-/opt/openplc-qnx/demo/advisor}
TANK_DIR=${TANK_DIR:-/opt/openplc-qnx/demo/tank}
PYTHON=${PYTHON:-python3}
ADV_ID=${ADV_ID:-1101:1101}
LOOKS=${LOOKS:-3}
HOLD_S=${HOLD_S:-15}
fails=0
ok() { echo "PASS $*"; }
bad() { echo "FAIL $*"; fails=$((fails + 1)); }
plc() { s=; while IFS='=' read -r k v; do [ "$k" = plc ] && s=$v; done < "$D/status" 2>/dev/null; echo "${s:-?}"; }
cycles() { s=0; while IFS='=' read -r k v; do [ "$k" = cycles ] && s=$v; done < "$D/status" 2>/dev/null; echo "$s"; }
# as_adv ARGS: advisor.py as the advisor user; output to $tmp/out
as_adv() { ( cd "$ADV_DIR" && on -u "$ADV_ID" "$PYTHON" advisor.py "$@" ) > "$tmp/out" 2>&1; }
count() { grep -c "$1" "$tmp/out"; }

tmp=$(mktemp -d)
plant=; adv=
finish() {
  for p in $adv $plant; do kill -CONT "$p" 2>/dev/null; kill "$p" 2>/dev/null; done
  rm -rf "$tmp"
}
trap finish EXIT

echo "## setup: plant.py --io devfs (root) moves the level; the advisor only reads"
( cd "$TANK_DIR" && exec "$PYTHON" plant.py --io devfs ) > "$tmp/plant.log" 2>&1 &
plant=$!
sleep 3
if kill -0 "$plant" 2>/dev/null; then ok "plant.py --io devfs started"; else bad "plant.py exited: $(cat "$tmp/plant.log")"; exit 1; fi
[ "$(plc)" = RUNNING ] && ok "plc RUNNING before the advisor starts" || bad "plc is $(plc)"
echo "INFO $(ls -ld "$D/qx/0.0" "$D/ix/0.3" 2>&1 | awk '{print $1, $3, $4, $NF}' | tr '\n' ';')"

echo "## rule: $LOOKS looks as $ADV_ID, no network"
as_adv --mode rule --count "$LOOKS"; rc=$?
sed 's/^/  /' "$tmp/out"
[ "$rc" = 0 ] && ok "advisor exit 0" || bad "advisor exit $rc"
grep -q "^advisor: uid=${ADV_ID%%:*} " "$tmp/out" && ok "advisor ran as uid ${ADV_ID%%:*}, not root" || bad "advisor uid line missing"
[ "$(count '^rule en: ')" = "$LOOKS" ] && ok "$LOOKS English sentences" || bad "English sentences: $(count '^rule en: ')"
[ "$(count '^rule ms: ')" = "$LOOKS" ] && ok "$LOOKS Malay sentences" || bad "Malay sentences: $(count '^rule ms: ')"
[ "$(count 'plc=RUNNING')" = "$LOOKS" ] && ok "every look read plc=RUNNING from $D/status" || bad "a look did not read RUNNING"
grep -q -e '-> filling$' -e '-> draining$' "$tmp/out" && ok "the advisor named the tank state (filling or draining)" \
  || bad "no normal tank state named"
grep -q '^wake: on a change of pump or alarm$' "$tmp/out" \
  && ok "the advisor waits with select() on pump and alarm (io_notify, ADR 0043)" || bad "the advisor fell back to a plain sleep"
echo "INFO looks started by a change of pump or alarm: $(count '^wake: .* changed$')"

echo "## refused: the advisor opens the pump output and the stop input for writing"
as_adv --probe-write; rc=$?
sed 's/^/  /' "$tmp/out"
grep -q '^write qx/0.0: refused (EACCES)$' "$tmp/out" && ok "write open of the pump output qx/0.0 refused (EACCES)" || bad "pump output not refused"
grep -q '^write ix/0.3: refused (EACCES)$' "$tmp/out" && ok "write open of the stop input ix/0.3 refused (EACCES)" || bad "stop input not refused"
[ "$rc" = 0 ] && ok "probe exit 0 (nothing allowed)" || bad "probe exit $rc"
[ "$(plc)" = RUNNING ] && ok "plc RUNNING after the refused writes" || bad "plc is $(plc)"

echo "## model: chat-completions endpoint from the env (key not printed)"
if [ -n "$LLM_URL" ] && [ -n "$LLM_MODEL" ] && [ -n "$LLM_KEY" ]; then
  as_adv --mode model --count 1; rc=$?
  sed 's/^/  /' "$tmp/out"
  grep -q '^mode: model$' "$tmp/out" && ok "model mode on" || bad "model mode not on"
  if [ "$(grep '^model ' "$tmp/out" | grep -vc 'no answer')" = 2 ]; then ok "model answered in English and Malay"
  else bad "model did not answer both languages"; fi
  grep -qF "$LLM_KEY" "$tmp/out" && bad "the key appears in the output" || ok "the key is not in the output"
else
  echo "INFO model mode not run: LLM_URL, LLM_MODEL and LLM_KEY not all set"
fi

echo "## no net: model mode with an endpoint that does not answer"
( LLM_URL=http://127.0.0.1:9/v1/chat/completions LLM_MODEL=none LLM_KEY=none; export LLM_URL LLM_MODEL LLM_KEY
  as_adv --mode model --count 1 ); rc=$?
sed 's/^/  /' "$tmp/out"
[ "$(grep -c '^model .*no answer.*the rule sentence stands$' "$tmp/out")" = 2 ] && ok "no answer: the rule sentence stands (EN, MS)" \
  || bad "fallback lines missing"
[ "$rc" = 0 ] && ok "advisor exit 0 without the network" || bad "advisor exit $rc"
[ "$(plc)" = RUNNING ] && ok "plc RUNNING" || bad "plc is $(plc)"

echo "## killed: the advisor hangs (SIGSTOP), then is killed (SIGKILL), while the PLC runs"
( cd "$ADV_DIR" && exec on -u "$ADV_ID" "$PYTHON" advisor.py --mode rule --count 0 ) > "$tmp/loop" 2>&1 &
adv=$!
sleep 3
kill -0 "$adv" 2>/dev/null && ok "advisor running in a loop" || bad "advisor loop exited: $(cat "$tmp/loop")"
case "$(pidin -p "$adv" -F '%N' 2>/dev/null | tail -n 1)" in
  *python*) ok "the process stopped below is the advisor's python itself (on -u execs it)" ;;
  *) bad "pid $adv is not the advisor's python" ;;
esac
kill -STOP "$adv"
c0=$(cycles); on=0; off=0; i=0
while [ "$i" -lt "$HOLD_S" ]; do
  p=; read -r p < "$D/qx/0.0" 2>/dev/null; [ "$p" = 1 ] && on=$((on + 1)); [ "$p" = 0 ] && off=$((off + 1))
  sleep 1; i=$((i + 1))
done
c1=$(cycles)
[ "$c1" -gt "$c0" ] && ok "advisor stopped: the scan counter kept growing" || bad "scan counter did not grow ($c0 -> $c1)"
[ "$(plc)" = RUNNING ] && ok "advisor stopped: plc RUNNING" || bad "plc is $(plc)"
kill -9 "$adv"; wait "$adv" 2>/dev/null; adv=
c2=$(cycles); sleep 3; c3=$(cycles)
[ "$c3" -gt "$c2" ] && ok "advisor killed: the scan counter kept growing" || bad "scan counter did not grow ($c2 -> $c3)"
[ "$(plc)" = RUNNING ] && ok "advisor killed: plc RUNNING" || bad "plc is $(plc)"
echo "INFO pump samples while the advisor was stopped: on=$on off=$off"

kill -0 "$plant" 2>/dev/null && ok "plant.py ran through every case" || bad "plant.py stopped: $(tail -n 3 "$tmp/plant.log")"
echo "cases failed: $fails"
[ "$fails" = 0 ]
