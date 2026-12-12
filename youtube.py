"""YouTube: post a delivered episode and read its numbers, with the user's own Google OAuth client.

Setup, once (Google needs an app of yours, there is no shared one):
  Google Cloud Console > new project > enable "YouTube Data API v3" and "YouTube Analytics API"
  > OAuth consent screen (External, add yourself as a test user) > Credentials > OAuth client ID
  > type "Desktop app" > download the JSON. Paste it in the app (YouTube > Set up).
Everything lives in youtube.json next to app.py: user data, kept out of git.
  {"client": {id, secret}, "channels": {app channel id: {access, exp, refresh, channel}}}: one Google app, one YouTube
  channel per app channel (each series posts to its own channel).
Only the standard library: OAuth loopback flow, resumable upload, Data and Analytics API reads.
"""
import json, os, re, secrets, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

import plat
FILE = os.path.join(plat.data_dir(os.path.dirname(os.path.abspath(__file__))), "youtube.json")
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
API = "https://www.googleapis.com/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
THUMBS = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
# monetary: estimated revenue; a token from before it was added gets a 403 there until the channel reconnects
SCOPES = ("https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly "
          "https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/yt-analytics-monetary.readonly")
STATES = {}  # OAuth state -> app channel id, so a callback must come from our own link and lands on its channel


class YTError(Exception): pass


def load():
    try:
        with open(FILE, encoding="utf-8") as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}


def save(d):
    with open(FILE, "w", encoding="utf-8") as f: json.dump(d, f, indent=1)


def set_client(text):
    """The JSON Google gives for a Desktop OAuth client ({"installed": {...}}), or {"client_id", "client_secret"}."""
    try: j = json.loads(text)
    except ValueError: raise YTError("not JSON")
    c = j.get("installed") or j.get("web") or j if isinstance(j, dict) else {}
    if not (isinstance(c, dict) and str(c.get("client_id", "")).endswith(".apps.googleusercontent.com") and c.get("client_secret")):
        raise YTError("no client_id / client_secret")
    save({"client": {"id": c["client_id"], "secret": c["client_secret"]}})  # a new client drops the old tokens


def state():
    """{"client": bool, "channels": {app channel id: YouTube channel name}, "money": [ids whose login can read revenue]}
    for the connected ones (money is known only for logins made since the app saves the granted scope)."""
    d = load(); cs = {k: v for k, v in (d.get("channels") or {}).items() if v.get("refresh")}
    return {"client": bool(d.get("client")), "channels": {k: v.get("channel") or "?" for k, v in cs.items()},
            "money": [k for k, v in cs.items() if "monetary" in v.get("scope", "")]}


def forget(ch):
    d = load(); (d.get("channels") or {}).pop(ch, None); save(d)


def auth_url(redirect, ch):
    c = load().get("client") or {}
    if not c: raise YTError("no client")
    s = secrets.token_urlsafe(16); STATES[s] = ch
    # select_account: Google shows the account / brand channel picker, so each app channel can pick its own YouTube channel
    return AUTH + "?" + urllib.parse.urlencode({"client_id": c["id"], "redirect_uri": redirect, "response_type": "code",
                                                "scope": SCOPES, "access_type": "offline", "prompt": "consent select_account", "state": s})


def _post_form(url, fields):
    req = urllib.request.Request(url, urllib.parse.urlencode(fields).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    return _open(req)


def _open(req, timeout=60):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read() or b"{}"), r.headers
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try: msg = json.loads(body).get("error")
        except ValueError: msg = body[:300]
        if isinstance(msg, dict): msg = msg.get("message") or msg
        raise YTError(f"{e.code}: {msg}")
    except urllib.error.URLError as e: raise YTError(str(e.reason))


