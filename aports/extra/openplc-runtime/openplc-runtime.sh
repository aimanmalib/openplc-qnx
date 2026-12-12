#!/bin/sh
# OpenPLC Runtime on QNX 8.0.
#
#   openplc-runtime setup   once, as root: the runtime's Python venv (pip installs the pinned
#                           requirements.txt; Flask and friends are not in the QNX repositories),
#                           the Modbus plugins' venvs, plugins.conf and the HTTPS certificate
#   openplc-runtime run     as root, in the foreground: the REST server on port 8443, which
#                           starts ./build/plc_main and compiles programs uploaded from the editor
#
# Environment: OPENPLC_PREFIX (default /usr/lib/openplc-runtime), OPENPLC_RUNTIME_DIR (default
# /run/runtime), OPENPLC_PERSISTENT_DATA_DIR (default /var/lib/openplc-runtime).
set -eu

PREFIX=${OPENPLC_PREFIX:-/usr/lib/openplc-runtime}
VENV=$PREFIX/venvs/runtime
OPENPLC_RUNTIME_DIR=${OPENPLC_RUNTIME_DIR:-/run/runtime}
OPENPLC_PERSISTENT_DATA_DIR=${OPENPLC_PERSISTENT_DATA_DIR:-/var/lib/openplc-runtime}
export OPENPLC_RUNTIME_DIR OPENPLC_PERSISTENT_DATA_DIR

fail() { echo "openplc-runtime: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail "run as root (sudo openplc-runtime ${1:-run})"
cd "$PREFIX" || fail "$PREFIX is missing"

setup() {
	[ -x "$VENV/bin/python3" ] || python3 -m venv --system-site-packages "$VENV" \
		|| fail "could not create $VENV"
	"$VENV/bin/python3" -m pip install --quiet -r requirements.txt \
		|| fail "pip could not install requirements.txt"
	for p in modbus_slave modbus_master; do
		[ -d "venvs/$p" ] && continue
		bash scripts/manage_plugin_venvs.sh create "$p" || fail "could not create the venv for $p"
	done
	[ -f plugins.conf ] || cp plugins_default.conf plugins.conf
	# The runtime makes this certificate with "openssl req -addext", which crashes the QNX 8.0
	# openssl command; the same certificate from a config file works, and the runtime keeps it.
	cert=webserver/certOPENPLC.pem key=webserver/keyOPENPLC.pem
	if [ ! -s "$cert" ] || [ ! -s "$key" ]; then
		cnf=$(mktemp /tmp/openplc-cert.XXXXXX)
		printf '%s\n' '[req]' 'distinguished_name=dn' 'x509_extensions=v3' 'prompt=no' \
			'[dn]' 'CN=localhost' '[v3]' 'subjectAltName=DNS:localhost,IP:127.0.0.1' > "$cnf"
		openssl req -x509 -newkey rsa:4096 -sha256 -nodes -keyout "$key" -out "$cert" \
			-days 36500 -config "$cnf" >/dev/null 2>&1 || { rm -f "$cnf"; fail "openssl failed"; }
		rm -f "$cnf"
		chmod 0600 "$key"
	fi
	touch .installed
	echo "openplc-runtime: set up in $PREFIX; start it with: openplc-runtime run"
}

run() {
	[ -f .installed ] || fail "run 'openplc-runtime setup' first"
	# /run is not on disk in QNX: link it in the process manager's path space for this boot.
	[ -e /run ] || ln -sP /var/run /run || fail "could not link /run to /var/run"
	mkdir -p "$OPENPLC_RUNTIME_DIR" "$OPENPLC_PERSISTENT_DATA_DIR"
	# The database there holds the users' password hashes.
	chmod 0700 "$OPENPLC_PERSISTENT_DATA_DIR"
	PYTHONPATH=$PREFIX/qnx${PYTHONPATH:+:$PYTHONPATH}
	export PYTHONPATH
	exec "$VENV/bin/python3" -m webserver.app
}

case "${1:-}" in
	setup) setup ;;
	run) run ;;
	*) echo "usage: openplc-runtime setup|run" >&2; exit 2 ;;
esac
