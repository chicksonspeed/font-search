#!/bin/zsh
# Build a self-contained "Font Search.app": the SwiftUI app with its own Python and the
# search engine inside, so nobody needs Terminal or a separate install.
#
#   scripts/build-app.zsh            build to mac/build/Font Search.app
#   scripts/build-app.zsh --install  also copy it to ~/Applications
#   scripts/build-app.zsh --dmg      also make mac/build/Font-Search-<version>.dmg
#
# Needs Xcode (or its command line tools) and uv. Apple Silicon only for now.
set -euo pipefail
setopt null_glob
cd "${0:A:h}/.."

VERSION="${FS_VERSION:-1.1.0}"   # FS_VERSION=1.1.1 ./scripts/build-app.zsh builds another version (tests)
PYVER="3.12"
APP="build/Font Search.app"
ENGINE="$APP/Contents/Resources/engine"
STATIC="../src/fontsearch/static"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

step() { print -P "%B$1%b" }

step "1/5 Building the app"
swift build -c release 2>&1 | tail -n 2
BIN="$(swift build -c release --show-bin-path)/FontSearch"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/Font Search"

step "2/5 Bundling Python $PYVER and the engine"
uv python install "$PYVER" --quiet
PYROOT=$(ls -d "$(uv python dir)"/cpython-${PYVER}*-macos-aarch64-none 2>/dev/null | tail -n 1)
[[ -d "$PYROOT" ]] || { print "Could not find a uv-managed Python $PYVER"; exit 1 }
mkdir -p "$ENGINE"
cp -R "$PYROOT" "$ENGINE/python"
PY="$ENGINE/python/bin/python3"
rm -f "$ENGINE"/python/lib/python${PYVER}/EXTERNALLY-MANAGED
uv pip install --quiet --python "$PY" --break-system-packages ..
# Leave out what the engine never uses.
LIB="$ENGINE/python/lib/python${PYVER}"
rm -rf "$LIB"/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,pydoc_data} \
       "$LIB"/lib-dynload/_tkinter* "$ENGINE"/python/lib/{libtcl,libtk,tcl,tk,itcl,thread}* \
       "$ENGINE"/python/include "$ENGINE"/python/share
find "$ENGINE" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$LIB/site-packages" -type d \( -name tests -o -name testing \) -path "*/numpy/*" -prune -exec rm -rf {} +
# Pre-compile once, in a form that stays valid after the app is copied.
"$PY" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$LIB" >/dev/null 2>&1 || true
"$PY" -c "import fontsearch, fontTools, PIL, numpy, anthropic, fastapi, uvicorn; print('engine ok')"

step "3/5 Icon and Info.plist"
ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir -p "$ICONSET"
for pt in 16 32 128 256 512; do
  for scale in 1 2; do
    px=$(( pt * scale ))
    src="$STATIC/icon.png"; (( px < 256 )) && src="$STATIC/icon-flat.png"
    name="icon_${pt}x${pt}"; (( scale == 2 )) && name="${name}@2x"
    sips -z $px $px "$src" --out "$ICONSET/$name.png" >/dev/null
  done
done
iconutil -c icns -o "$APP/Contents/Resources/AppIcon.icns" "$ICONSET"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Font Search</string>
  <key>CFBundleDisplayName</key><string>Font Search</string>
  <key>CFBundleIdentifier</key><string>com.chicksonspeed.fontsearch</string>
  <key>CFBundleExecutable</key><string>Font Search</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>${VERSION}</string>
  <key>CFBundleVersion</key><string>${VERSION}</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>LSApplicationCategoryType</key><string>public.app-category.graphics-design</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSHumanReadableCopyright</key><string>MIT License</string>
</dict>
</plist>
PLIST

step "4/5 Signing (ad hoc)"
# Sign every binary inside the engine, then seal the app around them.
find "$ENGINE" -type f \( -name "*.so" -o -name "*.dylib" -o -perm -0100 \) -print0 |
  while IFS= read -r -d '' f; do
    file -b "$f" | grep -q "Mach-O" && codesign --force --sign - "$f" 2>/dev/null || true
  done
codesign --force --sign - "$APP"
codesign --verify --deep --strict "$APP" && print "Signature ok"
du -sh "$APP"

if [[ " $* " == *" --install "* ]]; then
  mkdir -p "$HOME/Applications"
  rm -rf "$HOME/Applications/Font Search.app"
  cp -R "$APP" "$HOME/Applications/"
  touch "$HOME/Applications/Font Search.app"
  print "Installed to ~/Applications/Font Search.app"
fi

step "5/5 Disk image"
if [[ " $* " == *" --dmg "* ]]; then
  STAGE="$(mktemp -d)/Font Search"
  mkdir -p "$STAGE"
  cp -R "$APP" "$STAGE/"
  ln -s /Applications "$STAGE/Applications"
  DMG="build/Font-Search-${VERSION}.dmg"
  rm -f "$DMG"
  hdiutil create -quiet -volname "Font Search" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
  rm -rf "${STAGE:h}"
  # The in-app updater only installs a DMG whose SHA-256 matches; publish this file next to it.
  ( cd build && shasum -a 256 "${DMG:t}" > "${DMG:t}.sha256" )
  du -sh "$DMG"; cat "$DMG.sha256"
else
  print "Skipped (add --dmg)"
fi
print "Done: $APP"
