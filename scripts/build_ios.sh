#!/usr/bin/env bash
set -euo pipefail

# Build native iOS .ipa for Eternum (永恒世界 0.9.5) on macOS using Ren'Py 8.6.2 + renios + Xcode.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

RENPY_VERSION="${RENPY_VERSION:-8.6.2}"
WORK_DIR="${WORK_DIR:-/tmp/eternum-ios-work}"
RENPY_SDK="${RENPY_SDK:-$WORK_DIR/renpy-${RENPY_VERSION}-sdk}"
XCODE_DIR="${XCODE_DIR:-$WORK_DIR/Eternum-xcode}"
DIST_DIR="${DIST_DIR:-$PROJECT_DIR/dist}"
BUNDLE_ID="${BUNDLE_ID:-com.caribdis.eternum}"
DISPLAY_NAME="${DISPLAY_NAME:-永恒世界}"
APP_VERSION="${APP_VERSION:-0.9.5}"
TEAM_ID="${TEAM_ID:-}"
SIGN_MODE="${SIGN_MODE:-unsigned}" # unsigned | signed
EXPORT_OPTIONS_PLIST="${EXPORT_OPTIONS_PLIST:-}"

mkdir -p "$WORK_DIR" "$DIST_DIR"

download_file() {
    local primary_url="$1"
    local fallback_url="$2"
    local out_path="$3"
    curl -fL --retry 3 --retry-delay 2 "$primary_url" -o "$out_path" || {
        if [ -n "$fallback_url" ]; then
            curl -fL --retry 3 --retry-delay 2 "$fallback_url" -o "$out_path"
        else
            return 1
        fi
    }
}

