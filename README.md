<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/font-search-logotype-animated-light.svg">
    <img src="assets/brand/font-search-logotype-animated.svg" alt="Font Search: find fonts by mood, style or reference" width="640">
  </picture>
</p>

<p align="center">
  <img src="docs/screenshots/search-dark.png" alt="Font Search in dark mode: a search for wedding invitation elegant shows script fonts" width="800">
</p>

<table>
  <tr>
    <td><img src="docs/screenshots/search-light.png" alt="Font Search in light mode: a search for retro 70s groovy"></td>
    <td><img src="docs/screenshots/picture-search.png" alt="Search by picture: a Halloween poster finds dripping horror fonts"></td>
  </tr>
  <tr>
    <td align="center">Search with words</td>
    <td align="center">Search with a picture</td>
  </tr>
</table>

**[Download Font Search for Mac](https://github.com/chicksonspeed/font-search/releases/latest)** (Apple silicon, macOS 14 or newer)

# Font Search: user guide

This guide is written in ASD-STE100 Simplified Technical English.

## 1. What Font Search does

Font Search finds fonts on your Mac. You type words that describe the font that you want. Examples are "spooky", "elegant wedding" and "friendly handwriting for kids".

You can also give Font Search a picture. Font Search then finds fonts that look like the letters in the picture.

Font Search uses an AI (Claude) one time to look at each font. The AI writes words that describe each font. After that, the search uses only your Mac.

Font Search does not change your fonts. It only reads them.

## 2. What you must have

- A Mac with an Apple processor (M1 or newer) and macOS 14 Sonoma or newer.
- An internet connection.
- An Anthropic API key. Section 3 tells you how to get one.

## 3. Get an API key

The API key lets Font Search use the AI. The AI is not free. You pay a small quantity of money each time that the AI looks at fonts or at a picture.

CAUTION: Keep your API key secret. Do not send it in an email or a message. A person who has your key can use your money.

1. Go to the website [console.anthropic.com](https://console.anthropic.com).
2. Make an account, or log in.
3. Go to the "Billing" page and add a small quantity of money.
4. Go to the "API Keys" page.
5. Click "Create Key".
6. Click "Copy". Keep the website open until the setup is complete.

## 4. Install Font Search

1. Go to the [Releases page](https://github.com/chicksonspeed/font-search/releases/latest).
2. Click the file that ends with ".dmg" to download it.
3. Open the downloaded file. A window opens.
4. Drag "Font Search" onto the "Applications" folder in that window.
5. Open the Applications folder in Finder.
6. Double-click "Font Search".

### If your Mac does not open Font Search

The first time, your Mac can say that it cannot make sure that Font Search is safe. This is because Font Search does not come from the App Store. Do this procedure one time:

1. Click "Done". Do not click "Move to Trash".
2. Open the Apple menu and click "System Settings".
3. Click "Privacy & Security".
4. Scroll down to the "Security" part. Find the text "Font Search was blocked".
5. Click "Open Anyway".
6. Type your Mac password if your Mac asks for it.
7. Click "Open Anyway" again.

Font Search opens. Your Mac does not ask again.

## 5. Set up Font Search

The first time that Font Search opens, it shows four steps.

1. Read the welcome text. Click "Get started".
2. Click in the "API key" box. Push Command and V to paste your key. Click "Check key".
3. Font Search always uses the fonts that are installed on your Mac. If you keep fonts in other folders, click "Add folder…" and select the folders. Click "Describe my fonts".
4. The AI now looks at each font. For 800 fonts, this can take 10 to 20 minutes. You can click "Start searching" now. The AI continues in the background.

NOTE: A line at the bottom left of the window shows the progress.

## 6. Search for fonts

Type words in the search box at the top of the window. The results change while you type.

Each result shows a sample of the font. To change the sample text, type in the "Preview text" box. To change the size of the samples, move the slider next to it.

### Words that you can use

- Feelings: elegant, playful, spooky, friendly, aggressive, cute, calm.
- Times: victorian, art deco, 70s, 80s, 90s, futuristic.
- Uses: wedding, horror, christmas, kids, logo, poster, menu, sports.
- Shapes: condensed, rounded, heavy, thin, outline, dripping, hand-drawn.
- Names: type "like" and the name of a famous font, for example "like Futura".

To remove a type of font from the results, put a minus sign before the word. For example, "elegant -script" shows elegant fonts that are not script fonts.

To show only some fonts, use the list on the left side (for example "Script" or "Favorites"), or the "Filters" button.

### Search with a picture

Do one of these steps:

- Drag a picture onto the Font Search window.
- Copy a picture, then push Command and V in Font Search.
- Click the picture button at the top of the window, then select a picture.

Font Search tells you how it sees the letters in the picture. Then it shows fonts that look like them. To go back to the usual search, click "Clear".

### See and change the details of a font

1. Click a font in the results. The details panel on the right side shows the font.
2. To show the font file in Finder, click "Show in Finder".
3. To copy the name of the font, click "Copy name".
4. To keep the font in "Favorites", click the star.
5. To change the words that describe the font, click "Edit tags". Click a word to remove it. Type a new word and push Return to add it.

Your changes stay. The AI does not change them again.

NOTE: To show or hide the details panel, click the panel button at the top right of the window.

## 7. New fonts and new folders

Font Search finds new fonts automatically each time that it opens. The AI then describes the new fonts.

To look for new fonts while Font Search is open, push Command and R.

To add a font folder:

1. Open the "Font Search" menu and click "Settings".
2. In "Font folders", click "Add folder…".
3. Select the folder and click "Add".

## 8. Problems and solutions

| Problem | Solution |
| --- | --- |
| Your Mac does not open Font Search. | Do the procedure "If your Mac does not open Font Search" in section 4. |
| Font Search says "This API key doesn't work". | Make sure that you copied all of the key. Make sure that your Anthropic account has money (section 3, step 3). |
| Search by picture does not work. | Add your API key in Settings, in "Claude". |
| The search shows no results. | Use fewer words. Or use a different word with the same meaning. |
| A font shows in a plain font, not in its own font. | The font file has a problem. Font Search cannot show that font. |
| A font that you know is missing. | Make sure that the font is installed, or that its folder is in Settings, in "Font folders". Then push Command and R. |
| The AI describes a font incorrectly. | Change the words for that font (section 6). |

## 9. Remove Font Search

1. Quit Font Search.
2. Drag Font Search from the Applications folder to the Trash.

To also delete the font descriptions, open Font Search, open "Settings", and click "Show Font Search's Data Folder" before step 2. Then delete that folder.

Your fonts do not change.

## 10. Where Font Search keeps its data

Font Search keeps its data in this folder:

`~/Library/Application Support/FontSearch`

The API key is in your Keychain, with the name "font-search-anthropic".

Do not delete the data folder while you use Font Search. If you delete it, Font Search forgets all of the AI descriptions, and you must pay for them again.

## 11. License

Font Search is free software under the MIT license. See the LICENSE file.
