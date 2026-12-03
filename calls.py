"""Calls for evidence for Whitehall Watch.

- GOV.UK: every open call for evidence (all departments and public bodies),
  with deadline, what they're asking, the online response portal and the
  call document.
- UK Parliament: select committee inquiries currently accepting written
  evidence, with committee, scope, deadline and submission requirements.
"""
import html, json, re, sys, urllib.parse, urllib.request, datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor

GOV = "https://www.gov.uk"
COM = "https://committees-api.parliament.uk/api"
UA = {"User-Agent": "WhitehallWatch/1.0 (https://profandymiah.github.io/whitehall-watch/)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def ldn(s):
    """Parliament gives UK local times with no offset: attach Europe/London."""
    if not s:
        return s
    try:
        d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=ZoneInfo("Europe/London"))
        return d.isoformat()
    except ValueError:
        return s


def text(h, n=None):
    t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h or ""))).strip()
    if n and len(t) > n:
        t = t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t


def govuk_calls():
    p = [("filter_content_store_document_type", "open_call_for_evidence"), ("order", "end_date"), ("count", 100)]
    p += [("fields", f) for f in ("title", "link", "end_date", "organisations", "description", "public_timestamp")]
    res = get(GOV + "/api/search.json?" + urllib.parse.urlencode(p))["results"]

    def one(r):
        item = {"src": "gov", "t": r["title"], "u": GOV + r["link"], "close": r.get("end_date"),
                "opened": r.get("public_timestamp"),
                "o": [{"t": o.get("title"), "a": o.get("acronym") or "", "s": o.get("slug")} for o in r.get("organisations", [])],
                "sum": (r.get("description") or "").strip()}
        try:
            c = get(GOV + "/api/content" + r["link"])
            det = c.get("details", {})
            item["close"] = det.get("closing_date") or item["close"]
            item["opened"] = det.get("opening_date") or item["opened"]
            body = det.get("body", "")
            ask = text(body, 420)
            if ask and ask.lower() != item["sum"].lower():
                item["ask"] = ask
            if det.get("held_on_another_website_url"):
                item["respond"] = det["held_on_another_website_url"]
            mails = sorted(set(re.findall(r"mailto:([\w.+-]+@[\w.-]+\.\w+)", body)))
            if mails:
                item["email"] = mails[0]
            docs = []
            for a in det.get("attachments", []) or []:
                u = a.get("url", "")
                if not u or re.search(r"welsh|cymraeg", (a.get("title") or "") + u, re.I):
                    continue
                docs.append({"t": a.get("title") or "Call document", "u": u if u.startswith("http") else GOV + u,
                             "f": (a.get("content_type") or "").split("/")[-1].replace("vnd.openxmlformats-officedocument.wordprocessingml.document", "docx")})
                if len(docs) >= 2:
                    break
            if docs:
                item["docs"] = docs
        except Exception as e:
            print("govuk call detail failed:", r["link"], e, file=sys.stderr)
        return item

    with ThreadPoolExecutor(8) as ex:
        return list(ex.map(one, res))


def parliament_inquiries():
    items = get(COM + "/CommitteeBusiness?CurrentlyAcceptingEvidence=true&ShowOnWebsiteOnly=true&Take=200")["items"]
    ids = {i["id"] for i in items}
    # inquiries don't name their committee: map them via each current committee
    coms = get(COM + "/Committees?CommitteeStatus=Current&Take=400")["items"]
    owner = {}

    def scan(c):
        try:
            r = get(f"{COM}/CommitteeBusiness?CommitteeId={c['id']}&CurrentlyAcceptingEvidence=true&Take=50")
            return [(i["id"], c) for i in r.get("items", []) if i["id"] in ids]
        except Exception:
            return []

    with ThreadPoolExecutor(8) as ex:
        for pairs in ex.map(scan, coms):
            for iid, c in pairs:
                owner.setdefault(iid, []).append({"n": c["name"], "h": c.get("house") or "", "id": c["id"]})

    def one(i):
        per = [p for p in i.get("openSubmissionPeriods", []) if p.get("submissionType") == "WrittenEvidence"] or i.get("openSubmissionPeriods", [])
        p = sorted(per, key=lambda x: x.get("endDate") or "9999")[0] if per else {}
        item = {"src": "parl", "id": i["id"], "t": i["title"], "kind": (i.get("type") or {}).get("name", "Inquiry"),
                "u": f"https://committees.parliament.uk/work/{i['id']}/",
                "close": ldn(p.get("endDate")), "opened": ldn(p.get("startDate")), "status": text(p.get("statusMessage")),
                "com": owner.get(i["id"], [])}
        try:
            d = get(f"{COM}/CommitteeBusiness/{i['id']}")
            item["sum"] = text(d.get("scope"), 520)
        except Exception as e:
            print("inquiry detail failed:", i["id"], e, file=sys.stderr)
        return item

    with ThreadPoolExecutor(8) as ex:
        return list(ex.map(one, items))


def build():
    out = []
    for name, fn in (("GOV.UK calls for evidence", govuk_calls), ("Parliament inquiries", parliament_inquiries)):
        try:
            got = fn()
            print(f"{name}: {len(got)}", file=sys.stderr)
            out += got
        except Exception as e:
            print(f"{name} failed:", e, file=sys.stderr)
    return sorted(out, key=lambda x: x.get("close") or "9999")


if __name__ == "__main__":
    b = build()
    for x in b:
        print((x.get("close") or "")[:16], x["src"], "|", x["t"][:60], "|", [o.get("a") or o.get("t") for o in x.get("o", [])] or [c["n"] for c in x.get("com", [])],
              "| respond" if x.get("respond") else "", "| docs" if x.get("docs") else "", "| ask" if x.get("ask") else "")
