#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sdk=${ANDROID_SDK_ROOT:-/private/tmp/spark-android-sdk}
bt="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
mkdir -p build
out=$(mktemp -d "$PWD/build/apk.XXXXXXXX")
mkdir "$out/classes"
"$bt/aapt2" compile --dir res -o "$out/res.zip"
"$bt/aapt2" link -I "$platform" --manifest AndroidManifest.xml -o "$out/app.apk" "$out/res.zip"
javac --release 8 -classpath "$platform" -d "$out/classes" src/MainActivity.java
"$bt/d8" --min-api 26 --lib "$platform" --output "$out" "$out"/classes/app/spark/community/*.class
(cd "$out" && zip -q app.apk classes.dex)
"$bt/zipalign" -f 4 "$out/app.apk" "$out/aligned.apk"
"$bt/apksigner" sign --ks private/spark.p12 --ks-pass file:private/signing.pass --v4-signing-enabled false --out Spark.apk "$out/aligned.apk"
"$bt/apksigner" verify --verbose Spark.apk
"$bt/aapt2" dump badging Spark.apk | head -14
