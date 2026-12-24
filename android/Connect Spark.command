#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python=../.venv/bin/python
device=-d
if [ "${1:-}" = "--emulator" ]; then device=-e; fi
server=""
bridge=""
connected=""
cleanup() {
  if [ -n "$connected" ]; then adb "$device" reverse --remove tcp:18443 >/dev/null 2>&1 || true; fi
  if [ -n "$bridge" ]; then kill "$bridge" 2>/dev/null || true; fi
  if [ -n "$server" ]; then kill "$server" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 0' INT TERM HUP
if ! curl --silent --fail --max-time 4 http://127.0.0.1:8000/ | grep -q 'Spark home'; then
  "$python" ../manage.py runserver 127.0.0.1:8000 --noreload &
  server=$!
  for i in {1..20}; do
    if curl --silent --fail --max-time 2 http://127.0.0.1:8000/ | grep -q 'Spark home'; then break; fi
    sleep 0.5
  done
fi
curl --silent --fail http://127.0.0.1:8000/ | grep -q 'Spark home' || { echo "Spark server start aagala."; exit 1; }
if ! curl --silent --fail --max-time 3 --cacert res/raw/spark_local.pem https://localhost:18443/ >/dev/null; then
  "$python" bridge.py &
  bridge=$!
  sleep 1
fi
curl --silent --fail --cacert res/raw/spark_local.pem https://localhost:18443/ >/dev/null || { echo "USB bridge start aagala."; exit 1; }
echo 'Android phone-la USB debugging enable panni USB cable connect pannunga.'
echo 'Phone-la Allow USB debugging prompt vandha indha Mac-ku mattum allow pannunga.'
adb "$device" wait-for-device
adb "$device" reverse tcp:18443 tcp:18443
connected=1
if ! adb "$device" shell pm path app.spark.community | grep -q '^package:'; then
  echo 'Spark APK install aagudhu. Phone-la install prompt vandha confirm pannunga.'
  adb "$device" install Spark.apk
fi
adb "$device" shell am start -n app.spark.community/.MainActivity
echo 'Spark ready. USB connected-a vechuttu indha window-a open-a vidunga. Stop panna Control+C.'
while adb "$device" get-state >/dev/null 2>&1; do sleep 3; done
echo 'Phone disconnect aayiduchu. Reconnect pannitu indha file-a thirumba open pannunga.'
