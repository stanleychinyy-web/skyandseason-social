"""Read-only weekly growth report for Sky & Season (Instagram API with Instagram Login).
Writes diagnostics/insights/<date>.json and <date>.md (and latest.*). Changes nothing on Instagram.
Env: IG_ACCESS_TOKEN, DAYS (default 28 for posts; account totals use the last 7 days)."""
import json, os, datetime, urllib.parse, urllib.request, urllib.error, collections
API = "https://graph.instagram.com/v23.0"
T = os.environ["IG_ACCESS_TOKEN"].strip()
SGT = datetime.timezone(datetime.timedelta(hours=8))
NOW = datetime.datetime.now(SGT); TODAY = NOW.date().isoformat()
DAYS = int(os.environ.get("DAYS") or 28)
OUT = "diagnostics/insights"; os.makedirs(OUT, exist_ok=True)
errors = []

def get(path, **p):
    p["access_token"] = T
    url = f"{API}/{path}?" + urllib.parse.urlencode(p)
    try:
        return json.load(urllib.request.urlopen(url, timeout=60))
    except urllib.error.HTTPError as e:
        errors.append(f"{path} {p.get('metric', p.get('fields', ''))}: {e.code} {e.read().decode()[:200].replace(T, '***')}")
        return None

def media_metrics(mid, product):
    want = ["reach", "views", "saved", "shares", "likes", "comments", "total_interactions"]
    if product == "REELS": want += ["ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]
    if product == "STORY": want = ["reach", "views", "replies", "navigation"]
    res = {}
    d = get(f"{mid}/insights", metric=",".join(want))
    if d is None:  # fall back one metric at a time, so one unsupported metric does not hide the rest
        for m in want:
            x = get(f"{mid}/insights", metric=m)
            if x: res.update({i["name"]: i["values"][0]["value"] if i.get("values") else i.get("total_value", {}).get("value") for i in x["data"]})
    else:
        res = {i["name"]: i["values"][0]["value"] if i.get("values") else i.get("total_value", {}).get("value") for i in d["data"]}
    return res

me = get("me", fields="user_id,username,followers_count,follows_count,media_count") or {}
uid = me.get("user_id") or "me"
since = int((NOW - datetime.timedelta(days=7)).timestamp()); until = int(NOW.timestamp())
acct = {}
for m in ["reach", "views", "accounts_engaged", "total_interactions", "profile_links_taps", "follows_and_unfollows", "likes", "shares", "saves"]:
    d = get(f"{uid}/insights", metric=m, period="day", metric_type="total_value", since=since, until=until)
    if d and d.get("data"):
        tv = d["data"][0].get("total_value", {})
        acct[m] = tv.get("value") if "breakdowns" not in tv else tv
demo = get(f"{uid}/insights", metric="follower_demographics", period="lifetime", metric_type="total_value", breakdown="country")

posts, after = [], None
cut = NOW - datetime.timedelta(days=DAYS)
while True:
    kw = dict(fields="id,caption,media_type,media_product_type,timestamp,permalink", limit=50)
    if after: kw["after"] = after
    page = get(f"{uid}/media", **kw)
    if not page: break
    stop = False
    for p in page.get("data", []):
        ts = datetime.datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        if ts < cut: stop = True; break
        p["sgt"] = ts.astimezone(SGT).strftime("%a %d %b %H:%M")
        p["hook"] = (p.get("caption") or "").split("\n")[0][:70]
        p.pop("caption", None)
        p["m"] = media_metrics(p["id"], p.get("media_product_type"))
        posts.append(p)
    after = page.get("paging", {}).get("cursors", {}).get("after")
    if stop or not after or not page.get("paging", {}).get("next"): break

def n(x):
    return x if isinstance(x, (int, float)) else 0
for p in posts:
    m = p["m"]; v = n(m.get("views")) or n(m.get("reach"))
    p["share_save_per_1k"] = round(1000 * (n(m.get("shares")) + n(m.get("saved"))) / v, 1) if v else 0
    p["kind"] = p.get("media_product_type") or p.get("media_type")

report = {"date": TODAY, "account": me | {"last7d": acct}, "country": demo, "posts": posts, "errors": errors}
for name in (TODAY, "latest"):
    json.dump(report, open(f"{OUT}/{name}.json", "w"), indent=1, ensure_ascii=False)

L = [f"# Sky & Season growth report, {TODAY}", "",
     f"Followers **{me.get('followers_count')}** · following {me.get('follows_count')} · posts {me.get('media_count')}", "",
     "## Last 7 days (account)", ""]
L += [f"- {k}: {json.dumps(v) if isinstance(v, dict) else v}" for k, v in acct.items()] or ["- (no account metrics returned)"]
by = collections.defaultdict(list)
for p in posts: by[p["kind"]].append(p)
L += ["", f"## Posts in the last {DAYS} days by type", "", "| Type | Posts | Avg reach | Avg views | Shares+saves per 1k views |", "|---|---|---|---|---|"]
for k, ps in sorted(by.items()):
    a = lambda f: round(sum(n(p["m"].get(f)) for p in ps) / len(ps), 1)
    L.append(f"| {k} | {len(ps)} | {a('reach')} | {a('views')} | {round(sum(p['share_save_per_1k'] for p in ps) / len(ps), 1)} |")
def table(title, ps):
    out = ["", f"## {title}", "", "| When (SGT) | Type | Reach | Views | Shares | Saves | Avg watch (ms) | Hook |", "|---|---|---|---|---|---|---|---|"]
    for p in ps:
        m = p["m"]; out.append(f"| {p['sgt']} | {p['kind']} | {m.get('reach', '')} | {m.get('views', '')} | {m.get('shares', '')} | {m.get('saved', '')} | {m.get('ig_reels_avg_watch_time', '')} | [{p['hook'].replace('|', '/')}]({p.get('permalink', '')}) |")
    return out
feed = [p for p in posts if p["kind"] != "STORY"]
L += table("Top 8 by reach", sorted(feed, key=lambda p: -n(p["m"].get("reach")))[:8])
L += table("Bottom 5 by reach", sorted(feed, key=lambda p: n(p["m"].get("reach")))[:5])
if errors: L += ["", "## API notes", ""] + [f"- {e}" for e in errors[:15]]
for name in (TODAY, "latest"):
    open(f"{OUT}/{name}.md", "w").write("\n".join(L) + "\n")
print("\n".join(L))