download_renpy_sdk() {
    local sdk_tar="$WORK_DIR/renpy-${RENPY_VERSION}-sdk.tar.bz2"
    local renios_zip="$WORK_DIR/renpy-${RENPY_VERSION}-renios.zip"
    local gh_tag=""
    if [ "$RENPY_VERSION" = "8.6.2" ]; then
        gh_tag="8.6.2.26112614"
    fi

    if [ ! -x "$RENPY_SDK/renpy.sh" ]; then
        echo "[1/5] Downloading Ren'Py ${RENPY_VERSION} SDK..."
        local sdk_fallback=""
        if [ -n "$gh_tag" ]; then
            sdk_fallback="https://github.com/renpy/renpy/releases/download/${gh_tag}/renpy-${RENPY_VERSION}-sdk.tar.bz2"
        fi
        download_file "https://www.renpy.org/dl/${RENPY_VERSION}/renpy-${RENPY_VERSION}-sdk.tar.bz2" "$sdk_fallback" "$sdk_tar"
        tar -xjf "$sdk_tar" -C "$WORK_DIR"
    fi

    if [ ! -f "$RENPY_SDK/renios/hash.txt" ]; then
        echo "[1/5] Downloading Ren'Py ${RENPY_VERSION} renios..."
        local renios_fallback=""
        if [ -n "$gh_tag" ]; then
            renios_fallback="https://github.com/renpy/renpy/releases/download/${gh_tag}/renpy-${RENPY_VERSION}-renios.zip"
        fi
        download_file "https://www.renpy.org/dl/${RENPY_VERSION}/renpy-${RENPY_VERSION}-renios.zip" "$renios_fallback" "$renios_zip"
        local first_entry
        first_entry="$(unzip -Z1 "$renios_zip" | head -n 1)"
        if [[ "$first_entry" == renios/* ]]; then
            unzip -oq "$renios_zip" -d "$RENPY_SDK"
        else
            mkdir -p "$RENPY_SDK/renios"
            unzip -oq "$renios_zip" -d "$RENPY_SDK/renios"
        fi
    fi

    chmod +x "$RENPY_SDK/renpy.sh"
}

download_renpy_sdk

echo "[2/5] Generating Ren'Py iOS Xcode project..."
rm -rf "$XCODE_DIR"
export SDL_VIDEODRIVER=dummy
export SDL_AUDIODRIVER=dummy
(cd "$RENPY_SDK" && ./renpy.sh "$RENPY_SDK/launcher" ios_create "$PROJECT_DIR" "$XCODE_DIR")

echo "[3/5] Patching Xcode project, Info.plist, and base/main.py..."
PATCH_ARGS=(
    --project-root "$PROJECT_DIR"
    --xcode-dir "$XCODE_DIR"
    --display-name "$DISPLAY_NAME"
    --bundle-id "$BUNDLE_ID"
    --version "$APP_VERSION"
    --min-ios "15.0"
)
if [ -n "$TEAM_ID" ]; then
    PATCH_ARGS+=(--team-id "$TEAM_ID")
fi
python3 "$PROJECT_DIR/scripts/patch_xcode.py" "${PATCH_ARGS[@]}"

XCODEPROJ="$(find "$XCODE_DIR" -maxdepth 1 -name '*.xcodeproj' | head -n 1)"
if [ -z "$XCODEPROJ" ]; then
    echo "ERROR: No .xcodeproj generated in $XCODE_DIR" >&2
    exit 1
fi
SCHEME="$(basename "$XCODEPROJ" .xcodeproj)"
DERIVED_DATA="$WORK_DIR/DerivedData"
rm -rf "$DERIVED_DATA"

if [ "$SIGN_MODE" = "signed" ]; then
    echo "[4/5] Archiving signed iOS app with xcodebuild..."
    ARCHIVE_PATH="$WORK_DIR/${SCHEME}.xcarchive"
    rm -rf "$ARCHIVE_PATH"
    xcodebuild clean archive \
        -project "$XCODEPROJ" \
        -scheme "$SCHEME" \
        -configuration Release \
        -sdk iphoneos \
        -archivePath "$ARCHIVE_PATH" \
        ARCHS=arm64 \
        ONLY_ACTIVE_ARCH=NO

    if [ -n "$EXPORT_OPTIONS_PLIST" ] && [ -f "$EXPORT_OPTIONS_PLIST" ]; then
        echo "[5/5] Exporting signed IPA..."
        xcodebuild -exportArchive \
            -archivePath "$ARCHIVE_PATH" \
            -exportPath "$DIST_DIR" \
            -exportOptionsPlist "$EXPORT_OPTIONS_PLIST"
    else
        echo "[5/5] Packaging .app from xcarchive into IPA..."
        STAGE_DIR="$WORK_DIR/ipa_stage"
        rm -rf "$STAGE_DIR"
        mkdir -p "$STAGE_DIR/Payload"
        cp -R "$ARCHIVE_PATH/Products/Applications/"*.app "$STAGE_DIR/Payload/"
        (cd "$STAGE_DIR" && zip -qry "$DIST_DIR/Eternum-${APP_VERSION}-iOS-CN-signed.ipa" Payload)
    fi
else
    echo "[4/5] Building unsigned ARM64 iOS app with xcodebuild..."
    xcodebuild clean build \
        -project "$XCODEPROJ" \
        -scheme "$SCHEME" \
        -configuration Release \
        -sdk iphoneos \
        -derivedDataPath "$DERIVED_DATA" \
        ARCHS=arm64 \
        ONLY_ACTIVE_ARCH=NO \
        CODE_SIGN_IDENTITY="" \
        CODE_SIGNING_REQUIRED=NO \
        CODE_SIGNING_ALLOWED=NO

    APP_PATH="$(find "$DERIVED_DATA/Build/Products/Release-iphoneos" -maxdepth 1 -name '*.app' | head -n 1)"
    if [ -z "$APP_PATH" ]; then
        echo "ERROR: Could not find built .app in $DERIVED_DATA/Build/Products/Release-iphoneos" >&2
        exit 1
    fi

    echo "[5/5] Packaging unsigned IPA..."
    STAGE_DIR="$WORK_DIR/ipa_stage"
    IPA_OUT="$DIST_DIR/Eternum-${APP_VERSION}-iOS-CN-unsigned.ipa"
    rm -rf "$STAGE_DIR" "$IPA_OUT"
    mkdir -p "$STAGE_DIR/Payload"
    cp -R "$APP_PATH" "$STAGE_DIR/Payload/"
    (cd "$STAGE_DIR" && zip -qry "$IPA_OUT" Payload)
    echo "Done! Output IPA: $IPA_OUT"
fi
