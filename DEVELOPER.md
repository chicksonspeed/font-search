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
DMG and never see Terminal ([user guide](docs/USER-GUIDE.md)). The app starts the engine as a child process
(`python -m fontsearch.cli serve --refresh`), keeps the API key in the Keychain and passes it in the
environment, and stops the engine when it quits.

```zsh
cd mac
swift build && .build/debug/FontSearch      # quick run, uses an engine installed with uv (below)
scripts/build-app.zsh --install             # self-contained app in ~/Applications
scripts/build-app.zsh --dmg                 # plus mac/build/Font-Search-<version>.dmg for a release
```

The app is signed ad hoc, not with a Developer ID, so on another Mac it must be approved once under
Privacy & Security ([user guide](docs/USER-GUIDE.md), section 4). Apple Silicon only for now.

### Updates and releases

The app updates itself from GitHub releases (`Updater.swift`, `UpdateBar.swift`). At launch (after 4 s)
and every 6 hours it reads `https://api.github.com/repos/chicksonspeed/font-search/releases/latest`
(unauthenticated; drafts and pre-releases are ignored). If `tag_name` is newer than
`CFBundleShortVersionString`, a bar at the top of the window offers **Yes, Install** / **Later**
(Later hides it for 24 hours; Settings and *Font Search › Check for Updates…* check on demand).

Installing downloads the `Font-Search-*.dmg` asset and refuses it unless:
- its SHA-256 equals the asset's `digest` from the GitHub API, or the `<dmg>.sha256` file next to it;
- the app inside has the same bundle id, a higher version, and passes `codesign --verify --deep --strict`.

Then a small zsh helper waits for the app and the engine it started to quit, moves the old bundle aside,
moves the new one into place, opens it, and removes the download (log:
`~/Library/Application Support/FontSearch/update.log`). If the swap fails it puts the old app back. If the
app's folder isn't writable, the bar offers the download page instead. Data is untouched; the engine migrates
`index.db` itself on first start.

Because the build is ad-hoc signed, macOS treats each version as a new app: expect the Keychain prompt for
the API key and the folder-access prompt (e.g. Downloads) once after each update. A Developer ID signature
would remove both.

To publish a release:

```zsh
cd mac
./scripts/build-app.zsh --dmg            # VERSION in the script; writes build/Font-Search-<v>.dmg and .dmg.sha256
gh release create v<version> build/Font-Search-<v>.dmg build/Font-Search-<v>.dmg.sha256 --title "Font Search <v>" --notes-file notes.md
```

The asset name must start with `Font-Search` and end in `.dmg`. Also bump `version` in `pyproject.toml`.

To test the updater without GitHub, build a second version with `FS_VERSION=1.1.1 ./scripts/build-app.zsh --dmg`,
serve a JSON file shaped like the GitHub release (with `digest`) from `python3 -m http.server`, and start the
older app with `--args -updateFeedURL http://127.0.0.1:<port>/latest.json` (`-updateInstallNow YES` presses
Install for you).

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
uv tool install --editable .            # puts `fontsearch` on your PATH (docs/USER-GUIDE.md has the non-developer steps)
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
- `fontsearch tags` lists every tag with how many fonts carry it, the library's free-form tags and
  your keywords. `fontsearch keyword add pastel cute dreamy rounded` teaches a word for the whole
  library (stored in `index.db`, no AI, no retagging); `keyword list` / `keyword remove pastel`.

`fontsearch open` starts the web app in the background (port 5791 or the next free one) and opens the browser;
`fontsearch serve --open` runs it in the foreground instead. Either way you get live previews,
tag editing, and image search by dropping or pasting an image anywhere on the page.

## Vibe Search

`fontsearch vibe "a luxury hotel run by vampires"` (or Return in the app) asks Claude once for a
creative brief and three directions, validates the answer, and ranks the library locally for each
direction. `--refine "make it more expensive"` refines it, `--regenerate` bypasses the cache, `--json`
prints the whole session. The first run shows the privacy notice; `--yes` accepts it.

