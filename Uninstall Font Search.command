#!/bin/zsh
# Removes Font Search. Your font files are not touched.

export PATH="$HOME/.local/bin:$PATH"
APP="$HOME/Applications/Font Search.app"
DATA="$HOME/Library/Application Support/FontSearch"

clear
print -P "%BRemove Font Search%b"

ANSWER=$(osascript -e 'button returned of (display dialog "Remove Font Search from this Mac?" & return & return & "Your fonts are not changed." with title "Font Search" buttons {"Cancel", "Remove"} default button "Cancel" with icon caution)' 2>/dev/null)
[[ "$ANSWER" != "Remove" ]] && { print "Nothing was removed."; exit 0; }

fontsearch stop >/dev/null 2>&1
uv tool uninstall fontsearch >/dev/null 2>&1
rm -rf "$APP"
print "Font Search is removed."

ANSWER=$(osascript -e 'button returned of (display dialog "Also delete the font descriptions and the API key?" & return & return & "If you install Font Search again, the AI must describe the fonts again." with title "Font Search" buttons {"Keep them", "Delete them"} default button "Keep them" with icon caution)' 2>/dev/null)
if [[ "$ANSWER" == "Delete them" ]]; then
  rm -rf "$DATA"
  security delete-generic-password -s font-search-anthropic >/dev/null 2>&1
  print "The font descriptions and the API key are deleted."
fi

print "\nPush Return to close this window."
read
