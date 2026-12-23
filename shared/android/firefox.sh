#!/bin/bash
# Firefox for Android on the running emulator (start.sh), driven over Marionette: installs it (once, an official release),
# opens a URL in it and forwards its Marionette to localhost:$FF_PORT, for page.js with BROWSER=firefox.
#
# usage: firefox.sh [URL]      start.sh's page server and its port are used as they are
#
# GeckoView takes arguments and prefs from a file in /data/local/tmp, but only for the debug app, which start.sh makes Chromium again.
set -eu
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
URL=${1:-about:blank}
PKG=org.mozilla.firefox
VERSION=162.0
APK=$ANDROID_ROOT/dl-firefox-$VERSION/fenix-$VERSION.multi.android-x86_64.apk
if ! "$ADB" shell pm path $PKG | grep -q package; then
  if [ ! -s "$APK" ]; then
    mkdir -p "$(dirname "$APK")"
    curl -fL --retry 3 -o "$APK.part" "https://archive.mozilla.org/pub/fenix/releases/$VERSION/android/fenix-$VERSION-android-x86_64/$(basename "$APK")" && mv "$APK.part" "$APK"
  fi
  "$ADB" shell 'setprop pm.dexopt.install verify; settings put global verifier_verify_adb_installs 0'     # (skip AOT compiling, and the scan)
  echo "$(ts) installing Firefox $VERSION"; "$ADB" install -r -g "$APK" | tail -1
fi
CONFIG=$(mktemp); trap 'rm -f "$CONFIG"' EXIT
cat > "$CONFIG" <<'YAML'
args:
  - "--marionette"
  - "--remote-allow-system-access"
env:
  MOZ_REMOTE_ALLOW_SYSTEM_ACCESS: "1"
prefs:
  marionette.port: 2828
  toolkit.telemetry.enabled: false
  datareporting.healthreport.uploadEnabled: false
YAML
"$ADB" push "$CONFIG" /data/local/tmp/$PKG-geckoview-config.yaml >/dev/null
"$ADB" shell "chmod 644 /data/local/tmp/$PKG-geckoview-config.yaml; am set-debug-app --persistent $PKG; am force-stop $CHROME_PKG; am force-stop $PKG"
"$ADB" forward "tcp:$FF_PORT" tcp:2828 >/dev/null
"$ADB" reverse "tcp:$PAGE_PORT" "tcp:$PAGE_PORT" >/dev/null
echo "$(ts) starting Firefox on $URL"
"$ADB" shell am start -W -a android.intent.action.VIEW -d "'$URL'" $PKG | grep -i "time\|error" || true
# (its greeting, once it answers: the port is forwarded before anything listens)
until timeout 5 bash -c "exec 3<>/dev/tcp/127.0.0.1/$FF_PORT; head -c 20 <&3" 2>/dev/null | grep -q application; do sleep 3; done
echo "$(ts) Marionette at localhost:$FF_PORT"
