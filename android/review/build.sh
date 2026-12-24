#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sdk=${ANDROID_SDK_ROOT:-/private/tmp/spark-android-sdk}
bt="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
mkdir -p ../build
out=$(mktemp -d "$PWD/../build/review.XXXXXXXX")
mkdir "$out/classes" "$out/res"
cp -R ../res/{drawable,values,mipmap-anydpi-v26} "$out/res/"
../../.venv/bin/python export.py "$out/assets"
"$bt/aapt2" compile --dir "$out/res" -o "$out/res.zip"
"$bt/aapt2" link -I "$platform" -A "$out/assets" --manifest AndroidManifest.xml -o "$out/app.apk" "$out/res.zip"
javac --release 8 -classpath "$platform" -d "$out/classes" MainActivity.java
"$bt/d8" --min-api 26 --lib "$platform" --output "$out" "$out"/classes/app/spark/review/*.class
(cd "$out" && zip -q app.apk classes.dex)
"$bt/zipalign" -f 4 "$out/app.apk" "$out/aligned.apk"
"$bt/apksigner" sign --ks ../private/spark.p12 --ks-pass file:../private/signing.pass --v4-signing-enabled false --out ../Spark-Review.apk "$out/aligned.apk"
"$bt/apksigner" verify --verbose ../Spark-Review.apk
"$bt/aapt2" dump permissions ../Spark-Review.apk