| Layer | Module | Notes |
| --- | --- | --- |
| Intent | `vibe.detect_intent` | Local. Vocabulary coverage, installed family names, connecting phrases ("run by", "if", "feels like"), scene words vs style words, combined moods. Length alone never decides. |
| Interpretation | `vibe_prompt.py`, `vibe.call_model` | One request: brief + 3 directions through a tool schema. The current vocabulary and the library's common free-form tags are sent; font names, paths and history never are. Model: `vibe_model` in `config.toml` (default `claude-sonnet-5-5`). |
| Validation | `vibe_models.validate` | Pydantic models. Weights clamped to 0–1, synonyms normalised onto the vocabulary, unknown terms kept as `concepts` for text search, empty / duplicate / near-identical directions dropped. Raises when nothing usable is left. |
| Constraints | `vibe.parse_constraints` | Hard requirements parsed locally from the user's words (italic, variable, mono, Swedish, Cyrillic/Greek, bold or heavier, lowercase, exclusions like "no script") and enforced through font metadata. Licence, kerning etc. are reported as not checkable. |
| Ranking | `vibe.rank_direction` | Normalised components, initial weights: tags 40 %, semantic 25 %, mood 15 %, descriptions/free tags 10 %, verified file facts 10 %. Mood tags are scored separately from other tags, and the keyword part reads only descriptions and free-form tags, so nothing counts twice. Missing components (no embeddings, no mood attributes) hand their weight to the rest. Avoided tags lower the score; explicit exclusions remove fonts. |
| Diversity | `vibe.diversify` | MMR over tag-set overlap; at most two cuts of one family line in the top 12 while good alternatives exist; a weak match never overtakes on diversity alone. "All matches" blends directions, removes duplicate families and interleaves so one direction doesn't fill the first screen. |
| Explanations | `vibe.explain` | Built from the font's matched tags, description words and file facts (weights, italics). No AI, no percentages. |
| Sessions | `vibe_session.py` | In memory. Structured edits (weight, add, remove, avoid, lock) re-rank locally. Refinements send the current interpretation, the newest instruction and at most four earlier ones; locked and user-added tags and removals survive. Undo/redo (30 steps) and reset to the first interpretation. |
| Cache | `vibe_cache` table | Validated raw answers keyed on normalised query, refinement context, model, `PROMPT_VERSION`, vocabulary version and options. Results are never cached: a changed library is re-ranked. |

Settings live in the `settings` table: `vibe_enabled`, `vibe_consent`, `vibe_cache`, `vibe_history`
(off by default; when on, recent Vibe searches go to `vibe_history`). Ordinary searches never call the AI.

API (all writes need the `X-Font-Search: 1` header; endpoints are thread-pooled so Claude never blocks
the event loop): `GET /api/vibe/intent`, `POST /api/vibe/interpret`, `/refine`, `/regenerate`,
`/search` (local edits and filter changes), `/undo`, `/redo`, `/reset`, `/keyword`, `GET|POST /api/vibe/settings`,
`POST /api/vibe/cache/clear`, `GET /api/vocab`, `GET|POST /api/keywords`, `POST /api/keywords/delete`.
Every Vibe answer carries the `request_id` it was sent with, so the app drops stale answers. When Claude
can't be used (no key, offline, rate limit, timeout, malformed answer, consent missing, turned off) the
interpret endpoint returns `ok: false`, the reason, and ordinary local results.

Benchmark: `tests/vibe_benchmark.json` holds 60 queries in 10 categories. `fontsearch vibe-bench` checks
the local intent detector against all of them; `fontsearch vibe-bench --live --report out.json` also asks
Claude (paid, one request per query) and scores three directions, distinctness, expected characteristics,
avoided values, requirements and whether every direction finds fonts in your library.

### Migration

None needed. On first start the engine adds the new tables and rebuilds the keyword index with word
stemming (a few seconds, from data already in `index.db`). Fonts are not described again. The app expects
engine API version 3 and starts its own bundled engine if an older one is running.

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
| search | vocabulary + ~800 everyday words (`lexicon.py`), the library's own free-form tags, your keywords, simple stemming, an SQLite FTS5 keyword index, and optional local embeddings, blended into one score |
| vibe | one Claude request turns a description into a brief and three weighted directions; ranking, constraints and explanations stay local |
| image | Claude Sonnet describes the type in (or suited to) the image in the same vocabulary, then the normal search runs |

## Development

```zsh
uv sync --extra dev
FONTSEARCH_TEST_FONTS=~/Library/Fonts uv run pytest
```

`tests/test_vibe.py` needs no font files and makes no API calls: it builds a synthetic library in
SQLite and uses a fake Anthropic client. `tests/test_pipeline.py` needs a folder with the Google Fonts
it lists (it skips otherwise).

## Brand assets

`assets/brand/` holds the logotype (`font-search-logotype.svg`, the animated `font-search-logotype-animated.svg`, and `-light` versions for dark backgrounds), the logo: `font-search-dark.svg` and `font-search-light.svg` (app-icon tile),
`font-search-mark.svg` (mark only, transparent), and the glass app icon (`.png`, `.icns`).
The app uses the glass icon at large sizes and the flat dark mark at 128 px and below.

## License

MIT. See [LICENSE](LICENSE).
