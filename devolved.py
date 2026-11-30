"""Devolved and regional government for Whitehall Watch.

BASELINE is a researched snapshot (30 Nov 2026). On each refresh, Wikidata is
asked who currently holds each office. A Wikidata holder replaces the baseline
only if their start date is later than the baseline's, so stale Wikidata
records can never overwrite newer verified data. Leaders' social links also
come from Wikidata.
"""
import json, re, sys, urllib.request, urllib.parse

WD = "https://query.wikidata.org/sparql"
UA = {"User-Agent": "WhitehallWatch/1.0 (https://profandymiah.github.io/whitehall-watch/)"}

# kind: nation | emsa (Established Mayoral Strategic Authority) | msa (Mayoral) | fsa (Foundation)
# pos: [col, row, colspan, rowspan] on a 5 x 9 tile map of the UK
BASELINE = [
 {"id":"scot","name":"Scotland","short":"SCO","kind":"nation","body":"Scottish Government","leg":"Scottish Parliament","site":"https://www.gov.scot/","pos":[2,0,2,2],
  "leaders":[{"role":"First Minister","office":"Q1362216","name":"John Swinney","party":"SNP","since":"2024-05-08"}],"note":"Re-elected First Minister by MSPs on 19 May 2026 after the SNP won 58 seats."},
 {"id":"ni","name":"Northern Ireland","short":"NI","kind":"nation","body":"Northern Ireland Executive","leg":"Northern Ireland Assembly","site":"https://www.northernireland.gov.uk/","pos":[0,2,1,2],
  "leaders":[{"role":"First Minister","office":"Q22979263","name":"Michelle O'Neill","party":"Sinn Féin","since":"2024-02-03"},
             {"role":"deputy First Minister","office":"Q11954685","name":"Emma Little-Pengelly","party":"DUP","since":"2024-02-03"}],
  "note":"A power-sharing executive: the First Minister and deputy First Minister hold a joint office with equal authority."},
 {"id":"wales","name":"Wales","short":"WAL","kind":"nation","body":"Welsh Government","leg":"Senedd Cymru","site":"https://www.gov.wales/","pos":[1,5,1,2],
  "leaders":[{"role":"First Minister","office":"Q18996","name":"Rhun ap Iorwerth","party":"Plaid Cymru","since":"2026-05-12"}],"note":"Plaid Cymru minority government formed after the May 2026 Senedd election; the first non-Labour First Minister since devolution."},
 {"id":"london","name":"Greater London","short":"LDN","kind":"emsa","body":"Greater London Authority","site":"https://www.london.gov.uk/","pos":[4,7,1,1],"police":True,"fire":True,
  "leaders":[{"role":"Mayor of London","office":"Q38931","name":"Sir Sadiq Khan","party":"Labour","since":"2016-05-09"}]},
 {"id":"gm","name":"Greater Manchester","short":"GM","kind":"emsa","body":"Greater Manchester Combined Authority","site":"https://www.greatermanchester-ca.gov.uk/","pos":[2,4,1,1],"police":True,"fire":True,
  "leaders":[{"role":"Mayor","office":"Q19655061","name":"Bev Craig","party":"Labour & Co-op","since":"2026-08-03"}],"note":"Elected in the July 2026 by-election after Andy Burnham became Prime Minister."},
 {"id":"wm","name":"West Midlands","short":"WM","kind":"emsa","body":"West Midlands Combined Authority","site":"https://www.wmca.org.uk/","pos":[2,6,1,1],
  "leaders":[{"role":"Mayor","office":"Q28450344","name":"Richard Parker","party":"Labour & Co-op","since":"2024-05-02"}]},
 {"id":"lcr","name":"Liverpool City Region","short":"LCR","kind":"emsa","body":"Liverpool City Region Combined Authority","site":"https://www.liverpoolcityregion-ca.gov.uk/","pos":[1,4,1,1],
  "leaders":[{"role":"Mayor","office":"Q28530241","name":"Steve Rotheram","party":"Labour","since":"2017-05-04"}]},
 {"id":"ne","name":"North East","short":"NE","kind":"emsa","body":"North East Combined Authority","site":"https://www.northeast-ca.gov.uk/","pos":[3,2,1,1],
  "leaders":[{"role":"Mayor","office":"Q123262851","name":"Kim McGuinness","party":"Labour & Co-op","since":"2024-05-07"}]},
 {"id":"tees","name":"Tees Valley","short":"TV","kind":"msa","body":"Tees Valley Combined Authority","site":"https://teesvalley-ca.gov.uk/","pos":[4,3,1,1],
  "leaders":[{"role":"Mayor","office":"Q28530242","name":"Lord Houchen","party":"Conservative","since":"2017-05-08"}]},
 {"id":"cumbria","name":"Cumbria","short":"CUM","kind":"msa","body":"Cumbria Combined Authority","pos":[2,2,1,1],"pending":"First mayor elected May 2027"},
 {"id":"lancs","name":"Lancashire","short":"LAN","kind":"fsa","body":"Lancashire Combined County Authority","pos":[2,3,1,1],"pending":"Foundation tier: no elected mayor"},
 {"id":"yny","name":"York & North Yorkshire","short":"YNY","kind":"emsa","body":"York and North Yorkshire Combined Authority","site":"https://yorknorthyorks-ca.gov.uk/","pos":[3,3,1,1],"police":True,"fire":True,
  "leaders":[{"role":"Mayor","office":"Q113540380","name":"David Skaith","party":"Labour & Co-op","since":"2024-05-02"}],"note":"Promoted to Established status on 31 July 2026, the first rural mayoral area to reach it."},
 {"id":"wy","name":"West Yorkshire","short":"WY","kind":"emsa","body":"West Yorkshire Combined Authority","site":"https://www.westyorks-ca.gov.uk/","pos":[3,4,1,1],"police":True,
  "leaders":[{"role":"Mayor","office":"Q96392376","name":"Tracy Brabin","party":"Labour & Co-op","since":"2021-05-06"}]},
 {"id":"hull","name":"Hull & East Yorkshire","short":"HEY","kind":"msa","body":"Hull and East Yorkshire Combined Authority","site":"https://www.hullandeastyorkshire.gov.uk/","pos":[4,4,1,1],
  "leaders":[{"role":"Mayor","office":"Q125121248","name":"Luke Campbell","party":"Reform UK","since":"2025-05-01"}]},
 {"id":"cheshire","name":"Cheshire & Warrington","short":"C&W","kind":"msa","body":"Cheshire and Warrington Combined Authority","pos":[2,5,1,1],"pending":"First mayor elected May 2027"},
 {"id":"sy","name":"South Yorkshire","short":"SY","kind":"emsa","body":"South Yorkshire Mayoral Combined Authority","site":"https://www.southyorkshire-ca.gov.uk/","pos":[3,5,1,1],"police":True,
  "leaders":[{"role":"Mayor","office":"Q55622557","name":"Oliver Coppard","party":"Labour & Co-op","since":"2022-05-02"}]},
 {"id":"lincs","name":"Greater Lincolnshire","short":"GL","kind":"msa","body":"Greater Lincolnshire Combined County Authority","site":"https://greaterlincolnshire-cca.gov.uk/","pos":[4,5,1,1],
  "leaders":[{"role":"Mayor","office":"Q125121237","name":"Dame Andrea Jenkyns","party":"Reform UK","since":"2025-05-06"}]},
 {"id":"em","name":"East Midlands","short":"EM","kind":"emsa","body":"East Midlands Combined County Authority","site":"https://www.eastmidlands-cca.gov.uk/","pos":[3,6,1,1],
  "leaders":[{"role":"Mayor","office":"Q121568264","name":"Claire Ward","party":"Labour & Co-op","since":"2024-05-07"}],"note":"Promoted to Established status on 31 July 2026."},
 {"id":"cpca","name":"Cambridgeshire & Peterborough","short":"C&P","kind":"emsa","body":"Cambridgeshire and Peterborough Combined Authority","site":"https://cambridgeshirepeterborough-ca.gov.uk/","pos":[4,6,1,1],
  "leaders":[{"role":"Mayor","office":"Q28530239","name":"Paul Bristow","party":"Conservative","since":"2025-05-05"}],"note":"Promoted to Established status on 31 July 2026."},
 {"id":"woe","name":"West of England","short":"WoE","kind":"emsa","body":"West of England Combined Authority","site":"https://www.westofengland-ca.gov.uk/","pos":[1,7,1,1],
  "leaders":[{"role":"Mayor","office":"Q28530240","name":"Helen Godwin","party":"Labour & Co-op","since":"2025-05-05"}],"note":"Promoted to Established status on 31 July 2026."},
 {"id":"devon","name":"Devon, Plymouth & Torbay","short":"DPT","kind":"fsa","body":"Devon, Plymouth and Torbay Strategic Authority","pos":[1,8,1,1],"pending":"Moving to mayoral tier; first mayor May 2028"},
 {"id":"hants","name":"Hampshire & the Solent","short":"H&S","kind":"msa","body":"Hampshire and the Solent Combined County Authority","pos":[3,8,1,1],"pending":"First mayor elected May 2028"},
 {"id":"sussex","name":"Sussex & Brighton","short":"S&B","kind":"msa","body":"Sussex and Brighton Combined County Authority","pos":[4,8,1,1],"pending":"First mayor elected May 2028"},
]

