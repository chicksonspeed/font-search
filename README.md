<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/font-search-logotype-animated-light.svg">
    <img src="assets/brand/font-search-logotype-animated.svg" alt="Font Search: find fonts by mood, style or reference" width="640">
  </picture>
</p>

<h3 align="center">Find the right font in your own library, by describing it the way you'd describe it to a person.</h3>

<p align="center">
  Type <em>“spooky victorian”</em>, drop in a poster, or describe a whole world:<br>
  <em>“a luxury hotel run by vampires”</em>. Font Search knows every font on your Mac and shows you the ones that belong there.
</p>

<p align="center">
  <a href="https://github.com/chicksonspeed/font-search/releases/latest"><img src="https://img.shields.io/github/v/release/chicksonspeed/font-search?style=for-the-badge&label=Download%20for%20Mac&logo=apple&logoColor=white&color=292929" alt="Download Font Search for Mac" height="38"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-14%2B-292929?style=flat-square" alt="macOS 14 or later">
  <img src="https://img.shields.io/badge/Apple%20silicon-M1%2B-292929?style=flat-square" alt="Apple silicon">
  <img src="https://img.shields.io/badge/updates-built%20in-292929?style=flat-square" alt="Updates itself">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-292929?style=flat-square" alt="MIT license"></a>
</p>

<p align="center">
  <img src="docs/screenshots/vibe-light.png" alt="Vibe Search for “A luxury hotel run by vampires”: a creative brief, weighted tags, and three directions called Nocturne Grand, Blood Gold Blackletter and Deco After Dark" width="900">
</p>

<br>

## ✦ New: Vibe Search

**Describe the world, not the font.** You don't need to know what a didone or a grotesque is. Describe a place, a person, a feeling or an impossible brand, press Return, and Font Search works out what the lettering in that world looks like. Then it finds it in *your* collection.

| You type | Font Search comes back with three directions |
| --- | --- |
| *A luxury hotel run by vampires* | **Nocturne Grand** · **Blood Gold Blackletter** · **Deco After Dark** |
| *If IKEA opened a nightclub in Berlin* | **Showroom Floor** · **Allen Key Rave** · **Concrete Meatball** |
| *A font suitable for gay truck drivers from South America* | **Mudflap Glamour** · **Chrome Highway** · **Tender Trucker** |
| *Something luxurious without looking corporate* | Luxury in, corporate out, as a weighted “avoid” |

<sub>Real results from a real library. Titles change from run to run; that's the point.</sub>

- **A creative brief you can read and edit.** A short art-direction note on the world you described. Rewrite it and the directions follow.
- **Three genuinely different readings.** Each direction gets its own ranked fonts. *All matches* blends them without duplicates.
- **Tune it without starting over.** Click any tag to change how much it matters, mark it as unwanted, or lock it. The results re-rank instantly, on your Mac.
- **Refine in plain words.** *“Make it more expensive.”* *“Less 1970s.”* *“Same vibe, but for body text.”* Undo, redo, or go back to the original.
- **Requirements are rules, not suggestions.** *“Only italic”*, *“must support Swedish”*, *“nothing thinner than bold”* and *“no script”* are checked against the font files themselves.
- **Every font says why it's there.** *“Allen Key Rave: modular, techno, display and technical.”* Built from the font's real tags, never made up.

<p align="center">
  <img src="docs/screenshots/vibe-direction-dark.png" alt="The Allen Key Rave direction in dark mode, with its description and modular, techno fonts" width="860">
</p>

<details>
<summary><b>How it works</b></summary>
<br>

```mermaid
flowchart LR
    A["Your words"] --> B{"A plain search,<br/>or a whole world?"}
    B -- "plain" --> C["Tags and descriptions<br/>on your Mac"]
    B -- "a world" --> D["Claude writes a brief<br/>and three directions"]
    D --> E["Checked against<br/>the tag vocabulary"]
    E --> F["Ranked on your Mac<br/>against your fonts"]
    C --> G["Results"]
    F --> G
```

