// S15P31E109-899: the barcode scanner (ML Kit) is left out of the APK.
// app.json sets expo-camera's barcodeScannerEnabled:false and package.json builds expo-camera from source
// (expo.autolinking.android.buildFromSource), so expo-camera compiles against ML Kit only (compileOnly).
// expo-camera's own classes (BarcodeAnalyzer, MLKitBarCodeScanner, BarCodeScannerResultSerializer, CameraViewModule) still name
// those ML Kit classes, and R8 stopped the release build with "Missing classes detected while running R8".
// The app never scans barcodes, so those code paths never run: tell R8 the classes are missing on purpose.
const { withDangerousMod } = require("expo/config-plugins");
const fs = require("fs");
const path = require("path");

const MARK = "# S15P31E109-899 barcode scanner left out";
const RULES = [
  MARK,
  "-dontwarn com.google.mlkit.vision.barcode.**",
  "-dontwarn com.google.mlkit.vision.codescanner.**",
  "-dontwarn com.google.mlkit.vision.common.**",
  "-dontwarn androidx.camera.mlkit.vision.**",
  "",
].join("\n");

module.exports = function withBarcodeR8(config) {
  return withDangerousMod(config, ["android", async (c) => {
    const file = path.join(c.modRequest.platformProjectRoot, "app", "proguard-rules.pro");
    const now = fs.existsSync(file) ? fs.readFileSync(file, "utf8") : "";
    if (!now.includes(MARK)) fs.writeFileSync(file, now + (now.endsWith("\n") || now === "" ? "" : "\n") + RULES);
    return c;
  }]);
};
