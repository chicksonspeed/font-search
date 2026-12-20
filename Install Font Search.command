#!/bin/zsh
# Font Search installer. Double-click this file in Finder.
# Running it again updates Font Search and keeps your fonts' descriptions.

DIR="${0:A:h}"
export PATH="$HOME/.local/bin:$PATH"
APP="$HOME/Applications/Font Search.app"
SERVICE="font-search-anthropic"
FS="$HOME/.local/bin/fontsearch"

step() { print -P "\n%B$1%b" }
ok()   { print -P "%F{green}✓%f $1" }

fail() {
  print -P "\n%F{red}%BThe installation stopped.%b%f $1"
  print "Send a photo of this window to the person who gave you Font Search."
  print "Push Return to close this window."
  read
  exit 1
}

dialog() {  # dialog "message" "Button 1" "Button 2" -> prints the button clicked
  osascript -e "button returned of (display dialog \"$1\" with title \"Font Search\" buttons {\"$2\", \"$3\"} default button \"$3\" with icon note)" 2>/dev/null
}

clear
print -P "%BFont Search installer%b"
print "This window shows the progress. Do not close it before it says that the installation is complete."

# ------------------------------------------------------------------ 1. uv
step "Step 1 of 6: Install the helper tool (uv)"
if command -v uv >/dev/null 2>&1; then
  ok "uv is already installed."
else
  curl -LsSf https://astral.sh/uv/install.sh | sh || fail "Could not install uv. Make sure that the internet connection is on."
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || fail "uv is not available after the installation."
  ok "uv is installed."
fi

# ------------------------------------------------------------------ 2. Font Search
step "Step 2 of 6: Install Font Search"
"$FS" stop >/dev/null 2>&1
uv tool install --force --reinstall --quiet "$DIR" || fail "Could not install Font Search."
ok "Font Search is installed."

# ------------------------------------------------------------------ 3. API key
step "Step 3 of 6: The API key"
if security find-generic-password -s "$SERVICE" >/dev/null 2>&1 && "$FS" check-key >/dev/null 2>&1; then
  ok "The API key is already installed and it works."
else
  for attempt in 1 2 3; do
    KEY=$(osascript -e 'text returned of (display dialog "Paste your Anthropic API key here, then click OK." & return & return & "You get the key from console.anthropic.com, on the API Keys page." default answer "" with hidden answer with title "Font Search" buttons {"Cancel", "OK"} default button "OK" with icon note)' 2>/dev/null) \
      || fail "You cancelled the API key. Double-click the installer again when you have the key."
    KEY="${KEY//[[:space:]]/}"
    [[ -z "$KEY" ]] && continue
    security add-generic-password -U -a "$USER" -s "$SERVICE" -w "$KEY" || fail "Could not save the key in the Keychain."
    unset KEY
    if "$FS" check-key >/dev/null 2>&1; then
      ok "The API key works. It is saved in your Keychain."
      break
    fi
    if [[ $attempt == 3 ]]; then
      fail "The API key does not work. Make sure that you copied all of it and that your account has credit."
    fi
    osascript -e 'display dialog "The API key does not work. Make sure that you copied all of the key, and that your Anthropic account has credit." with title "Font Search" buttons {"Try again"} default button 1 with icon caution' >/dev/null 2>&1
  done
fi

# ------------------------------------------------------------------ 4. font folders
step "Step 4 of 6: Font folders"
"$FS" setup >/dev/null 2>&1
ANSWER=$(dialog "Font Search always looks in the font folder of your Mac.\n\nDo you also keep fonts in other folders?" "No" "Yes, select folders")
if [[ "$ANSWER" == "Yes, select folders" ]]; then
  FOLDERS=$(osascript -e 'set fs to choose folder with prompt "Select your font folders. Hold the Command key to select more than one." with multiple selections allowed' \
                      -e 'set out to ""' -e 'repeat with f in fs' -e 'set out to out & POSIX path of f & linefeed' -e 'end repeat' -e 'return out' 2>/dev/null)
  while IFS= read -r folder; do
    [[ -n "$folder" ]] && "$FS" add-folder "$folder" >/dev/null && ok "Added $folder"
  done <<< "$FOLDERS"
fi
ok "Font folders are set."

# ------------------------------------------------------------------ 5. read and describe fonts
step "Step 5 of 6: Read and describe your fonts"
print "The AI looks at each font one time. For many fonts this can take 10 to 20 minutes."
"$FS" scan || fail "Could not read the fonts."
"$FS" tag --yes || print "Some fonts were not described. Font Search tries again the next time that it starts."
ok "Your fonts are ready."

# ------------------------------------------------------------------ 6. the app
step "Step 6 of 6: Make the Font Search app"
mkdir -p "$HOME/Applications"
rm -rf "$APP"
osacompile -o "$APP" -e 'do shell script quoted form of (POSIX path of (path to home folder) & ".local/bin/fontsearch") & " open > /dev/null 2>&1"' \
  || fail "Could not make the app."
"$FS" make-icon "$APP/Contents/Resources/applet.icns" >/dev/null 2>&1
touch "$APP"
ok "The Font Search app is in the Applications folder of your home folder."

print -P "\n%B%F{green}The installation is complete.%f%b"
print "Font Search opens in your web browser now."
print "Next time, open the Font Search app. You can drag it to the Dock."
open "$APP"
print "\nPush Return to close this window."
read