def finish(code, st, redirect):
    """The OAuth callback: trade the code for tokens and remember the channel's name."""
    ch = STATES.pop(st, None)
    if ch is None: raise YTError("unknown state")
    d = load(); c = d.get("client") or {}
    j, _ = _post_form(TOKEN, {"code": code, "client_id": c.get("id"), "client_secret": c.get("secret"),
                              "redirect_uri": redirect, "grant_type": "authorization_code"})
    old = (d.get("channels") or {}).get(ch) or {}
    d.setdefault("channels", {})[ch] = {"access": j["access_token"], "exp": time.time() + j.get("expires_in", 3600) - 60,
                                        "refresh": j.get("refresh_token") or old.get("refresh"), "scope": j.get("scope", "")}
    save(d)
    try:
        items = call(ch, "GET", f"{API}/channels?part=snippet&mine=true").get("items") or []
        d = load(); d["channels"][ch]["channel"] = items[0]["snippet"]["title"] if items else ""; save(d)
    except (YTError, KeyError): pass
    return ch


def token(ch):
    d = load(); t = (d.get("channels") or {}).get(ch) or {}
    if not t.get("refresh"): raise YTError("not connected")
    if t.get("access") and t.get("exp", 0) > time.time(): return t["access"]
    j, _ = _post_form(TOKEN, {"refresh_token": t["refresh"], "client_id": d["client"]["id"], "client_secret": d["client"]["secret"],
                              "grant_type": "refresh_token"})
    t.update(access=j["access_token"], exp=time.time() + j.get("expires_in", 3600) - 60); save(d)
    return t["access"]


