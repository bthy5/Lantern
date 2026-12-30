#!/bin/bash
# On the pretend phone: installs the app, opens it as a phone and as a TV, and fails if it crashes or shows no titles.
P=io.github.bthy5.lantern; mkdir -p shots
say() { adb logcat -d -s Lantern python.stdout python.stderr AndroidRuntime:E > shots/log.txt; adb logcat -d | tail -4000 > shots/full.txt; adb logcat -d -b events,system | grep -iE "lantern|wm_|launcher" | tail -300 > shots/events.txt; }
adb install -r lantern.apk || exit 1
shot() { adb exec-out screencap -p > "shots/$1.png"; }
wait_for() { for _ in $(seq 60); do adb logcat -d -s Lantern | grep -q "$1" && return 0; sleep 2; done; echo "::error::never saw: $1"; say; tail -25 shots/log.txt | cut -c1-300; grep -E "FATAL|Error|Exception" shots/log.txt | head -5 | while read -r l; do echo "::error::$l"; done; shot failed; exit 1; }
adb shell settings put global hide_error_dialogs 1       # the pretend phone's own apps can freeze
adb logcat -c
adb shell am start -W -n $P/.MainActivity
wait_for "shown home"; sleep 12; shot phone-home
for _ in $(seq 30); do adb logcat -d | grep -q "The catalog is here" && got=1 && break; sleep 2; done; [ -n "$got" ] || { echo "::error::the catalog did not arrive"; say; exit 1; }; echo "the catalog arrived"
# the whole screen: no clock or battery, upright and on its side
adb shell settings put system accelerometer_rotation 0; adb shell settings put system user_rotation 1; sleep 6; shot phone-side; adb shell dumpsys window | grep -iE "statusBars" | head -8 > shots/bars.txt
adb shell settings put system user_rotation 0; sleep 4
adb shell input tap 540 1800; sleep 8; shot phone-title
adb shell input keyevent BACK; sleep 2
adb shell am force-stop $P
adb shell wm size 1920x1080; adb shell wm density 320; sleep 15; adb logcat -c        # the launcher draws itself again first
on_screen() { adb shell dumpsys activity activities | grep -q "ResumedActivity.*$P"; }
closed() { adb logcat -d -b events,system | grep -q "am_kill.*$P.*dying proc"; }
for try in 1 2 3 4; do      # a new pretend phone updates Google Play services at some point, and Android then closes the apps that were using them
  adb logcat -b all -c; adb shell am start -W -n $P/.MainActivity --es look tv
  for _ in $(seq 60); do adb logcat -d -s Lantern | grep -q "shown home" && break; closed && break; sleep 2; done
  closed || { wait_for "shown home"; sleep 10; }
  if on_screen; then
    shot tv-home; for k in RIGHT RIGHT CENTER; do adb shell input keyevent DPAD_$k; sleep 1; done; sleep 8; shot tv-title; say
    on_screen && break
  fi
  closed || break; echo "closed along with Play services, once more"; sleep 10
done
on_screen || { say; echo "::error::the app is not on screen any more"; exit 1; }
adb shell input keyevent BACK; sleep 1; adb shell input keyevent BACK; sleep 1; for _ in 1 2 3; do adb shell input keyevent DPAD_DOWN; done; adb shell input keyevent DPAD_CENTER; sleep 6; shot tv-categories
say
if grep -q "FATAL EXCEPTION" shots/log.txt; then grep -A6 "FATAL EXCEPTION" shots/log.txt | while read -r l; do echo "::error::$l"; done; exit 1; fi
echo "the app runs"
