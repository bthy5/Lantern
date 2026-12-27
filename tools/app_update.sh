#!/bin/bash
# On the pretend phone: an old version of the app has to find the published one, download it and install it by itself.
P=io.github.bthy5.lantern; mkdir -p shots
shot() { adb exec-out screencap -p > "shots/$1.png"; }
version() { adb shell dumpsys package $P | grep -m1 -oE "versionName=[0-9.]+" | cut -d= -f2; }
fail() { echo "::error::update: $1"; adb logcat -d | grep -iE "lantern|PackageInstaller|python" | tail -400 > shots/update.txt; shot update-failed; exit 1; }
adb uninstall $P > /dev/null; adb shell wm size 1920x1080; adb shell wm density 320; sleep 8
adb install old.apk || fail "the old version does not install"; echo "installed $(version)"
adb shell appops set $P REQUEST_INSTALL_PACKAGES allow
for try in 1 2 3; do
  adb logcat -c; adb shell am start -W -n $P/.MainActivity --es look tv > /dev/null
  for _ in $(seq 60); do adb logcat -d -s Lantern | grep -q "update ready" && break 2; sleep 2; done
done
adb logcat -d -s Lantern | grep -q "update ready" || fail "it never found the new version"
sleep 3; shot update-1; adb shell input keyevent DPAD_CENTER
for _ in $(seq 40); do      # Android's own question
  sleep 2; [ "$(version)" != "0.1.0" ] && break
  adb shell uiautomator dump /sdcard/w.xml > /dev/null 2>&1; at=$(adb shell cat /sdcard/w.xml | grep -oE 'text="(Update|Install|UPDATE|INSTALL)"[^>]*bounds="[^"]*"' | tail -1 | grep -oE '[0-9]+,[0-9]+' | tr '\n' ' ')
  [ -n "$at" ] && { shot update-2; set -- ${at//,/ }; adb shell input tap $((($1 + $3) / 2)) $((($2 + $4) / 2)); }
done
[ -n "$(version)" ] && [ "$(version)" != "0.1.0" ] || fail "it did not install"
echo "the app updated itself from 0.1.0 to $(version)"