def call(ch, method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Authorization": "Bearer " + token(ch), **({"Content-Type": "application/json; charset=UTF-8"} if data else {}), **(headers or {})}
    return _open(urllib.request.Request(url, data, h, method=method))[0]


def clean(s, n):
    """YouTube refuses < and > in titles and descriptions, and long titles."""
    return re.sub(r"[<>]", "", str(s or "")).strip()[:n]


class _Sent:
    """A file that reports how much of it was read: progress(0..1) as http.client sends it."""
    def __init__(self, f, size, progress): self.f, self.size, self.progress, self.n = f, size, progress, 0
    def read(self, k=-1):
        b = self.f.read(k); self.n += len(b)
        if self.progress and self.size: self.progress(self.n / self.size)
        return b


def upload(ch, path, title, desc, privacy="private", publish_at=None, tags=(), progress=None):
    """Resumable upload of one mp4. publish_at (ISO 8601, UTC) schedules it: the video stays private until then.
    progress(0..1) follows the bytes sent. Returns the video id."""
    if privacy not in ("public", "unlisted", "private"): raise YTError("bad privacy")
    title = clean(title, 100)
    if not title: raise YTError("empty title")
    status = {"privacyStatus": "private" if publish_at else privacy, "selfDeclaredMadeForKids": False}
    if publish_at: status["publishAt"] = publish_at
    meta = {"snippet": {"title": title, "description": clean(desc, 4900), "tags": [clean(t, 30) for t in tags][:15], "categoryId": "22"}, "status": status}
    size = os.path.getsize(path)
    _, hd = _open(urllib.request.Request(f"{UPLOAD}?uploadType=resumable&part=snippet,status", json.dumps(meta).encode(), {
        "Authorization": "Bearer " + token(ch), "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)}, method="POST"))
    loc = hd.get("Location")
    if not loc: raise YTError("no upload URL")
    # ponytail: one PUT for the whole file; a Short is small. Resume with Content-Range if big uploads start failing
    with open(path, "rb") as f:
        j, _ = _open(urllib.request.Request(loc, _Sent(f, size, progress), {"Authorization": "Bearer " + token(ch), "Content-Type": "video/mp4",
                                                     "Content-Length": str(size)}, method="PUT"), timeout=1800)
    if not j.get("id"): raise YTError("no video id")
    return j["id"]


def thumbnail(ch, vid, path):
    """Set a video's thumbnail (jpg or png, under 2 MB; the channel must be verified for custom thumbnails)."""
    with open(path, "rb") as f: data = f.read()
    if len(data) > 2 * 1024 * 1024: raise YTError("thumbnail over 2 MB")
    ctype = "image/png" if path.lower().endswith(".png") else "image/jpeg"
    _open(urllib.request.Request(f"{THUMBS}?videoId={vid}", data, {"Authorization": "Bearer " + token(ch), "Content-Type": ctype}, method="POST"))


def outliers(ch, q, days=90, kind="any", lang=None, n=50, region=None, order="viewCount"):
    """Videos about q from the last days (0 = any date) that beat their own channel's average views, best first:
    [{id, title, channel, views, avg, subs, x, published, duration_s, thumb}]. avg = the channel's lifetime views / videos;
    subs is None when the channel hides it. lang and region: one code or several ("en,es", "BR,US"), one search per pair
    (at most 12). One hunt costs about 102 of the 10,000 daily quota units per search (search.list is 100)."""
    p = {"part": "snippet", "type": "video", "q": q, "order": order if order in ("viewCount", "relevance", "date") else "viewCount", "maxResults": 50}
    if days > 0: p["publishedAfter"] = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(time.time() - days * 86400))
    if kind in ("short", "medium", "long"): p["videoDuration"] = kind  # short = under 4 min
    many = lambda v: [x.strip() for x in str(v or "").split(",") if x.strip()] or [None]
    ids = []
    for lg, rg in [(a, b) for a in many(lang) for b in many(region)][:12]:  # one search per language x country, at most 12
        q2 = {**p, **({"relevanceLanguage": lg} if lg else {}), **({"regionCode": rg[:2].upper()} if rg else {})}
        ids += [it["id"]["videoId"] for it in call(ch, "GET", f"{API}/search?" + urllib.parse.urlencode(q2)).get("items") or [] if (it.get("id") or {}).get("videoId")]
    ids = list(dict.fromkeys(ids))
    if not ids: return []
    chunks = lambda xs: [xs[i:i + 50] for i in range(0, len(xs), 50)]  # the API takes 50 ids a call
    vids = [v for c in chunks(ids) for v in call(ch, "GET", f"{API}/videos?part=snippet,statistics,contentDetails&id={','.join(c)}").get("items") or []]
    cids = list(dict.fromkeys(v["snippet"]["channelId"] for v in vids))
    avg, subs = {}, {}
    for c in [c for cs in chunks(cids) for c in call(ch, "GET", f"{API}/channels?part=statistics&id={','.join(cs)}").get("items") or []]:
        st = c.get("statistics") or {}
        avg[c["id"]] = int(st.get("viewCount", 0)) / max(1, int(st.get("videoCount", 0)))
        subs[c["id"]] = None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0))
    out = []
    for v in vids:
        sn, views = v["snippet"], int((v.get("statistics") or {}).get("viewCount", 0))
        a = avg.get(sn["channelId"]) or 0
        if views < 1000 or not a: continue
        out.append({"id": v["id"], "title": sn["title"], "channel": sn["channelTitle"], "views": views, "avg": round(a), "subs": subs.get(sn["channelId"]), "x": round(views / a, 1),
                    "published": sn["publishedAt"][:10], "duration_s": _secs(v["contentDetails"].get("duration")),
                    "thumb": ((sn.get("thumbnails") or {}).get("medium") or {}).get("url", "")})
    return sorted(out, key=lambda o: -o["x"])[:n]


def video_id(url):
    """The id from a pasted link (watch, shorts, youtu.be) or a bare id."""
    m = re.search(r"(?:v=|/shorts/|youtu\.be/|/live/)([\w-]{11})", str(url)) or re.fullmatch(r"\s*([\w-]{11})\s*", str(url))
    return m.group(1) if m else None


def stats(ch, ids):
    """{id: {views, likes, comments, avg_pct, avg_s}} for up to 50 videos. Analytics numbers come ~2 days late;
    when that API fails (not enabled, a video of another channel) only the public counts come back."""
    ids = [i for i in dict.fromkeys(ids) if i][:50]
    if not ids: return {}
    out = {}
    for it in call(ch, "GET", f"{API}/videos?part=statistics&id={','.join(ids)}").get("items") or []:
        s = it.get("statistics") or {}
        out[it["id"]] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)), "comments": int(s.get("commentCount", 0))}
    try:
        q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": "2005-01-01", "endDate": time.strftime("%Y-%m-%d"),
                                    "metrics": "averageViewPercentage,averageViewDuration", "dimensions": "video", "filters": "video==" + ",".join(ids)})
        for vid, pct, dur in call(ch, "GET", f"{ANALYTICS}?{q}").get("rows") or []:
            if vid in out: out[vid].update(avg_pct=round(pct, 1), avg_s=round(dur))
    except (YTError, ValueError): pass
    try:  # US$, estimated; its own call: a token from before the money scope gets a 403 here and nothing else is lost
        q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": "2005-01-01", "endDate": time.strftime("%Y-%m-%d"),
                                    "metrics": "estimatedRevenue", "dimensions": "video", "filters": "video==" + ",".join(ids)})
        for vid, rev in call(ch, "GET", f"{ANALYTICS}?{q}").get("rows") or []:
            if vid in out: out[vid]["revenue"] = round(rev, 2)
    except (YTError, ValueError): pass
    return out


