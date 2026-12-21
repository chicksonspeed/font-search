<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/font-search-logotype-light.svg">
    <img src="assets/brand/font-search-logotype.svg" alt="Font Search: find fonts by mood, style or reference" width="480">
  </picture>
</p>

# Font Search: developer notes

Search a local font library by mood, genre, era, style or a reference image, with no tagging by hand.

Claude looks at a rendered specimen of each font family **once** and tags it from a fixed vocabulary
(classification, mood, era, genre, features, plus a short description and "resembles"). After that,
searching is local, free and instant. Only image searches call the AI again, once per image.

```
fontsearch search spooky victorian condensed
fontsearch search "friendly rounded sans for a kids app" --swedish
fontsearch search elegant wedding -script
fontsearch image ~/Desktop/poster.jpg
fontsearch serve --open        # web app with live previews
```

## Mac app

`mac/` is the SwiftUI app. It bundles its own Python and this engine, so users install one app from a
DMG and never see Terminal (README.md). The app starts the engine as a child process
(`python -m fontsearch.cli serve --refresh`), keeps the API key in the Keychain and passes it in the
environment, and stops the engine when it quits.

```zsh
cd mac
swift build && .build/debug/FontSearch      # quick run, uses an engine installed with uv (below)
scripts/build-app.zsh --install             # self-contained app in ~/Applications
scripts/build-app.zsh --dmg                 # plus mac/build/Font-Search-<version>.dmg for a release
```

The app is signed ad hoc, not with a Developer ID, so on another Mac it must be approved once under
Privacy & Security (README.md, section 4). Apple Silicon only for now.

## Command line and web app

`Install Font Search.command` is the older Terminal-based installer for the command line tool and the
web app. It installs uv and the
tool, stores the API key, asks for font folders, scans and tags, and makes `~/Applications/Font Search.app`,
which runs `fontsearch open`: a background server that rescans and tags new fonts on every launch.
`fontsearch stop` (or Quit in the page) stops it.

Manual install:

Needs [uv](https://docs.astral.sh/uv/) (`brew install uv`).

```zsh
cd ~/Projects/font-search
uv tool install --editable .            # puts `fontsearch` on your PATH (README.md has the non-developer steps)
# optional: local semantic search ("creepy" also finds "horror"), ~130 MB model on first use
uv tool install --editable '.[semantic]' --force
```

## API key

Tagging and image search use the Anthropic API. Create a key at
[console.anthropic.com](https://console.anthropic.com) → API Keys, add some credit under Billing, then
store it in your Keychain:

```zsh
security add-generic-password -a "$USER" -s font-search-anthropic -w
```

It prompts for the key, so it never lands in your shell history. The first time the tool reads it,
macOS may ask whether to allow access: choose **Always Allow**. Setting `ANTHROPIC_API_KEY` in the
environment works too.

## First run

```zsh
fontsearch setup                         # shows data folder, font folders, key status
fontsearch add-folder ~/Fonts "~/Library/Mobile Documents/com~apple~CloudDocs/Fonts"
fontsearch scan                          # reads every font, groups families, renders specimens
fontsearch estimate                      # token estimate before spending anything
fontsearch tag --limit 20                # tag 20 families first and check the results
fontsearch search playful                # does it look right?
fontsearch tag --batch                   # tag the rest at half price (usually done within an hour)
fontsearch batch collect                 # apply the batch results
```

`fontsearch scan` is incremental, so run it again whenever fonts are added or removed, then
`fontsearch tag` to tag only the new families.

## Searching

- Plain words map onto the vocabulary, including everyday synonyms: *creepy*, *fancy*, *8-bit*,
  *70s*, *cursive*, *for a band*, *coffee shop menu*.
- Exclude with `-word`, `not word`, `no word` or `without word`: `elegant -script`.
- Names and look-alikes work too: `like Futura`, `Cooper`.
- Filters: `--italic`, `--variable`, `--mono`, `--swedish` (has åäö), `--script cyrillic`,
  `--min-weight 800` (has a black weight), `--max-weight 200` (has a thin weight).
- `--json` prints machine-readable results.

`fontsearch open` starts the web app in the background (port 5791 or the next free one) and opens the browser;
`fontsearch serve --open` runs it in the foreground instead. Either way you get live previews,
tag editing, and image search by dropping or pasting an image anywhere on the page.

## Fixing tags

```zsh
fontsearch show Lobster
fontsearch edit Lobster --add mood:retro genre:coffee-shop --remove era:1950s
```

Manual edits always win, including after `fontsearch tag --retag`. In the web app, click a font to
edit its tags. `fontsearch export tags.json` and `fontsearch import tags.json` back them up.

## Where things live

Everything is in `~/Library/Application Support/FontSearch/`: `config.toml` (font folders, models,
preview text, port), `index.db` (SQLite) and `specimens/` (the PNGs the AI saw). Font files are only
read, never changed. Only the rendered specimen images are sent to the API, never the font files.

## How it works

| Step | What happens |
| --- | --- |
| scan | fontTools reads each file's names, weights, widths, italics, variable axes and character coverage, and groups files into families |
| specimens | Pillow renders one PNG per family: alphabet, numbers, åäö, a sentence, plus the lightest, heaviest and italic styles |
| tag | Claude Haiku returns tags through a strict schema; values outside the vocabulary are kept as free "extra" tags |
| search | vocabulary + synonym matching, an SQLite FTS5 keyword index, and optional local embeddings, blended into one score |
| image | Claude Sonnet describes the type in (or suited to) the image in the same vocabulary, then the normal search runs |

## Development

```zsh
uv sync --extra dev
FONTSEARCH_TEST_FONTS=~/Library/Fonts uv run pytest
```

## Brand assets

`assets/brand/` holds the logotype (`font-search-logotype.svg`, the animated `font-search-logotype-animated.svg`, and `-light` versions for dark backgrounds), the logo: `font-search-dark.svg` and `font-search-light.svg` (app-icon tile),
`font-search-mark.svg` (mark only, transparent), and the glass app icon (`.png`, `.icns`).
The app uses the glass icon at large sizes and the flat dark mark at 128 px and below.

## License

MIT. See [LICENSE](LICENSE).