SOCIAL = {"P856": ("website", "{}"), "P2002": ("x", "https://x.com/{}"), "P2013": ("facebook", "https://www.facebook.com/{}"),
          "P2003": ("instagram", "https://www.instagram.com/{}/"), "P12361": ("bluesky", "https://bsky.app/profile/{}"),
          "P7085": ("tiktok", "https://www.tiktok.com/@{}")}


def norm(n):
    n = re.sub(r"^(Sir|Dame|Lord|Lady|Baroness|Dr)\s+", "", n.strip())
    return re.sub(r"[^a-z]", "", n.lower())


def sparql(q):
    u = WD + "?" + urllib.parse.urlencode({"query": q, "format": "json"})
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r:
        return json.load(r)["results"]["bindings"]


def holders(offices):
    vals = " ".join("wd:" + o for o in offices)
    sel = " ".join("?" + p for p in SOCIAL)
    opt = " ".join(f"OPTIONAL {{ ?p wdt:{p} ?{p} }}" for p in SOCIAL)
    q = f"""SELECT ?office ?p ?pLabel ?start ?partyLabel {sel} WHERE {{
      VALUES ?office {{ {vals} }} ?p p:P39 ?st. ?st ps:P39 ?office. OPTIONAL {{ ?st pq:P580 ?start }}
      FILTER NOT EXISTS {{ ?st pq:P582 ?end }}
      OPTIONAL {{ ?p p:P102 ?ps. ?ps ps:P102 ?party. FILTER NOT EXISTS {{ ?ps pq:P582 ?pe }} }}
      {opt}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,cy,ga". }} }}"""
    out = {}
    for b in sparql(q):
        o = b["office"]["value"].rsplit("/", 1)[1]
        pid = b["p"]["value"].rsplit("/", 1)[1]
        h = out.setdefault(o, {}).setdefault(pid, {"name": b["pLabel"]["value"], "start": "", "party": set(), "links": {}})
        if "start" in b:
            h["start"] = max(h["start"], b["start"]["value"][:10])
        if "partyLabel" in b:
            h["party"].add(b["partyLabel"]["value"])
        for p, (k, fmt) in SOCIAL.items():
            if p in b and k not in h["links"]:
                h["links"][k] = fmt.format(b[p]["value"])
    return out


