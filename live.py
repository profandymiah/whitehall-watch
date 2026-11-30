#!/usr/bin/env python3
"""Whitehall Watch live watcher.

Runs every few minutes on GitHub Actions and writes live.json, which the site
polls to show a "Live now" alert when a politician goes live with an
announcement:
  - Commons / Lords annunciator: ministerial statements, urgent questions,
    PMQs and private notice questions as they happen (and what's next)
  - 10 Downing Street's YouTube channel: whether it is streaming live
  - GOV.UK: speeches and statements from ministerial departments published
    in the last 90 minutes

Usage: python3 live.py live.json
"""
import json, re, sys, datetime, urllib.request, urllib.parse

UA = {"User-Agent": "Mozilla/5.0 (WhitehallWatch live watcher; https://profandymiah.github.io/whitehall-watch/)"}
NOW = datetime.datetime.now(datetime.timezone.utc)


def get(url, headers=None, raw=False):
    h = dict(UA)
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        body = r.read().decode("utf-8", "replace")
        return (body, r.geturl()) if raw else json.loads(body)


KINDS = [
    (r"^(URGENT QUESTION|UQ)\b", "uq", "Urgent question"),
    (r"^PRIVATE NOTICE QUESTION", "pnq", "Private notice question"),
    (r"PRIME MINISTER", "pmqs", "Prime Minister's Questions"),
    (r"^(MINISTERIAL )?STATEMENT\b", "statement", "Ministerial statement"),
]


SMALL = {"and", "of", "the", "for", "on", "in", "to", "a", "an", "at", "by", "with", "or"}


def nice(t):
    """Title-case annunciator capitals, keeping small words lower case."""
    if not t or not t.isupper():
        return t
    w = t.title().split(" ")
    return " ".join(x.lower() if i and x.lower() in SMALL else x for i, x in enumerate(w))


def person(m):
    """Keep name, party and seat only (no photos)."""
    if not isinstance(m, dict):
        return None
    p = m.get("latestParty") or {}
    return {"id": m.get("id"), "name": m.get("nameDisplayAs") or "", "full": m.get("nameFullTitle") or "",
            "party": p.get("name") or "", "colour": "#" + p["backgroundColour"] if p.get("backgroundColour") else "",
            "seat": (m.get("latestHouseMembership") or {}).get("membershipFrom") or ""}


def chamber(name):
    try:
        d = get(f"https://now-api.parliament.uk/api/Message/message/{name}/current")
    except Exception as e:
        return {"error": str(e)[:120]}
    slides = d.get("slides") or []
    out = {"sitting": bool(slides), "updated": d.get("publishTime")}
    if slides:
        s = slides[0]
        lines = [l for l in s.get("lines", [])]
        text = [l["content"].strip() for l in lines if l.get("contentType") != "Member" and (l.get("content") or "").strip()]
        members = [l.get("member") for l in lines if l.get("contentType") == "Member" and l.get("member")]
        # first block (before a second heading like GRAND COMMITTEE) is the main business
        head = text[0] if text else ""
        kind, label = "business", "In the chamber"
        for rx, k, lab in KINDS:
            if re.search(rx, head, re.I):
                kind, label = k, lab
                break
        body = text[1:] if kind != "business" else text
        # stop at a secondary room heading
        main = []
        for t in body:
            if re.search(r"GRAND COMMITTEE|WESTMINSTER HALL|MOSES ROOM", t, re.I):
                break
            main.append(t)
        title = re.sub(r"\s+", " ", " ".join(main)).strip()
        out.update(kind=kind, label=label, head=nice(head), title=nice(title),
                   member=person(members[0]) if members else None, since=s.get("speakerTime") or s.get("slideTime"))
    nxt = [m.get("content", "") for m in (d.get("scrollingMessages") or [])]
    out["messages"] = [nice(re.sub(r"\s+", " ", m).strip()) for m in nxt if m]
    return out


