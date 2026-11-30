---
name: style
description: Add Arabic or English video effects to a talking-head video for Reels, TikTok and Shorts (headline, magazine cover, neon, glass widgets, newspaper match-cut, over-the-shoulder zoom, orbit, counter graph, strike, collage, plus a comment end card and a typing screen). Use when the user types /style, writes "ستايل", names one of the effects in Arabic or English, or asks to add an effect, sticker, arrow, zoom or animation to their video.
---

# style: 10 video effects + 2 tools, Arabic and English

The user is usually not technical and often writes in Arabic (any dialect). Reply in their language, keep it short and friendly, do the work for them, and never ask them to run commands.

All paths are relative to this skill's folder (the folder this SKILL.md is in). Use its absolute path in commands. On Windows the Python is `.venv\Scripts\python.exe` instead of `.venv/bin/python`.

## 1. First run: set up (once)
Run `bash scripts/setup.sh`. It prints `READY` when done (first time: 1 to 3 minutes).
- `NEED_FFMPEG`: install it for them (Mac `brew install ffmpeg`, Windows `winget install ffmpeg`, Linux `sudo apt install ffmpeg`).
- `NEED_PYTHON`: install Python 3.12 (Mac `brew install python@3.12`, Windows `winget install Python.Python.3.12`), then run setup again.
- `NEED_FRIBIDI`: Arabic letters need FriBiDi (Mac `brew install fribidi`, Linux `sudo apt install libfribidi0`), then run setup again.

## 2. Get the video, the effects and the words
- Video: the user drags it into the chat or gives a path. Vertical phone video with the face in frame works best.
- Effects: match their words (Arabic or English) to the table below. Unsure? Show them the table.
- Text: every word, number and line in an effect can be changed. Arabic text is written right-to-left with Arabic fonts automatically; English text uses English fonts. They can mix (for example an English card with an Arabic note). Use THEIR real numbers, handle and words when they give them.
- Colours: `color`, `accent`, `colors` accept names in English or Arabic: pink/روز, purple/موف, yellow/أصفر, green/أخضر, blue/أزرق, red/أحمر, gold/ذهبي, white/أبيض — or a hex like `#ff4fa3`.

## 3. Find the timing
- "on the word X" / "كي نقول ...": run `.venv/bin/python scripts/words.py <video>` (first run downloads a small speech model) and use those times.
- No timing given: one short question, or spread the effects across the clip. 2 to 3.5 seconds per effect looks best (zoom: 3+ seconds).

## 4. Draft, check, render
1. Write the plan next to their video as `<video-name>_style.json` (UTF-8):
   ```json
   {"effects": [
     {"fx": "headline", "start": 0.0, "end": 2.6, "text": "فيديو واحد…|10 ستايلات مختلفة", "hl": "10 ستايلات"},
     {"fx": "neon", "start": 3.0, "end": 5.4, "text": "SOCIAL"},
     {"fx": "counter", "start": 6.0, "end": 8.4, "to": "1.2M", "note": "في 30 يوم!", "color": "green"}
   ]}
   ```
   `fx` can be the English or the Arabic name.
2. Check frames first (fast): `.venv/bin/python scripts/style.py --plan <plan.json> <video> <folder>/check.png --still 1.5,4.2,7.3` (the middle of each effect). LOOK at the PNGs. If anything covers the face, is cut off or unreadable, fix the text, timing or options and check again.
3. Render: `.venv/bin/python scripts/style.py --plan <plan.json> <video> <video-name>_style.mp4`. Keeps their audio; 1080p by default, `--width 2160` for 4K (slower).
4. Tell them where the file is, in one line remind them to watch it before posting.

A single effect needs no plan: `.venv/bin/python scripts/style.py neon <video> <out.mp4> --start 3 --end 5.5 --text "SOCIAL" --opt color=pink`

## The effects
| # | `fx` | عربي | What it does | Options (all optional) |
|---|---|---|---|---|
| 1 | `headline` | عنوان | A cream card slides down with a 1–3 line headline, one phrase filling in a colour box with a shine; pushes the video down | `text` (lines with `\|`), `hl` (phrase to highlight), `bg`, `color` (ink), `accent` (box), `out=no` |
| 2 | `cover` | غلاف | Luxury magazine cover: gold-foil masthead behind the head with a shine sweep, issue line, gold frame, cover lines sliding in, warm grade, slow push | `text` (masthead), `lines` (3 with `\|`), `issue`, `color` (foil), `accent`, `push`, `lines_y` |
| 3 | `neon` | نيون | Room goes dark, a word flickers on in warm neon behind the head, rim light on the person | `text` (1–2 lines with `\|`), `color`, `dim` (0–1) |
| 4 | `glass` | زجاج | Frosted-glass widgets fill the screen: big stat counting up, profile with their face and a Follow button, views chart, mini reel, trending pill | `text` (big number), `label`, `title`, `name`, `handle`, `views`, `views_label`, `growth`, `pill`, `accent` |
| 5 | `news` | جرايد | Newspaper pages fill the wall and cut every beat; their word stays locked in a red box above the head; their shadow falls on the paper | `text` (the word), `color` (box), `beat` (seconds per page, default 0.24) |
| 6 | `zoom` | زوم | Over-the-shoulder: pushes into the top-left corner with a glass line graph beside or above the head, pulls back, then the top-right corner with a bar graph. Cards never cover the face | `text` (2 labels with `\|`), `to` (2 numbers with `\|`), `growth` (2 with `\|`), `colors` (2 with `\|`), `zoom` (max 2) |
| 7 | `orbit` | مدار | 8 looks of the person orbit the head in a tilted ring: behind at the top, passing under the chin at the front | `images` (folder of their reel covers), `views` (with `\|`), `count`, `size`, `speed`, `radius`, `accent` |
| 8 | `counter` | عدّاد | Big glass card under the chin: graph climbs, number counts, growth pill, marker arrow + handwritten note pointing at the number | `text` (label), `from`, `to`, `growth`, `note`, `color` (graph), `sticker_color` |
| 9 | `strike` | شطب | Huge word wipes in behind the head, a marker slash crosses it out with a camera shake; optional new word scribbled on top | `text`, `new`, `at` (seconds into the effect), `color` (slash), `new_color`, `word_color` |
| 10 | `collage` | كولاج | Black and white, giant bright word glowing behind the head, three bold lines slam in with shakes and film grain | `text` (word), `lines` (3 with `\|`), `color`, `tag`, `lines_y` |
| T1 | `comment` | كومنت | End card (covers the video): "Comment «WORD»", a pill line, their looks popping in as a grid, a marker arrow | `text` (keyword), `line1`, `line2`, `sub`, `images` (folder), `color`, `arrow_color`, `bg`, `ink` |
| T2 | `studio` | ستوديو | Typing screen (covers the video): "the studio", their round photo, a command typing itself, flash out | `text` (the command), `label` (e.g. `LOOK 3 / 10`), `title`, `color` |

Effects can overlap; they run in the order listed. Put camera effects (`zoom`, `cover`, `headline`, `collage`, `strike`) first when they overlap others.

## Rules
- Never cover the face. Graphics either sit behind the person (the person is cut out and drawn on top) or are placed clear of the face. If a check frame still shows something on the face, move it (`lines_y`), shorten the text, or change the timing.
- Zoom never goes past 2x, so the video stays sharp.
- Visuals only: no music or sound effects (CapCut works well for those).
- Numbers in examples are placeholders. Ask for their real numbers if the effect shows numbers.
