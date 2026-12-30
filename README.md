# Postroom

Postroom is a single-user social media scheduler that runs on your Mac. Import a video once, prepare a different post for each account, and approve the whole batch from one calendar.

**AI drafts the content. You decide what goes live.** The local scheduler starts each approved upload at its scheduled time.

[Screenshot tour](#screenshot-tour) · [Quick start](#quick-start) · [MCP setup](MCP.md)

![Composer with a shared caption, an Instagram preview and options to post now or schedule](docs/screenshots/composer.jpg)

**Composer** — Select the accounts for a post and write the shared caption once. Open an account tab to change just that version, check its preview, then save a draft, post now or schedule it.

## Features

- **Multi-account composer** — Write a shared caption, then customize the title, hashtags, attachments, visibility and timing for each destination.
- **Media library** — Organize photos, MP4 videos and PDFs by folder. Reuse the same files in drafts, scheduled posts and campaigns.
- **AI writing assistant** — Save a voice for each account, compare three caption variations and review suggested hooks and hashtags.
- **Video tools** — Transcribe speech locally, burn subtitles into a copy of a clip and optimize video for supported destinations.
- **Creative studio** — Turn a topic into Instagram slides or a LinkedIn PDF. Upload a thumbnail, choose a video frame or generate artwork with AI.
- **Bulk planning** — Prepare up to 100 files per batch. Choose posting intervals or use account history to suggest time slots.
- **Calendar and posting rules** — Drag posts to new dates, find empty days and check for duplicate content, daily limits and minimum gaps.
- **Analytics** — Compare views, engagement, follower growth and hashtag performance. Request AI insights from recorded results.
- **Inbox and recovery** — Review supported comments and mentions, edit suggested replies and investigate failed or uncertain deliveries.
- **Local automation** — Connect an MCP client to Postroom’s tools for planning, media and account workflows. See the [MCP setup guide](MCP.md).

## How AI helps automate a campaign

Suppose you have **10 clips for Instagram, Facebook and YouTube**. Import the 10 files into the library, select the three accounts and open **Bulk planner**. You can prepare 30 destination-specific drafts without selecting each file three times.

1. **Understand the clip.** Local speech recognition produces a transcript. With media analysis enabled, the writer can use that transcript and five sampled video frames to identify the subject and key moments.
2. **Adapt the copy.** The writer can turn the same moment into a short Instagram hook, a conversational Facebook caption and a searchable YouTube title and description. Optional trend checks help identify relevant hashtag ideas.
3. **Prepare the visuals.** Choose a frame or generate a cover from a brief. You can also turn the topic into a carousel for a separate post.
4. **Find room on the calendar.** The planner ranks hours using past engagement, then checks for open slots against account rules. You can move individual posts before approval.
5. **Review and schedule.** Check the drafts, previews, permissions and dates. Approval adds jobs to the local queue. If a delivery is uncertain, Postroom flags it for review before you try again.
6. **Learn from results.** Sync supported metrics or enter them manually. Ask the writer to compare performance and suggest ideas for the next batch.

**Privacy and costs:** Transcription runs locally. Depending on your choices, the configured AI services receive text, transcripts, sampled frames, images or documents and may charge for requests. You can plan manually without an AI key.

## Screenshot tour

Follow North Studio as it prepares a launch video, schedules posts and reviews the response. All screenshots use demo accounts, sample media and illustrative metrics. Expand a screenshot to see the controls.

### Media library

Search for the Launch folder and select the video, slides or PDF you need. **Attach to composer** reuses those files in one post. **Use for bulk** sends the selection to the planner.

<details>
<summary>View screenshot</summary>

![Launch folder with a cover image, MP4, brand guide and slide](docs/screenshots/media-library.jpg)

</details>

### AI studio

Choose an account and a video, then click a recent image or open **Choose from Library**. The selected cover goes straight to Composer for supported accounts. You can also generate artwork, extract a frame or burn subtitles into a video copy.

<details>
<summary>View screenshot</summary>

![YouTube video with Cover.jpg selected and a confirmation that the thumbnail was set in Composer](docs/screenshots/ai-studio.jpg)

</details>

### Growth & rules

Save hashtags and a follower goal for each account. Set a daily limit and a minimum gap between posts so a batch of clips does not crowd the same day.

<details>
<summary>View screenshot</summary>

![Account playbook with a three-post daily limit and a 90-minute minimum gap](docs/screenshots/growth-rules.jpg)

</details>

### Bulk planner

Choose the destinations, import several files and set the first slot and posting interval. **Generate a plan** prepares drafts for review. **Plan without AI** keeps the writing manual.

<details>
<summary>View screenshot</summary>

![Bulk planner with account selection, weekday scheduling and AI or manual planning options](docs/screenshots/bulk-planner.jpg)

</details>

### Schedule

Switch to **Week** to find open dates. Select a day to inspect its posts, then reschedule or cancel a pending upload without rebuilding the post.

<details>
<summary>View screenshot</summary>

![Weekly calendar with a scheduled Instagram studio tour and controls to change its time](docs/screenshots/schedule.jpg)

</details>

### Analytics

Sync supported metrics or record them manually. Compare engagement and hashtag results, then use **Ask AI for insights & ideas** to plan the next shoot.

<details>
<summary>View screenshot</summary>

![Three sample posts with 5,100 views, 285 likes, 18 comments and 24 shares](docs/screenshots/analytics.jpg)

</details>

### Inbox

Review comments and mentions from supported accounts. For a question about lighting, request an **AI draft**, edit the answer and choose **Approve & reply** when ready.

<details>
<summary>View screenshot</summary>

![Sample viewer question about studio lighting with reply and approval controls](docs/screenshots/inbox.jpg)

</details>

### Mobile composer

Use **Menu** to switch tools on a narrow screen. Account tabs let you edit a single version while **Save draft** and **Review & schedule** stay within reach at the bottom.

<details>
<summary>View screenshot</summary>

<img src="docs/screenshots/mobile-composer.jpg" width="320" alt="Phone layout with account choices, writing tools and a bottom action bar">

</details>

## Quick start

Install Python 3.14 and FFmpeg with FFprobe. From the project directory, run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./Start-Postroom.command
```

Open [Postroom](http://127.0.0.1:8787), connect an account and optionally configure writing and image models in **Settings**. For speech recognition, follow [Local video transcription](#local-video-transcription).

Keep the Mac awake and the server running for scheduled uploads. Stop the server with Ctrl+C. To start it again, double-click **Start-Postroom.command**.

## Accounts and publishing

Open Accounts to manage connections. Enter a Composio project key and import Instagram, Facebook Pages, LinkedIn member profiles and X (Twitter) after connecting them in your project. For Zernio, save the key to synchronize accounts. For direct OAuth, register the callback shown in Accounts, enter the app credentials and complete sign-in. Some providers require HTTPS and may not allow a loopback callback. Use Zernio for these accounts when available.

Postroom stores credentials locally in data/connections as owner-only plaintext JSON files. Never share this folder or expose this server to the network. Keep data/ private. Local credentials are independent copies. Revoking an authorization at the provider may affect any other apps using the same grant. Provider adapters include code adapted under the MIT license in providers/LICENSE.

Choose accounts, import media once, then edit shared text. Each destination tab can override caption, hashtags, time and the subset of files. Select a visibility for YouTube or TikTok, add a title for YouTube or LinkedIn documents. Confirm to schedule real posts. Unsubmitted edits live only in this browser tab. Attachments remain locally even if removed from a draft or cancelled.

* Composio project key  — Instagram photos, ordered photo carousels and Reels. Facebook Page text, one photo or one video. LinkedIn member text, images, video or PDF (requires Composio proxy access). X text, up to four photos or one video. Authorize each profile in your Composio project and use the corresponding import button. Direct sign-in remains separate.
* LinkedIn direct — text, images, MP4 and multi-page PDF documents. X direct — text, images, MP4. YouTube and TikTok direct — MP4.
* Zernio connections — platform-dependent delivery including LinkedIn documents. Each provider may impose additional media limits, access tiers or review requirements. Use TikTok direct posting only for content that needs no commercial disclosure. TikTok permissions and account restrictions still apply.
* Start time is local to the browser, stored in UTC epoch seconds. Transfers begin when due. Zernio adds a short processing delay. Schedule shows posted, waiting, failed or check status. Confirm on the destination before repeating any uncertain post. No automatic replay of uncertain sends. More than 15 minutes late requires rescheduling. A job already sending or handed off cannot be cancelled here.

## Write with AI

Under Write your post, select Shared or a destination, then Write with AI. Add a transcript or context and optional creator. Generate sends the displayed source fields, previous suggested title on regeneration, and selected media to your active AI provider. Review charges before using a paid model. Media analysis can be unchecked. Images are resized locally, MP4 uses five sampled frames and an optional full transcript, and a PDF is sent in full (8 MB maximum). Larger or sensitive documents can use notes only.

Select accounts before generating to get separate, editable titles, descriptions and hashtags. Postroom detects games, normalizes Roman Urdu spelling and ranks hashtags using the game, creator, keywords, title, category and AI suggestions.

In **Settings**, choose a provider and model. Each service uses its own saved key and fixed endpoint. Choose a multimodal model for uploads. Raw audio stays on this Mac. Load models queries the provider catalogue and does not guarantee generation access. Saving a blank key keeps that service’s existing key.

With live checks enabled, generation checks regional Google Trends RSS (default Pakistan). X also checks the latest Trends24 list. A direct YouTube account can supply hashtags used on popular regional videos via the YouTube Data API. Requests do not include your post text or files. Results are cached for ten minutes, failures for one minute. The displayed time is the fetch time. Regional topic matches are hashtag ideas, not verified platform trends. Instagram, LinkedIn, TikTok, Facebook and Threads use regional topics and platform-specific AI suggestions. No relevant data means suggestions only. Tags are not refreshed at posting time. Settings are independent and saved in data/connections/writer.json. Edit the suggestions and apply only the fields you want. Shared titles are used on compatible posts. A destination without a title field can use the suggested title as the first line of its caption. Applying edits resets TikTok consent. Only the separate schedule confirmation creates jobs.

## Weekly calendar and templates

Choose Schedule → Week for a Monday–Sunday view in the browser’s time zone. Each day counts matching destination posts, including cancelled posts under All posts. Choose Upcoming & sending to see pending work. A red dot marks a day with a failed, missed or uncertain post. Select a day to narrow the list or select it again to see the week.

In Composer, write a caption or hashtags, then open Templates and save a named copy. The library is local to the current browser profile and site. Select a template to preview it and choose fields to apply. Append keeps existing text and merges hashtags without duplicates. Shared replacements preserve manual account overrides. To update a saved template, save under the same name and confirm. Applying a template never schedules a post.

## Local video transcription

Install FFmpeg, FFprobe and the Python requirements. On a new machine, download the [English Parakeet TDT 0.6B v2 int8 archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2) and extract its folder under data/models/. Keep all files together, including any external weights. The expected folder is data/models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/. NVIDIA Parakeet is distributed under CC BY 4.0, exported by sherpa-onnx. Preserve its model card. Postroom splits speech into segments, recognizes it on your Mac’s CPU and groups the transcript by timestamp. See [providers/LICENSE](providers/LICENSE) for licensing details.

Import one MP4 and open Write with AI. Preview transcript runs locally without a provider key. Postroom decodes the first audio track at 16 kHz and splits it near pauses. Timestamps mark approximately ten-second groups. The last four transcripts are cached in memory until eviction or server restart. Select English for Parakeet. Auto, Hindi, Urdu and Roman Urdu use whisper-cli with a multilingual ggml-base.bin in data/models/. Roman Urdu uses Urdu recognition plus transliteration. Auto uses the speech model and AI writer to infer language. Review short or mixed-language speech carefully. Silent clips use visual analysis alone.

Generate sends the full enabled transcript and sampled frames to the selected vision model. Long videos may require a model with a larger context window and can cost more. The writer requests all selected platform versions together. Review each via Edit suggestions for. For posts without a separate title field, the suggested title opens the caption. Account-specific edits take precedence over shared versions. Regenerate separately on tabs with different attachments.

## AI post formatting

Write with AI requests a separate layout per channel. LinkedIn, Facebook and Instagram can include short lists and selected emphasis. Caption hooks use bold Unicode letters, while separate media titles and hashtags stay plain. The Auto-format option switches the styled characters on or off for generated suggestions without another AI request. The preference stays in this browser. Styled letters may affect search, copying and screen readers. Non-Latin characters are left unchanged by the styling step. Review the destination previews before scheduling.

## Studio shortcuts

Open Bulk planner, Library, AI studio, Analytics or Health directly in the sidebar. In Composer, use From library to reuse an upload, or choose Plan a separate post per file to split a selection. AI score & rewrite sends the current caption to your configured provider. In Bulk planner, select a timing preset and check the post count before generating. Stop after this request keeps completed drafts. Next issue jumps to a post that needs attention. Only approval schedules posts.

- In Bulk planner choose accounts, import up to 100 files or send selections from Library. Choose a future start, interval and optional weekday filter. Generate & plan calls the configured writer for each file/account pair and can consume provider credits. Manual planning skips the writer. Edit the dated review, visibility and individual TikTok consent before approval. Approval rechecks times and media and queues the entire set in one transaction. Restore the last review in the same browser after a reload. Always check Schedule if an approval is interrupted.
- Repeat from Composer uses the series start and interval. Schedule → Reuse makes an editable copy. The server compares attachment bytes or normalized text against prior posts per account. Intentional reuse must be at least 15 minutes apart. Changed encodings or edits may evade exact matches. First comments are optional for Composio Instagram and Facebook. Check the post manually if a comment fails.
- Create saves each account’s writing voice. For separate voices on the same network use individual composer tabs or bulk generation. Use a topic for a month of editable briefs, slides or a LinkedIn PDF. Score a caption and compare three alternatives. AI predictions are estimates. For videos, make a cover from sampled frames or burn subtitles locally into a separate MP4. This needs FFmpeg with libass and libx264. Generated assets are saved in Library.
- Analytics shows the latest cumulative measurement for each published Postroom job. Choose Sync for supported Composio Instagram/Facebook or direct YouTube counts, or opt in to one daily check per account while running. Sync uses provider calls for followers and up to 30 recent posts. Enter unavailable metrics manually. Monthly growth compares the last available total in each recorded month. Engagement requires all four counts and positive views. AI analysis submits measured captions, tags and counts only on request.
- Health shows local checks, available expiry information, optional provider checks and the latest daily SQLite backup. Desktop notifications need browser permission and an open tab. A failed network preflight can retry three times before publication. Ambiguous publishing outcomes require manual review. Database backups in data/backups exclude media and credentials. Keep data, browser drafts and backups private.

## Image generation and thumbnails

In Settings → Image generation, save the default service or choose an override for a specific AI writer. Choose OpenRouter, Gemini, OpenAI or Grok and enter an image model ID. For OpenRouter, Load image models lists synchronous image models. Use the chat option only for models that accept multimodal chat requests. Image credentials live in the local connections folder. Reusing an existing key is optional and restricted to the same provider. Saving does not test billing or model permissions.

Open Composer → Thumbnail or AI studio → Video thumbnail. Use a frame from a Library MP4 locally, upload an existing JPG or PNG, or choose Design with AI. Enter a visual brief, set the style and size, then use AI thumbnail. A headline, if entered, is drawn locally. Download the cover for manual use. For supported connections, attach a library image up to 2 MB to a video. Direct YouTube and LinkedIn support image covers, as do YouTube, LinkedIn and Facebook through Zernio. Direct TikTok and Composio Instagram use a video frame instead. Provider permissions apply.

Generate image creates a standalone asset from a prompt. Illustrate carousel sends each of six slide titles and bodies to the selected image model. The writer still supplies slide copy. Providers may charge for completed requests even if the full set fails. Leave illustration off for the original local template.


## Offline tests

The tests use simulated publishing. The frontend suite requires Node.js and jsdom 26. For the MCP check, first set up the separate environment in [MCP.md](MCP.md).

```sh
.venv/bin/python -B -m unittest discover
node --test test_planner.cjs
.mcp-venv/bin/python -B check_mcp.py
```