A quick local check decides whether your words are a plain search (*“bold condensed sans”*, *“Helvetica”*) or a whole idea. Only ideas go to Claude: one request returns the brief and all three directions. Font Search validates the answer against its own vocabulary, so Claude can't invent fonts you don't have. Then it ranks your library locally, mixing tag matches, mood, descriptions and what the font files can prove (weights, italics, character sets). Answers are cached, so repeating a search is instant and free.

</details>

> [!NOTE]
> **Your fonts never leave your Mac.** Vibe Search sends only the words you typed, and only when you press Return. Ordinary searches never call the AI. Vibe Search asks before it sends anything the first time, and you can switch it off in Settings.

<br>

## Everything else it does

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>Search like you talk</h3>
      “weird”, “pastel”, “gamer”, “brutalist”, “witchy”: about 800 everyday words are understood and turned into tags. Plurals and word endings match, and so do the words Claude wrote about your fonts. Searches don't come back empty.
    </td>
    <td width="50%" valign="top">
      <h3>Search with a picture</h3>
      Drop in a poster, a screenshot or a photo of a sign. Font Search reads the lettering and finds fonts in your library with the same feel.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="docs/screenshots/search-dark.png" alt="259 results for cyberpunk, in dark mode">
    </td>
    <td valign="top">
      <img src="docs/screenshots/picture-search.png" alt="Searching with a Halloween poster finds dripping horror fonts">
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>See every tag, teach your own</h3>
      <b>Browse tags</b> (⇧⌘T) lists every tag with how many fonts have it. Click one to search. Add a <b>keyword</b> of your own (<em>“pastel” = cute + dreamy + rounded</em>) and it works across your whole library at once. No AI, no re-tagging.
    </td>
    <td valign="top">
      <h3>Updates itself</h3>
      When a new version is out, a bar at the top of the window asks: <em>install now?</em> One click downloads it, checks it against its published checksum, and restarts. <b>Later</b> means later.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="docs/screenshots/tags.png" alt="The tag browser with counts for every kind, style and mood">
    </td>
    <td valign="top">
      <img src="docs/screenshots/update-bar.png" alt="A bar at the top of the window: New update available, install now? Later, Yes, Install">
    </td>
  </tr>
</table>

**And the basics, done properly:**

- **Real previews.** Every result is drawn in its own font, with your own sample text and size. Fonts are loaded for this app only; nothing is installed system-wide.
- **Details at a glance.** Kind, style, mood, era, use, character set and every weight, in a side panel. Fix any tag by hand and your edit wins.
- **Favorites, kinds and recently added** in the sidebar. **Show in Finder** and **Copy name** in one click.
- **Light and dark, small and large.** Graphite rather than blue, and a layout that still works in a narrow window.
- **Looks after itself.** New fonts in your folders are found and described automatically (⌘R to look now).

<br>

## Get started

1. **[Download Font Search](https://github.com/chicksonspeed/font-search/releases/latest)**, open the disk image and drag the app to **Applications**.
2. Open it. The first time, macOS asks you to confirm in **System Settings › Privacy & Security › Open Anyway**.
3. Paste an [Anthropic API key](https://console.anthropic.com/) and choose your font folders. Font Search describes each font once (a small, one-time cost), and from then on searching is free and local.

**You need** an Apple silicon Mac (M1 or later), macOS 14 or later, and an Anthropic API key.

📖 **[Read the full step-by-step guide](docs/USER-GUIDE.md)**: setup, every search mode, Vibe Search, keywords, updates and troubleshooting, written in plain [Simplified Technical English](https://www.asd-ste100.org/).

<br>

## For developers

Font Search is a native SwiftUI app with a bundled Python engine (FastAPI, SQLite FTS5, fontTools). Claude describes each font once and interprets Vibe searches; everything else runs locally. The engine also works on its own:

```zsh
fontsearch search "spooky victorian -script"
fontsearch vibe "a luxury hotel run by vampires" --refine "less spooky, more expensive"
fontsearch tags
fontsearch keyword add pastel cute dreamy rounded
```

Architecture, API, the Vibe Search pipeline, tests (no paid API calls), the 60-query benchmark and how to cut a release are in **[DEVELOPER.md](DEVELOPER.md)**.

<br>

<p align="center">
  <sub>MIT licensed · made by <a href="https://github.com/chicksonspeed">chicksonspeed</a></sub>
</p>
