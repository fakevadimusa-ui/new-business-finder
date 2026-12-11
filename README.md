# New Business Finder

Finds businesses that **just opened in your city** (from the city's new business-license list),
throws out chains, checks which ones **have no real website**, and gives you a **call sheet**
with their phone numbers and emails, so you can offer to build them one.

It's built to be run **by Claude Code**. You don't need to know how to code.

## What you need
- A Mac (or Windows/Linux) with **Python 3** and **Claude Code** installed
- **Google Chrome** with the **Claude in Chrome** extension (Claude uses it to Google each business)

## Start (5 minutes, once)
1. Download this folder (green **Code** button → **Download ZIP**, or `git clone`).
2. Open Terminal in the folder and run: `./setup.sh`
3. Run `claude` in the folder and say:

   > **Find new businesses in [your city, state] that don't have a website, and make me a call sheet.**

Claude reads `CLAUDE.md` and does the rest: finds your city's license list, pulls it, checks each
business on Google, and builds `call-sheet.html` (tap a phone number to call).

## Heads-up
- Every city publishes new licenses differently. Claude figures out which way yours does
  (online search, SmartGov portal, or monthly PDF reports). Some cities have no public list — then
  Claude will tell you and offer a records-request email to the city clerk (it won't send it without you).
- City websites go down a lot. The finder retries on its own.
- Claude never sends emails, texts, or calls anyone for you. You do the reaching out.
- The data is public business-license info. Be respectful: don't spam, honor "no thanks".
