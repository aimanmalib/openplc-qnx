#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Build and check the aports in aports/extra on the QNX target; one log per package,
# results/qnx/apk-<pkgname>.log, with the standard header.
#
#   scripts/qnx-aports.sh [pkgname...]      default: every directory in aports/extra
#
# Steps per package, as the login user with abuild on the target (the validation gate of the
# qnx-apk-packaging skill): is the name free in the configured apk repositories; abuild fetch +
# verify (sha512sums); clean unpack + prepare (patches apply); clean abuild -r -c -K (build,
# upstream tests unless the APKBUILD sets !check or a checkdepends is not packaged yet, package,
# sign the local index); shared objects
# and the depend lines recorded in each built .apk; install the built packages from the local
# repository, run tests/apk/smoke.py <pkgname>, remove them again (the target keeps no package
# it did not have before). Needs an abuild signing key on the target whose public half is in
# /etc/apk/keys (abuild-keygen -a, then copy the .pub there as root). Nothing is published:
# the packages stay on the target. Env: OPENPLC_APORTS_WORK (work dir under the login user's
# home on the target, default openplc-aports).
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

WORK=${OPENPLC_APORTS_WORK:-openplc-aports}
case "$WORK" in *[!A-Za-z0-9._-]*|""|.*) die "OPENPLC_APORTS_WORK is one plain directory name" ;; esac
if [ "$#" -gt 0 ]; then pkgs=("$@"); else
  mapfile -t pkgs < <(git -C "$REPO_ROOT" ls-tree --name-only HEAD aports/extra/ | sed 's|.*/||')
fi
[ "${#pkgs[@]}" -gt 0 ] || die "no aports under aports/extra"
for p in "${pkgs[@]}"; do
  case "$p" in *[!a-z0-9._-]*|"") die "bad package name: $p" ;; esac
  git -C "$REPO_ROOT" cat-file -e "HEAD:aports/extra/$p/APKBUILD" 2>/dev/null || die "aports/extra/$p/APKBUILD is not committed"
done

qnx_require_target
mkdir -p "$RESULTS_QNX"
git -C "$REPO_ROOT" archive --format=tar HEAD aports tests/apk \
  | qnx_ssh "rm -rf \"\$HOME/$WORK\" && mkdir -p \"\$HOME/$WORK\" && tar -x -f - -C \"\$HOME/$WORK\"" \
  || die "could not copy aports/ to the target"

remote_part() {
  echo "PKG='$1'; WORK=\"\$HOME/$WORK\"; export PKG WORK"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; return $r; }
cd "$WORK/aports/extra/$PKG" || exit 1
# checkdepends that are still open pull requests upstream: build without check(), and say so.
missing=; for d in $(. ./APKBUILD; echo $checkdepends); do apk search -e "$d" | grep -q . || missing="$missing $d"; done
[ -z "$missing" ] || { echo "check() left out, not in the configured apk repositories:$missing"; echo 'options="$options !check"' >> APKBUILD; }
eval "$(. ./APKBUILD; echo "ver='$pkgver-r$pkgrel'; opts='$options'; subs='$subpackages'")"
names=$PKG; for s in $subs; do names="$names ${s%%:*}"; done
echo "packages: $names ($ver)"
c "apk search -e $PKG | grep . || echo 'not in the configured apk repositories'"
c 'abuild -m fetch >/dev/null 2>&1 && abuild -m verify 2>&1'
c 'abuild -m clean >/dev/null 2>&1 && abuild -m -K unpack prepare 2>&1 | grep -E "\.patch|ERROR|FAILED|\.rej" ; find src -name "*.rej" | grep . && exit 1; echo "unpack + prepare ok"'
abuild -m clean >/dev/null 2>&1
case " $opts " in *" !check "*) [ -n "$missing" ] || echo "options: !check — reason in the APKBUILD:"; grep -A3 '^# The upstream suite' APKBUILD ;; esac
# abuild -r installs depends and makedepends, and may upgrade a package the target has.
before=$(apk info -v 2>/dev/null | sort); cp /etc/apk/world "$WORK/world.before"
echo "> abuild -r -c -K"
blog="$WORK/build-$PKG.log"
abuild -m -r -c -K > "$blog" 2>&1; rc=$?
sed 's/\x1b\[[0-9;]*m//g' "$blog" | grep -E '[0-9]+ (passed|failed)|WARNING|ERROR|Tracing|^	|Create .*\.apk|Build complete' | grep -v 'setuptools.config\|coveragerc' \
  | sed 's/ elapsed time .*//'   # no QNX timing figures in the results (QDL 4.6(i))
[ "$rc" = 0 ] || { echo "(exit $rc)"; tail -n 30 "$blog"; exit 1; }
c 'echo "shared objects: $(find pkg -name "*.so*" | wc -l)"'
for n in $names; do
  a="$HOME/packages/extra/x86_64/$n-$ver.apk"
  echo "> .PKGINFO of $(basename "$a")"
  tar -xzf "$a" -O .PKGINFO 2>/dev/null | grep -E '^(pkgname|pkgver|arch|license|depend) ='
done
c "sudo -n apk add -q --repository \"\$HOME/packages/extra\" $names" &&
c "cd / && python3 \"$WORK/tests/apk/smoke.py\" $PKG"; smoke=$?
c "sudo -n apk del -q $names"
sudo -n apk del -q ".makedepends-$PKG" 2>/dev/null   # abuild -K keeps the build dependencies
# A package's depends may have upgraded one the target had: put that version back.
echo "$before" > "$WORK/before.txt"
for v in $(apk info -v 2>/dev/null | sort | comm -13 - "$WORK/before.txt"); do
  n=$(echo "$v" | sed 's/-[^-]*-r[0-9]*$//')
  apk info -e "$n" >/dev/null && c "sudo -n apk add -q '$n=${v#"$n"-}'"
done
# apk add n=version pins it in the world file; the target had it unpinned.
cmp -s /etc/apk/world "$WORK/world.before" || sudo -n cp "$WORK/world.before" /etc/apk/world
abuild -m clean >/dev/null 2>&1; rm -f "$blog"
exit "$smoke"
R
}

rc=0
for p in "${pkgs[@]}"; do
  log="$RESULTS_QNX/apk-$p.log"
  r=0
  {
    qnx_log_header
    echo "# aport: aports/extra/$p (built and checked on the target; not published)"
    remote_part "$p" | qnx_ssh 'sh -s' || r=$?
    echo "exit=$r"
  } > "$log" 2>&1
  echo "$p: exit=$r -> ${log#"$REPO_ROOT"/}"
  [ "$r" = 0 ] || rc=1
done
exit "$rc"
