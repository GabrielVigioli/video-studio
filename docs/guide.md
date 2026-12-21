# Guide

[Back to the README](../README.md)

The screenshots show *How It's Built*, a channel made with the author's own Blender engine, which is not included.

## Make a video

0. **Try the example first (optional).** On the welcome page click **Open the example channel**, or click **New channel**, then **Start from an example channel**. Ask its chat for a video about any fact and follow the steps below.
1. **Create a channel.** Click **New channel** in the sidebar. Give it a name and paste references (YouTube links, a channel URL, or paths to mp4s), a description of the style, or both. Press **Create channel**.
2. **Approve the style.** Claude studies the references and writes a style report. Read it in the chat, ask for changes, and say OK. Claude then writes the channel's skill.
3. **Start an episode.** Press **New episode** or type in the chat, for example *"let's make a new video about the Lighthouse of Alexandria"*. Claude proposes ideas; you pick one.
4. **Approve the script.** The **Script** step shows the script. Edit it in place or ask for changes. Nothing renders before your OK.
5. **Check the test.** Claude makes the voice, stills and a low-resolution test. Open it with **Review**, leave notes on the frames, and press **Send to Claude**.
6. **Approve the final.** When the test is right, say so. Claude renders the final and writes the YouTube title and description. In *Review* mode, watch it and click **Approve final**. Claude then lists the test files it wants to delete and asks first, and proposes lessons for the channel's skill, one at a time, for your OK.
7. **Post it.** The **Posting** step uploads the delivered video (see [YouTube](youtube.md)). Or post it yourself and paste the link with **Already posted**: the episode moves to **On YouTube** and shows its numbers.

To line up several episodes, open **Queue** on the channel page (or press **+ Queue** on an idea) and write one topic per line. When the channel has nothing running, the next topic starts a new episode on its own. In *Review* mode it stops at the script, so you come back to scripts waiting for approval.

Tip: the chat accepts everything Claude Code does. Ask for a still, a different voice, a shorter hook, or "show me the test again". The chat menu sets the model, the effort and an alert sound, and shows what the conversation cost.

## Episodes

Each channel opens on its episodes: what is in progress, what is delivered, and the next step for each one.
The bar above the list sets the channel's **Automation** and **YouTube** account, and **Find ideas** opens the idea search. **Queue** holds topics that start on their own when the channel is free.
The chat on the right is the channel's Claude. Ask for a new episode there, or press **New episode**.

<img src="screenshots/episodes.png" alt="Channel page with the automation bar, the queue, episode cards and the chat" width="100%">

## Overview

Open an episode to see its newest video, the YouTube title and description, what happens now, and the six steps.
The step strip at the top marks what is done and what waits for you. Click a step to see its files: script versions, voice takes, stills, tests and finals.

## Review

**Review** opens a test or a final in the editor.
Click the video to drop a note on that frame, draw on it, and read the timeline below.
**Send to Claude** sends the open notes as one message, with the frame and the line of script each note belongs to.

<img src="screenshots/review.png" alt="Review editor: the video, two open notes, and the timeline with scenes, beats, speech, pace, voice, SFX, music, checks and notes" width="100%">

The editor also checks the video for you:

- **Checks** marks black frames, frozen picture, silences and the loudness (YouTube plays Shorts at about -14 LUFS). It also marks a slow hook, fast speech and shots held too long. Click a mark to turn it into a note.
- **Pace** shows the words per second of each beat.
- **Compare** puts another version beside the open one, or under a wipe, synced by the speech. A note follows its words to a newer version, which asks you whether it is fixed there.
- **Player preview** (the phone button) draws the YouTube Shorts buttons and texts over a vertical video, or YouTube's player over a horizontal one. The safe-zone button shades the blocked areas. Each video sets its own shape, so one channel can mix 9:16 and 16:9.
- **Music lane**: click it to turn the music up or down (heard at once, sent as a note) or to write a note about the music at that instant.
- **Retention** shows YouTube's audience retention curve on a posted final.
- **Render frame** asks the engine to render the current instant, when the engine offers it (see [engine commands](engines.md#engine-packs)).
- Keys: **Space** plays, the arrows step frame by frame, **I** and **O** mark a range, **Z** zooms, **?** lists every shortcut.

## Analytics

The **Analytics** tab shows a channel's YouTube numbers over 7, 28, 90 or 365 days, each compared with the period before: views, engaged views, watch time, average view duration and % viewed, subscribers, likes, shares and estimated revenue. Below are views per day, traffic sources, countries, devices, age and gender, and a table of every video. Click a video for its retention curve, or tick 2 to 8 to compare them.

<img src="screenshots/analytics.png" alt="Analytics tab with demo numbers: stat tiles, views per day, traffic sources, countries, devices, age and gender, and the video table" width="100%">

## Analyses

**New analysis** has Claude read the YouTube numbers together with each episode's script, and write what to keep and what to change: the best and worst retention, the most views, the most subscribers per view, the hook, title patterns and what to make next. Older analyses stay in the list on the left.

<img src="screenshots/analyses.png" alt="Analyses tab with a demo analysis: headline, best and worst retention cards with why it worked, why it dropped and how to improve" width="100%">

## Ideas

**Ideas** searches YouTube for videos in a niche that got far more views than their own channel's average (the orange multiplier). Filter and sort the results, then **Pick with Claude**: Claude reads the results and the channel's own numbers, and picks the 3 ideas most worth making, each with a title and an angle. **+ Queue** adds a topic to the channel's queue.

<img src="screenshots/ideas.png" alt="Ideas page with demo results: Claude's three picks and ten outlier videos with their multipliers" width="100%">

> The Analytics, Analyses and Ideas screenshots use made-up demo data (numbers, revenue, channels and videos), not a real channel.

## Production

**Production** lists every episode of every channel in three tabs: **In production**, **Ready to post** and **On YouTube**. Filter by channel, search, or open the deliveries folder.
Delivered files stay in the episode folders; the deliveries folder links to them, so they take no extra space.

<img src="screenshots/production.png" alt="Production page, Ready to post tab, with four delivered episodes" width="100%">

## New channel

**New channel** takes a name plus references, a description, or both.
Claude downloads and studies the references, writes `videos/<channel>/_style/STYLE.md`, and waits for your OK.
After that it writes the channel's skill in `~/.claude/skills/<channel>-video/`, and the channel is ready for episodes.
**Start from an example channel** installs *Starter*; **Import a ready channel…** installs an engine pack.

<img src="screenshots/new-channel.png" alt="The new channel dialog with name, references and description" width="100%">

## Setup

**Setup** lists what this PC needs and what each channel needs (programs, the Claude login, API keys), each with a fix button. The first steps on top take a new user from install to a first video.

<img src="screenshots/setup.png" alt="Setup page: the PC is ready, first steps, and the programs on this PC" width="100%">

## Everything it does

- **Marketplace.** See each ready-made style on video, get it from the store and double-click the `.ssengine` file to install it. The app checks the signature first.
- **Channels, not projects.** Each series is a channel with its own skill, folder and episode list. Drag channels in the sidebar to put them in your order.
- **Make a channel from references.** Paste YouTube links, local mp4s or a description. Claude studies the style, writes a style report for you to approve, then writes the channel's skill. No references? Open **My style** and pick the look by clicking: 30 presets, colors, font, caption and motion, shown live in a 9:16 frame.
- **One Claude session per episode.** Headless `claude -p` runs in the background. Close the tab and come back; the conversation is kept. Open episodes of several channels in tabs.
- **Six clear steps.** Idea, Script, Voice, Test, Final, Posting. Nothing renders before the script is OK.
- **Automation per channel.** *Review* (you approve the script and the test), *Mixed* (you approve only the script; the rest runs and posts on a schedule) or *Automatic* (nothing waits for you). Set the posting times for the last two.
- **Review on the frame.** Watch a test, click the picture to pin a note to that frame, and send all notes to Claude in one message.
- **A timeline that reads the episode.** Scenes, beats, words, pace, voice, SFX, music, checks and your notes on one ruler, plus a mixer.
- **Ideas.** Search YouTube for videos in your niche that got far more views than their channel's average. Claude picks the 3 most worth making; queue the topics you like.
- **Analyses.** Claude reads the YouTube numbers and the scripts, and says what to keep and what to change.
- **Post to YouTube from the app.** Upload a delivered episode with its title, description, tags and thumbnail, now or scheduled. See its numbers on the episode, and each channel's analytics on its **Analytics** tab.
- **Setup that fixes itself.** The **Setup** page checks the programs, the Claude login and each channel's keys, with a button for each missing piece, the Python packages of a style included. **Copy diagnostic** gathers what a bug report needs, without keys or e-mail.
- **Plan usage at a glance.** The 5-hour and weekly Claude limits are one click away in the sidebar.
- **Permission requests in the app.** When Claude needs to run something outside its allow list, the request shows in the chat for you to accept or deny.
- **Simple mode for brands.** For a business owner instead of a YouTube channel: **New brand** reads the brand's site and social links for its colors, font and logo; each video starts from a one-line brief and the owner's photos. Claude writes a layered project that the app plays live, the owner tweaks it by hand (text, photos, music, voice), and **Export** renders the mp4 for Reels, Stories, feed or YouTube. A free music pack, the brand's own ElevenLabs voice and phone sharing by QR code are built in.
- **Share a channel.** **Export channel** packs a channel's skill and engine (no episodes) into a zip anyone can import.
