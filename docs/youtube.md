# Post to YouTube

[Back to the README](../README.md)

Posting uses your own Google app, so no one else's quota or keys are involved. Set it up once:

1. Open [console.cloud.google.com](https://console.cloud.google.com/) and create a project.
2. In **APIs & Services**, enable **YouTube Data API v3** and **YouTube Analytics API**.
3. On the **OAuth consent screen**, pick **External** and add your Google account as a test user.
4. In **Credentials**, create an **OAuth client ID** of type **Desktop app** and download its JSON.
5. In the app, click **Set up YouTube** on the channel page, paste the JSON and click **Connect**. Sign in with the channel's account in the browser tab that opens and allow access. Each channel can post to its own YouTube account.

The client and its tokens are saved in `youtube.json` next to `app.py`, on your PC only, and kept out of git. **Forget account** in the same dialog deletes them.
A post can be private, unlisted or public, or scheduled: a scheduled video stays private until its time. Vertical videos up to 3 minutes become Shorts. A `thumb.jpg` or `thumb.png` in the episode's `entrega` folder is uploaded as the thumbnail.
Views and likes refresh every 10 minutes at most; the average watch percentage comes from YouTube Analytics, which lags about two days.
While your Google app is in testing mode, Google may ask you to sign in again after a week; publishing the consent screen avoids that.