def downing_street():
    try:
        html, final = get("https://www.youtube.com/@10DowningStreet/live", {"Accept-Language": "en-GB", "Cookie": "CONSENT=YES+1"}, raw=True)
    except Exception as e:
        return {"live": False, "error": str(e)[:120]}
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', html)
    canon = canon.group(1) if canon else final
    m = re.search(r"watch\?v=([\w-]{11})", canon)
    live = bool(m) and ('"isLiveNow":true' in html or '"isLive":true' in html)
    title = ""
    t = re.search(r'<meta name="title" content="([^"]*)"', html) or re.search(r'<title>([^<]*)</title>', html)
    if t:
        title = re.sub(r"\s*-\s*YouTube\s*$", "", t.group(1)).replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
    return {"live": live, "videoId": m.group(1) if (m and live) else "", "title": title if live else ""}


def fresh_govuk(slugs):
    since = (NOW - datetime.timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M:%S")
    p = [("order", "-public_timestamp"), ("count", 10), ("filter_public_timestamp", "from:" + since)]
    p += [("fields", f) for f in ("title", "link", "public_timestamp", "content_store_document_type", "organisations")]
    p += [("filter_content_store_document_type", t) for t in ("speech", "oral_statement", "written_statement", "press_release")]
    p += [("filter_organisations", s) for s in slugs]
    try:
        r = get("https://www.gov.uk/api/search.json?" + urllib.parse.urlencode(p))
    except Exception:
        return []
    return [{"t": x["title"], "u": "https://www.gov.uk" + x["link"], "ts": x.get("public_timestamp"),
             "k": x.get("content_store_document_type"),
             "o": [o.get("acronym") or o.get("title") for o in x.get("organisations", [])][:2]} for x in r.get("results", [])]


def streams():
    """Parliament TV: which of today's events are actually live (IsLive flag on each event page)."""
    try:
        xml, _ = get("https://data.parliamentlive.tv/api/event/feed", raw=True)
    except Exception as e:
        print("parliament tv feed failed:", e, file=sys.stderr)
        return {}
    print("feed entries:", xml.count("<entry"), file=sys.stderr)
    today = datetime.datetime.now(datetime.timezone.utc).astimezone(datetime.timezone(datetime.timedelta(0)))
    out = {}
    for m in re.finditer(r"<id>([0-9a-f-]{36})</id><title[^>]*>([^<]*)</title><updated>([^<]*)</updated>", xml):
        eid, title, upd = m.groups()
        try:
            t = datetime.datetime.fromisoformat(upd.replace("Z", "+00:00"))
        except ValueError:
            continue
        if (NOW - t).total_seconds() > 20 * 3600:
            continue
        try:
            html, _ = get(f"https://parliamentlive.tv/Event/Index/{eid}", raw=True)
            v = re.search(r'name="IsLive" type="hidden" value="(\w+)"', html)
            if v:
                out[eid] = v.group(1).lower() == "true"
            else:
                print("no IsLive flag for", eid, len(html), file=sys.stderr)
        except Exception as e:
            print("event page failed", eid, e, file=sys.stderr)
    return out


def main(path):
    try:
        slugs = [x["base_path"].rsplit("/", 1)[-1] for x in
                 get("https://www.gov.uk/api/content/government/ministers")["links"]["ordered_ministerial_departments"]]
    except Exception:
        slugs = []
    data = {
        "updated": NOW.isoformat(timespec="seconds"),
        "commons": chamber("CommonsMain"),
        "lords": chamber("LordsMain"),
        "no10": downing_street(),
        "fresh": fresh_govuk(slugs) if slugs else [],
        "streams": streams(),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    c, l, n = data["commons"], data["lords"], data["no10"]
    print(f"commons: {c.get('kind')} {c.get('title','')[:60]} ({(c.get('member') or {}).get('name','')}) | lords: {l.get('kind')} | no10 live: {n.get('live')} | fresh: {len(data['fresh'])} | live streams: {sum(data['streams'].values())}/{len(data['streams'])}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "live.json")