def retention(ch, vid, start="2005-01-01"):
    """The audience retention curve of one video: [[fraction of the video 0..1, share of viewers still watching], ...]
    (above 1 where people rewatch). Empty until Analytics has data (about 2 days)."""
    q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start, "endDate": time.strftime("%Y-%m-%d"),
                                "metrics": "audienceWatchRatio", "dimensions": "elapsedVideoTimeRatio", "filters": "video==" + vid})
    return [[float(r[0]), float(r[1])] for r in call(ch, "GET", f"{ANALYTICS}?{q}").get("rows") or []]


def _rows(ch, metrics, start="2005-01-01", **q):
    """One Analytics report as a list of dicts. engagedViews (Shorts views that were really watched) is dropped
    when the API refuses it, so the rest still comes back."""
    for m in (metrics, metrics.replace("engagedViews,", "")):
        try:
            j = call(ch, "GET", f"{ANALYTICS}?" + urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start,
                                                                          "endDate": time.strftime("%Y-%m-%d"), "metrics": m, **q}))
            names = [h["name"] for h in j.get("columnHeaders") or []]
            return [dict(zip(names, r)) for r in j.get("rows") or []]
        except YTError:
            if m == metrics.replace("engagedViews,", ""): raise


def _secs(iso):
    """ISO 8601 duration (PT1M5S) in seconds."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


RET_AT = (0.05, 0.1, 0.25, 0.5, 0.75, 1.0)  # retention points kept per video: 5 % is the hook of a Short


PERIODS = (7, 28, 90, 365)  # the dashboard's ranges, in days; audience numbers are fetched once per range
DAILY = "views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,shares,subscribersGained,subscribersLost"
POOL = 6  # Analytics answers one report in 1 to 40 s, so they go in parallel


def _ago(days):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))


SKIP_DAYS, SKIP_SHARE = 3, 0.02


def flag_skipped(vids):
    """Mark v["skip"] on videos YouTube never pushed to the Shorts feed: 3+ days old with under 2 % of the channel's median
    views (videos with 100+ views). Their % watched and hook come from a handful of odd viewers, so the medians, rankings
    and Claude's analyses leave them out. Returns vids."""
    # ponytail: views-only heuristic; a per-video manual override when it misfires
    ok = sorted(v["views"] for v in vids if v["views"] >= 100)
    med = (ok[(len(ok) - 1) // 2] + ok[len(ok) // 2]) / 2 if len(ok) >= 3 else 0
    for v in vids:
        v.pop("skip", None)
        if med and v["published"] <= _ago(SKIP_DAYS) and v["views"] < med * SKIP_SHARE: v["skip"] = True
    return vids


def _sum(rows, key, val):
    out = {}
    for r in rows: out[r[key]] = round(out.get(r[key], 0) + (r.get(val) or 0), 1)
    return dict(sorted(out.items(), key=lambda x: -x[1]))


def report(ch, max_videos=500, retained=25, prev=None, progress=print):
    """Everything needed to judge a channel: the channel, every upload (newest first) with its public numbers and
    Analytics, two years of daily channel numbers, a year of daily traffic sources, the audience (countries, devices,
    age, gender) per dashboard range and the retention of the newest videos. A part Analytics refuses is left out and
    named in "errors". prev (the last report) lends the retention of videos that were already a month old then."""
    progress("canal")
    it = (call(ch, "GET", f"{API}/channels?part=snippet,statistics,contentDetails&mine=true").get("items") or [None])[0]
    if not it: raise YTError("no channel")
    s = it.get("statistics") or {}
    rep = {"at": time.strftime("%Y-%m-%d %H:%M"), "errors": {},
           "channel": {"id": it["id"], "title": it["snippet"]["title"], "subscribers": int(s.get("subscriberCount", 0)),
                       "views": int(s.get("viewCount", 0)), "videos": int(s.get("videoCount", 0))}}
    ids, page = [], ""
    while len(ids) < max_videos:
        j = call(ch, "GET", f"{API}/playlistItems?part=contentDetails&maxResults=50&playlistId={it['contentDetails']['relatedPlaylists']['uploads']}{page}")
        ids += [x["contentDetails"]["videoId"] for x in j.get("items") or []]
        if not j.get("nextPageToken"): break
        page = "&pageToken=" + j["nextPageToken"]
    progress(f"{len(ids)} vídeos")
    vids = []
    for i in range(0, len(ids[:max_videos]), 50):
        for v in call(ch, "GET", f"{API}/videos?part=snippet,contentDetails,statistics&id={','.join(ids[i:i + 50])}").get("items") or []:
            sn, st = v["snippet"], v.get("statistics") or {}
            vids.append({"id": v["id"], "published": sn["publishedAt"][:10], "title": sn["title"], "duration_s": _secs(v["contentDetails"].get("duration")),
                         "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0)),
                         "description": sn.get("description", "")[:500], "tags": sn.get("tags", [])[:15]})
    vids.sort(key=lambda v: v["published"], reverse=True)
    by = {v["id"]: v for v in vids}
    old = {v["id"]: (v["retention"], v["rel"]) for v in (prev or {}).get("videos") or [] if v.get("retention") and v.get("rel") is not None}
    prev_at = ((prev or {}).get("at") or "")[:10]
    token(ch)  # refresh once here, not in every thread at the same time

    jobs = {"videos": lambda: _rows(ch, "views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained",
                                    dimensions="video", sort="-views", maxResults=200),
            "daily": lambda: _rows(ch, DAILY, _ago(730), dimensions="day", sort="day"),
            "traffic": lambda: _rows(ch, "views", _ago(365), dimensions="day,insightTrafficSourceType", sort="day"),
            "revenue": lambda: _rows(ch, "estimatedRevenue", _ago(730), dimensions="day", sort="day"),
            "vrevenue": lambda: _rows(ch, "estimatedRevenue", dimensions="video", sort="-estimatedRevenue", maxResults=200)}
    for d in PERIODS:
        jobs[f"country {d}"] = lambda d=d: _rows(ch, "views", _ago(d), dimensions="country", sort="-views", maxResults=15)
        jobs[f"device {d}"] = lambda d=d: _rows(ch, "views", _ago(d), dimensions="deviceType")
        jobs[f"age {d}"] = lambda d=d: _rows(ch, "viewerPercentage", _ago(d), dimensions="ageGroup,gender")
    ret = [v for v in vids[:retained] if not (v["id"] in old and prev_at and v["published"] < _ago(28) and v["published"] <= prev_at)]
    for v in vids[:retained]:
        if v not in ret: v["retention"], v["rel"] = old[v["id"]]
    for v in ret:  # [fraction, share still watching, against YouTube videos of the same length (0.5 = typical)]
        jobs["ret " + v["id"]] = lambda v=v: [[r["elapsedVideoTimeRatio"], r["audienceWatchRatio"], r.get("relativeRetentionPerformance")]
                                              for r in _rows(ch, "audienceWatchRatio,relativeRetentionPerformance", v["published"],
                                                             dimensions="elapsedVideoTimeRatio", filters="video==" + v["id"])]
    got, n = {}, len(jobs)
    progress(f"Analytics 0/{n}")
    with ThreadPoolExecutor(POOL) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        for i, (k, fu) in enumerate(futs.items(), 1):
            try: got[k] = fu.result()
            except YTError as e: rep["errors"][k.split()[0]] = str(e)
            progress(f"Analytics {i}/{n}")

    # ponytail: Analytics' video dimension stops at the top 200 by views; older small videos keep public counts only
    for r in got.get("videos") or []:
        if r["video"] in by: by[r["video"]].update(a_views=r.get("views"), engaged=r.get("engagedViews"), minutes=r.get("estimatedMinutesWatched"),
                                                   avg_s=round(r.get("averageViewDuration") or 0), avg_pct=round(r.get("averageViewPercentage") or 0, 1),
                                                   shares=r.get("shares"), subs=r.get("subscribersGained"))
    for r in got.get("vrevenue") or []:
        if r.get("video") in by and r.get("estimatedRevenue"): by[r["video"]]["revenue"] = round(r["estimatedRevenue"], 2)
    if "daily" in got: rep["daily"] = got["daily"]
    if "revenue" in got:  # US$, estimated; YouTube's numbers settle a few days late
        rep["revenue_daily"] = [[r["day"], round(r.get("estimatedRevenue") or 0, 2)] for r in got["revenue"]]
        rv = [x for _, x in rep["revenue_daily"]]
        rep["channel"]["revenue_28"], rep["channel"]["revenue_prev_28"] = round(sum(rv[-28:]), 2), round(sum(rv[-56:-28]), 2)
    if "traffic" in got:
        rep["traffic_daily"] = [[r["day"], r["insightTrafficSourceType"], r["views"]] for r in got["traffic"] if r.get("views")]
        rep["traffic"] = _sum([r for r in got["traffic"] if r["day"] >= _ago(90)], "insightTrafficSourceType", "views")
    rep["audience"] = {str(d): {"country": _sum(got.get(f"country {d}") or [], "country", "views"),
                                "device": _sum(got.get(f"device {d}") or [], "deviceType", "views"),
                                "age": _sum(got.get(f"age {d}") or [], "ageGroup", "viewerPercentage"),
                                "gender": _sum(got.get(f"age {d}") or [], "gender", "viewerPercentage")} for d in PERIODS}
    for v in ret:
        curve = got.get("ret " + v["id"])
        if curve: v["retention"] = {str(p): round(min(curve, key=lambda c: abs(c[0] - p))[1], 2) for p in RET_AT}
        rel = [c[2] for c in curve or [] if c[2] is not None]
        if rel: v["rel"] = round(sum(rel) / len(rel) * 100)  # 0..100, 50 = typical: fair between lengths, unlike % viewed
    rep["videos"] = flag_skipped(vids)
    rep["channel"]["videos"] = max(rep["channel"]["videos"], len(vids))  # the public count lags behind the uploads
    return rep


def video(ch, vid, published):
    """One video's own numbers for the dashboard: its daily numbers since it went up, where its views come from and the
    full retention curve [[fraction, share still watching, against YouTube videos of the same length (0.5 = typical)]]."""
    token(ch)
    jobs = {"daily": lambda: _rows(ch, DAILY, published, dimensions="day", filters="video==" + vid, sort="day"),
            "traffic": lambda: _rows(ch, "views", published, dimensions="insightTrafficSourceType", filters="video==" + vid),
            "retention": lambda: _rows(ch, "audienceWatchRatio,relativeRetentionPerformance", published, dimensions="elapsedVideoTimeRatio", filters="video==" + vid)}
    out = {"errors": {}}
    with ThreadPoolExecutor(3) as ex:
        for k, fu in [(k, ex.submit(f)) for k, f in jobs.items()]:
            try: out[k] = fu.result()
            except YTError as e: out[k], out["errors"][k] = [], str(e)
    out["traffic"] = _sum(out["traffic"], "insightTrafficSourceType", "views")
    out["retention"] = [[r["elapsedVideoTimeRatio"], round(r["audienceWatchRatio"], 3), round(r.get("relativeRetentionPerformance") or 0, 3)] for r in out["retention"]]
    return out


def markdown(rep):
    """The report as a page Claude reads before judging the channel (youtube.json next to it has the rest)."""
    c, out = rep["channel"], []
    out += [f"# YouTube: {c['title']}", f"Updated {rep['at']}. Subscribers {c['subscribers']:,} · total views {c['views']:,} · videos {c['videos']}.", ""]
    d = rep.get("daily") or []
    if d:
        sumk = lambda rows, k: sum(r.get(k) or 0 for r in rows)
        a, b = d[-28:], d[-56:-28]
        out += ["## Last 28 days vs the 28 before", "| metric | last 28 d | previous 28 d |", "|---|---|---|"]
        for k in ("views", "engagedViews", "estimatedMinutesWatched", "subscribersGained", "subscribersLost"):
            if any(k in r for r in d): out.append(f"| {k} | {sumk(a, k):,.0f} | {sumk(b, k):,.0f} |")
        out.append("")
    if "revenue_28" in c: out += [f"Estimated revenue: US$ {c['revenue_28']:,.2f} last 28 days (US$ {c['revenue_prev_28']:,.2f} the 28 before).", ""]
    t = rep.get("traffic") or {}
    if t:
        tot = sum(t.values()) or 1
        out += ["## Where views come from (90 days)", " · ".join(f"{k} {v / tot:.0%}" for k, v in sorted(t.items(), key=lambda x: -x[1])), ""]
    au = (rep.get("audience") or {}).get("28") or {}
    if any(au.values()):
        pct = lambda d: " · ".join(f"{k} {v / (sum(d.values()) or 1):.0%}" for k, v in list(d.items())[:8])
        out += ["## Audience (28 days)", *(f"- {k}: {pct(au[k])}" for k in ("country", "device", "age", "gender") if au.get(k)), ""]
    out += ["## Videos, newest first",
            "views = public count (Shorts: every play and replay); engaged = Shorts views really watched; stayed = engaged / views, the closest the API gives to Studio's 'stayed to watch' (use it for the hook, not ret 5 %, which tops 100 % from rewatches); ret = share of viewers still watching at 5/10/25/50/75/100 % of the video.",
            "| date | title | episode | s | views | engaged | stayed | avg % | avg s | likes | comm. | shares | +subs | ret 5/10/25/50/75/100 |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    cell = lambda x: "" if x is None else f"{x:,}" if isinstance(x, int) else str(x)
    for v in rep["videos"]:
        if v.get("skip"): continue
        r = v.get("retention") or {}
        out.append("| " + " | ".join([v["published"], v["title"].replace("|", "/"), v.get("episode") or "", str(v["duration_s"]), cell(v["views"]),
                                      cell(v.get("engaged")), f'{v["engaged"] / v["views"]:.0%}' if v.get("engaged") is not None and v.get("views") else "", cell(v.get("avg_pct")), cell(v.get("avg_s")), cell(v["likes"]), cell(v["comments"]),
                                      cell(v.get("shares")), cell(v.get("subs")), "/".join(str(r[str(p)]) for p in RET_AT) if r else ""]) + " |")
    skip = [v for v in rep["videos"] if v.get("skip")]
    if skip: out += ["", f"## Not counted ({len(skip)})", "YouTube did not push these to the Shorts feed (under 2 % of the channel's median views after 3+ days): "
                     "their numbers come from a few odd viewers. Leave them out of averages, rankings and lessons (skip: true in youtube.json).",
                     *(f"- {v['published']} · {v['title']} ({v['id']}) · {v['views']:,} views" for v in skip)]
    if rep["errors"]: out += ["", "## Not available", *(f"- {k}: {e}" for k, e in rep["errors"].items())]
    return "\n".join(out) + "\n"
