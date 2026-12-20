<img src="assets/brand/font-search-glass.png" alt="Font Search app icon" width="128">

# Font Search: user guide

This guide is written in ASD-STE100 Simplified Technical English.

## 1. What Font Search does

Font Search finds fonts on your Mac. You type words that describe the font that you want. Examples are "spooky", "elegant wedding" and "friendly handwriting for kids".

You can also give Font Search a picture. Font Search then finds fonts that look like the letters in the picture.

Font Search uses an AI (Claude) one time to look at each font. The AI writes words that describe each font. After that, the search uses only your Mac.

Font Search does not change your fonts. It only reads them.

## 2. What you must have

- A Mac.
- An internet connection.
- The "font-search" folder that you got from your friend.
- An Anthropic API key. Section 3 tells you how to get one.

## 3. Get an API key

The API key lets Font Search use the AI. The AI is not free. You pay a small quantity of money each time that the AI looks at fonts or at a picture.

CAUTION: Keep your API key secret. Do not send it in an email or a message. A person who has your key can use your money.

1. Go to the website [console.anthropic.com](https://console.anthropic.com).
2. Make an account, or log in.
3. Go to the "Billing" page and add a small quantity of money.
4. Go to the "API Keys" page.
5. Click "Create Key".
6. Click "Copy". Keep the website open until the installation is complete.

## 4. Install Font Search

You do this procedure one time only.

1. Put the "font-search" folder in your Documents folder. Keep the folder after the installation.
2. Open the "font-search" folder.
3. Double-click "Install Font Search".
4. A Terminal window opens. It shows the progress of the installation. Do not close it.
5. A window asks for your API key. Push Command and V to paste the key. Then click "OK".
6. A window asks if you keep fonts in other folders. Do one of these steps:
    - If all of your fonts are installed on your Mac, click "No".
    - If you keep fonts in other folders, click "Yes, select folders". Select the folders, then click "Choose".
7. Wait. The AI now looks at each font. For 800 fonts, this can take 10 to 20 minutes.
8. When the Terminal window shows "The installation is complete", Font Search opens in your web browser.
9. Push Return to close the Terminal window.

### If your Mac does not open "Install Font Search"

Your Mac can say that it cannot open the file, or that it cannot make sure that the file is safe. Then do this procedure:

1. Push Command and Space at the same time. Type "Terminal" and push Return.
2. Type `zsh` and one space. Do not push Return.
3. Drag the "Install Font Search" file from the "font-search" folder into the Terminal window.
4. Push Return. Then continue with step 4 of the procedure above.

## 5. Open Font Search

1. Push Command and Space at the same time.
2. Type "Font Search" and push Return.
3. Font Search opens in your web browser.

The Font Search app is in the "Applications" folder of your home folder. To open it faster next time, drag the app to the Dock.

## 6. Search for fonts

Type words in the search box at the top. The results change while you type.

Each result shows a sample of the font. To change the sample text, type in the box below the search box. To change the size of the samples, move the slider.

### Words that you can use

- Feelings: elegant, playful, spooky, friendly, aggressive, cute, calm.
- Times: victorian, art deco, 70s, 80s, 90s, futuristic.
- Uses: wedding, horror, christmas, kids, logo, poster, menu, sports.
- Shapes: condensed, rounded, heavy, thin, outline, dripping, hand-drawn.
- Names: type "like" and the name of a famous font, for example "like Futura".

To remove a type of font from the results, put a minus sign before the word. For example, "elegant -script" shows elegant fonts that are not script fonts.

Use the check boxes to show only fonts with italics, fonts with å ä ö, and other special fonts.

### Search with a picture

1. Find a picture that shows letters that you like. The picture can be a poster, a logo or a screenshot.
2. Drag the picture onto the Font Search page.

Font Search tells you how it sees the letters in the picture. Then it shows fonts that look like them.

NOTE: You can also copy a picture and push Command and V on the Font Search page.

### See and change the words for a font

1. Click a font in the results. A panel opens on the right side.
2. The panel shows the words that describe the font, and all of its styles.
3. To remove a word, click the × next to the word.
4. To add a word, select a group, type the word, and click "Add".
5. To show the font file in Finder, click "Show in Finder".

Your changes stay. The AI does not change them again.

## 7. Close Font Search

Click "Quit" at the top of the Font Search page. Then close the browser tab.

NOTE: If you only close the browser tab, Font Search continues to run. This is not a problem. It uses almost no power.

## 8. New fonts

Font Search finds new fonts automatically. When you open Font Search, it looks for fonts that you added or removed. The AI then describes the new fonts. A blue line at the top shows the progress.

To look for new fonts while Font Search is open, click "Look for new fonts".

To add a new font folder, double-click "Install Font Search" again. Click "Yes, select folders" and select the new folder. The installer keeps your API key and all of the font descriptions.

## 9. Problems and solutions

| Problem | Solution |
| --- | --- |
| The Mac does not open "Install Font Search". | Do the procedure "If your Mac does not open Install Font Search" in section 4. |
| The installer says "The API key does not work". | Make sure that you copied all of the key. Make sure that your Anthropic account has money (section 3, step 3). Then double-click "Install Font Search" again. |
| The browser shows "This site can't be reached". | Font Search is closed. Open it again (section 5). |
| The search shows no results. | Use fewer words. Or use a different word with the same meaning. |
| A font shows "(preview unavailable)". | The font file has a problem. Font Search cannot show that font. |
| A font that you know is missing. | Make sure that the font is installed on your Mac, or that it is in a folder that you selected. Then click "Look for new fonts". |
| The AI describes a font incorrectly. | Change the words for that font (section 6). |

## 10. Remove Font Search

1. Open the "font-search" folder.
2. Double-click "Uninstall Font Search".
3. Click "Remove".
4. A window asks if you also want to delete the font descriptions and the API key. Click "Keep them" or "Delete them".

Your fonts do not change.

## 11. Where Font Search keeps its data

Font Search keeps its data in this folder:

`~/Library/Application Support/FontSearch`

Do not delete this folder. If you delete it, Font Search forgets all of the AI descriptions, and you must pay for them again.

## 12. License

Font Search is free software under the MIT license. See the LICENSE file.
