#!/usr/bin/env python3
"""Whitehall Watch data generator.
Pulls UK government departments, ministers, policy announcements and
consultations from GOV.UK's public APIs and writes them into index.html
between the <script id="ww-data"> tags.

Usage: python3 gen.py index.html
"""
import json, os, re, sys, datetime, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import devolved
import calls

API = "https://www.gov.uk"
NEWS_TYPES = ["press_release", "news_story", "speech", "written_statement", "oral_statement"]
POLICY_TYPES = ["policy_paper", "open_consultation", "consultation_outcome", "government_response", "closed_consultation"]
FIELDS = ["title", "description", "link", "public_timestamp", "organisations",
          "content_store_document_type", "end_date"]


def get(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "WhitehallWatch/1.0"})
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            if n == tries - 1:
                raise
            import time
            time.sleep(2 * (n + 1))


def search(types, orgs, count=20, extra=None):
    p = [("order", "-public_timestamp"), ("count", count)]
    p += [("fields", f) for f in FIELDS]
    p += [("filter_content_store_document_type", t) for t in types]
    p += [("filter_organisations", s) for s in orgs]
    p += extra or []
    return get(API + "/api/search.json?" + urllib.parse.urlencode(p))


def item(r, slugset):
    orgs = [o.get("slug") for o in r.get("organisations", []) if o.get("slug") in slugset]
    return {
        "t": r.get("title", "").strip(),
        "d": (r.get("description") or "").strip()[:280],
        "u": API + r["link"] if r.get("link", "").startswith("/") else r.get("link", ""),
        "ts": r.get("public_timestamp"),
        "k": r.get("content_store_document_type"),
        "o": orgs,
        "close": r.get("end_date"),
    }


PARL = "https://members-api.parliament.uk/api/Members"
LINKTREE = re.compile(r"linktr\.ee|beacons\.ai|lnk\.bio|bio\.link|linkin\.bio|campsite\.bio|solo\.to", re.I)
_parl_cache = {}


def parl_name(n):
    n = re.sub(r"^(The )?Rt\.? Hon\.?\s+", "", n.strip())
    n = re.sub(r"^(Sir|Dame|Dr|Professor|Prof)\s+", "", n)
    toks = [t for t in n.split() if not re.fullmatch(r"[A-Z]{2,}[A-Z,]*|KC|MP|QC|\(.*\)", t.strip(","))]
    return " ".join(toks).strip(", ")


def parl_links(name):
    """Look a minister up in Parliament's Members API; return profile + web links."""
    q = parl_name(name)
    if q in _parl_cache:
        return _parl_cache[q]
    out = None
    try:
        r = get(PARL + "/Search?" + urllib.parse.urlencode({"Name": q, "IsCurrentMember": "true", "take": 5}))
        key = re.sub(r"\s+of\s+.*$", "", q).split()[-1].lower()
        for it in r.get("items", []):
            v = it["value"]
            if key in v["nameDisplayAs"].lower():
                links = []
                c = get(f"{PARL}/{v['id']}/Contact")
                for x in c.get("value", []):
                    u = (x.get("line1") or "").strip()
                    if x.get("isWebAddress") and u.startswith("http"):
                        t = x.get("type") or "Website"
                        if LINKTREE.search(u):
                            t = "Link tree"
                        t = t.replace(" (formerly Twitter)", "")
                        links.append({"t": t, "u": u})
                out = {"p": f"https://members.parliament.uk/member/{v['id']}", "h": v["latestHouseMembership"].get("house"),
                       "c": v["latestHouseMembership"].get("membershipFrom"), "l": links}
                break
    except Exception as e:
        print("parliament lookup failed:", q, e, file=sys.stderr)
    _parl_cache[q] = out
    return out


def social(org_details):
    out = []
    for x in org_details.get("social_media_links", []) or []:
        u = x.get("href", "")
        if not u.startswith("http"):
            continue
        t = (x.get("service_type") or "link").replace("_", " ")
        if LINKTREE.search(u) or "/about/social-media-use" in u:
            t = "link tree"
        out.append({"t": t, "u": u, "title": x.get("title", "")})
    return out


def clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def main(path):
    now = datetime.datetime.now(datetime.timezone.utc)
    m = get(API + "/api/content/government/ministers")
    L = m["links"]
    depts, slugs = [], []
    people = set()
    for d in L["ordered_ministerial_departments"]:
        slug = d["base_path"].rsplit("/", 1)[-1]
        slugs.append(slug)
        role_ids = {r["content_id"] for r in d["links"].get("ordered_roles", [])}
        ministers = []
        for p in d["links"].get("ordered_ministers", []):
            cur = [ra for ra in p["links"].get("role_appointments", []) if ra["details"].get("current")]
            mine = [ra for ra in cur if ra["links"]["role"][0]["content_id"] in role_ids] or cur
            roles = [clean(ra["links"]["role"][0]["title"]) for ra in mine]
            ministers.append({"n": clean(p["title"]), "r": roles, "u": API + p["base_path"]})
            people.add(p["content_id"])
        acr = d["details"].get("acronym") or ""
        board, nchild, chan = [], 0, []
        try:
            org = get(API + "/api/content/government/organisations/" + slug)
            ol = org.get("links", {})
            org_roles = {r["content_id"] for r in ol.get("ordered_roles", [])}
            nchild = len(ol.get("ordered_child_organisations", []))
            chan = social(org.get("details", {}))
            for key in ("ordered_board_members", "ordered_chief_professional_officers",
                        "ordered_military_personnel", "ordered_special_representatives"):
                for p in ol.get(key, []):
                    cur = [ra for ra in p["links"].get("role_appointments", []) if ra["details"].get("current")]
                    mine = [ra for ra in cur if ra["links"]["role"][0]["content_id"] in org_roles] or cur
                    roles = [clean(ra["links"]["role"][0]["title"]) for ra in mine]
                    if roles:
                        board.append({"n": clean(p["title"]), "r": roles, "u": API + p["base_path"]})
        except Exception as e:
            print("leadership fetch failed for", slug, e, file=sys.stderr)
        depts.append({"s": slug, "t": clean(d["title"]), "a": acr, "u": API + d["base_path"],
                      "m": ministers, "b": board, "kids": nchild, "ch": chan})

    def plist(key):
        out = []
        for p in L.get(key, []):
            cur = [clean(ra["links"]["role"][0]["title"]) for ra in p["links"].get("role_appointments", [])
                   if ra["details"].get("current")]
            out.append({"n": clean(p["title"]), "r": cur, "u": API + p["base_path"]})
            people.add(p["content_id"])
        return out

    cabinet = plist("ordered_cabinet_ministers")
    attends = plist("ordered_also_attends_cabinet")
    whip_keys = [k for k in L if "whip" in k]
    for k in whip_keys:
        plist(k)

    # Parliament profiles and personal channels for every minister
    plist_all = [m for d in depts for m in d["m"]] + cabinet + attends
    names = sorted({m["n"] for m in plist_all})
    with ThreadPoolExecutor(8) as ex:
        found = dict(zip(names, ex.map(parl_links, names)))
    for m in plist_all:
        if found.get(m["n"]):
            m["pl"] = found[m["n"]]

    slugset = set(slugs)
    news = [item(r, slugset) for r in search(NEWS_TYPES, slugs, 80)["results"]]
    policy = [item(r, slugset) for r in search(["policy_paper", "consultation_outcome", "government_response"], slugs, 50)["results"]]
    openc = [item(r, slugset) for r in search(["open_consultation"], slugs, 100)["results"]]
    openc = [c for c in openc if c["close"] and datetime.datetime.fromisoformat(c["close"]) >= now]
    openc.sort(key=lambda c: c["close"])

    # per-department latest items so every department has something to show
    seen = {x["u"] for x in news + policy + openc}
    for s in slugs:
        for r in search(NEWS_TYPES + POLICY_TYPES, [s], 6)["results"]:
            it = item(r, slugset)
            if it["u"] not in seen:
                seen.add(it["u"])
                (news if it["k"] in NEWS_TYPES else policy).append(it)

    # 7-day pulse: announcements + policy items per department
    since = (now - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
    pulse = {}
    for s in slugs:
        r = search(NEWS_TYPES + POLICY_TYPES, [s], 0, [("filter_public_timestamp", "from:" + since)])
        pulse[s] = r["total"]
    tot7 = search(NEWS_TYPES + POLICY_TYPES, slugs, 0, [("filter_public_timestamp", "from:" + since)])["total"]

    # devolved and regional government (baseline + Wikidata), dropping dead personal websites
    dev = devolved.build()
    def alive(u):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 WhitehallWatch"}, method="GET")
            with urllib.request.urlopen(req, timeout=12) as r:
                return r.status < 400
        except urllib.error.HTTPError as e:
            return e.code in (401, 403, 405, 429)  # bot-blocked but live
        except Exception:
            return False
    for a in dev:
        for l in a.get("leaders", []):
            w = l.get("links", {}).get("website")
            if w and not alive(w):
                l["links"].pop("website")

    evidence = calls.build()
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pm_policies.json"), encoding="utf-8") as f:
            pm = json.load(f)
    except Exception as e:
        print("pm_policies.json not loaded:", e, file=sys.stderr)
        pm = None

    data = {
        "evidence": evidence,
        "pm": pm,
        "devolved": dev,
        "generated": now.isoformat(timespec="minutes"),
        "since": since,
        "depts": depts,
        "cabinet": cabinet,
        "attends": attends,
        "ministerCount": len(people),
        "news": news,
        "policy": policy,
        "open": openc,
        "pulse": pulse,
        "pulseTotal": tot7,
    }
    # sanity check: never overwrite a good page with a broken pull
    if len(depts) < 20 or len(news) < 50:
        sys.exit(f"sanity check failed: {len(depts)} depts, {len(news)} news items - page not updated")
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = open(path, encoding="utf-8").read()
    new, n = re.subn(r'(<script id="ww-data" type="application/json">).*?(</script>)',
                     lambda mm: mm.group(1) + blob + mm.group(2), html, count=1, flags=re.S)
    if n != 1:
        sys.exit("data block not found")
    open(path, "w", encoding="utf-8").write(new)
    print(f"ok: {sum(1 for d in depts for m in d['m'] if m.get('pl'))}/{sum(len(d['m']) for d in depts)} ministers linked, {len(depts)} depts, {sum(len(d['b']) for d in depts)} officials, {len(people)} people, {len(news)} news, {len(policy)} policy, {len(openc)} open, 7d={tot7}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "index.html")