def party_name(s):
    s = set(s)
    if "Labour Party" in s and "Co-operative Party" in s:
        return "Labour & Co-op"
    m = {"Labour Party": "Labour", "Conservative Party": "Conservative", "Scottish National Party": "SNP",
         "Democratic Unionist Party": "DUP", "Liberal Democrats": "Liberal Democrats", "Green Party of England and Wales": "Green"}
    for k in s:
        return m.get(k, k)
    return ""


def build():
    areas = json.loads(json.dumps(BASELINE))
    offices = [l["office"] for a in areas for l in a.get("leaders", [])]
    try:
        H = holders(offices)
    except Exception as e:  # Wikidata down: keep the verified baseline
        print("wikidata lookup failed; using baseline:", e, file=sys.stderr)
        H = {}
    changes = []
    for a in areas:
        for l in a.get("leaders", []):
            hs = H.get(l["office"], {})
            match = next((h for h in hs.values() if norm(h["name"]) and (norm(h["name"]) in norm(l["name"]) or norm(l["name"]) in norm(h["name"]))), None)
            newer = sorted((h for h in hs.values() if h["start"] and h["start"] > l["since"] and h is not match
                            and not re.fullmatch(r"Q\d+", h["name"])), key=lambda h: h["start"])
            if newer:
                n = newer[-1]
                changes.append(f"{a['name']}: {l['name']} -> {n['name']} ({n['start']})")
                l.update(name=n["name"], since=n["start"], party=party_name(n["party"]) or l["party"], updated=True)
                match = n
            if match:
                l["links"] = match["links"]
    for c in changes:
        print("devolved change:", c, file=sys.stderr)
    return areas


if __name__ == "__main__":
    print(json.dumps(build(), indent=1, ensure_ascii=False)[:3000])
