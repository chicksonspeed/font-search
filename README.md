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

Font Search uses an AI (Claude) one time to look at each font. The AI writes words that describe each font. After that, the usual search uses only your Mac.

You can also describe a world, for example "a luxury hotel run by vampires". Then the AI tells Font Search what the letters in that world look like (section 6, "Describe a world").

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

Font Search also knows approximately 800 usual words, for example "weird", "pastel", "vampire" or "truck". It changes them into the tags above.

To see all of the tags and how many fonts have each tag, click "Browse tags" at the bottom left of the window. Or push Command, Shift and T. Click a tag to search for it.

To remove a type of font from the results, put a minus sign before the word. For example, "elegant -script" shows elegant fonts that are not script fonts.

To show only some fonts, use the list on the left side (for example "Script" or "Favorites"), or the "Filters" button.

### Teach Font Search a word

You can give a word of your own to Font Search. The word then means some tags, for all of your fonts. Font Search does not use the AI for this, and it does not describe your fonts again.

1. Click "Browse tags".
2. Click "New Keyword".
3. Type the word, for example "pastel".
4. Click the tags that the word means, for example "cute", "dreamy" and "rounded".
5. Click "Save".

When a search has no results, Font Search shows the words that it does not know. Click "Teach" to give a meaning to the word.

### Describe a world (Vibe Search)

You can describe a person, a place, a story or a feeling. You do not have to know words about letters. Examples:

- A luxury hotel run by vampires
- If IKEA opened a nightclub in Berlin
- A wedding invitation designed by a death metal band
- Something luxurious without looking corporate

Above the results, select one of the three search modes:

| Mode | What it does |
| --- | --- |
| Auto | Usual searches stay on your Mac. When you describe a world and push Return, Font Search uses Vibe Search. |
| Literal | Font Search finds only the tags in your words. It does not send anything. |
| Vibe | When you push Return, Font Search always uses Vibe Search. |

To use Vibe Search:

1. Type the description in the search box.
2. Push Return.
3. The first time, Font Search tells you which data it sends. Read it, then click "Use Vibe Search".

Vibe Search shows "How I interpreted your search". This is a short creative brief, and the tags that Font Search uses. Below it, there are three directions. Each direction is a different interpretation, with its own results. "All matches" shows the best results from all three directions. Each font has one line that tells why it matches.

To change the search:

- To change how important a tag is, click the tag, then click "Essential", "Strong", "Some" or "A little".
- To remove fonts that have a tag, click the tag, then click "Don't Want This".
- To keep a tag when you refine the search, click the tag, then click "Lock".
- To remove a tag, click the tag, then click "Remove". To add a tag, click "Add".
- To change the search with words, type in the "Refine" box and push Return. For example: "make it more expensive", "less 1970s" or "same vibe, but for body text".
- To change the brief, click "Edit", change the text, then click "Apply".
- To get three new directions, click "Regenerate".
- To undo a change, click the undo arrow. To go back to the first interpretation, click "Original".
- To go back to a usual search, click "Search literally".

Changes to tags occur on your Mac and are immediate. "Refine", "Apply" and "Regenerate" send a new request to the AI.

To keep a direction as a word of your own, right-click the name of the direction, then click "Save as Keyword".

NOTE: Vibe Search sends your search text to Anthropic. It does not send your font files, your font names or your folders. Usual searches do not leave your Mac. Each Vibe Search costs a small quantity of money on your API key.

To stop Vibe Search, open Settings and set "Vibe Search" to off.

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

### Updates

Font Search looks for a new version when it starts, and then every 6 hours. When there is a new version, a bar shows at the top of the window: "New update available. Install now?"

- To install the update, click "Yes, Install". Font Search downloads the update, makes sure that the file is correct, and then starts again. Your fonts, tags and settings do not change.
- To install the update at a different time, click "Later". The bar comes back after 24 hours.
- To see what is new, click "What's new".
- To look for an update yourself, click "Font Search" in the menu bar, then click "Check for Updates".
- To stop the automatic check, open Settings and set "Check for updates automatically" to off.

After an update, macOS can ask again if Font Search can use your API key and your font folders. Click "Always Allow" and "Allow".

NOTE: Font Search 1.0.0 cannot update itself. To get version 1.1.0, install it one time from the download page (section 4). After that, Font Search updates itself.

## 8. Problems and solutions

| Problem | Solution |
| --- | --- |
| Your Mac does not open Font Search. | Do the procedure "If your Mac does not open Font Search" in section 4. |
| Font Search says "This API key doesn't work". | Make sure that you copied all of the key. Make sure that your Anthropic account has money (section 3, step 3). |
| Search by picture does not work. | Add your API key in Settings, in "Claude". |
| The search shows no results. | Use fewer words, or a different word with the same meaning. Click "Browse tags" to see the words that Font Search knows. Or teach the word to Font Search (section 6). |
| Vibe Search says "Can't reach Anthropic". | Make sure that your Mac has an internet connection, then click "Try Again". Font Search shows usual results while there is a problem. |
| Vibe Search says that a requirement stops all results. | Remove that requirement from the search, for example "only variable fonts". |
| The update bar says that the update cannot be installed. | Click "Open Download Page" and install the new version as in section 4. |
| Vibe Search does not start when you push Return. | Make sure that the mode is "Auto" or "Vibe". In "Auto", Font Search uses Vibe Search only when you describe a world. In "Vibe", it always does. |
| Many fonts show in a plain font, not in their own font. | macOS can ask if Font Search can read the folder with the fonts, for example "Downloads". Click "Allow". |
| One font shows in a plain font, not in its own font. | The font file has a problem. Font Search cannot show that font. |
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
