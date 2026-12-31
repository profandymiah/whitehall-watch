# Whitehall Watch

An independent tracker of the UK government: who leads each ministerial department (ministers and senior civil servants), the devolved governments and England's mayors, their official links, and the latest policy announcements, papers and consultations.

**Live site:** https://profandymiah.github.io/whitehall-watch/

## How it stays up to date

`gen.py` pulls fresh data and writes it into the `<script id="ww-data">` block in `index.html`. A GitHub Actions workflow (`.github/workflows/refresh.yml`) runs it once a day (around 06:47 UK time; GitHub can delay scheduled runs), commits the result and republishes the site. You can also run it any time from the repo's **Actions** tab → *Refresh and publish* → *Run workflow*.

To run it locally: `python3 gen.py index.html` (Python 3.9+, no extra packages).

## Live alerts

`live.py` runs every 5 minutes (`.github/workflows/live-watch.yml`). It checks the Commons and Lords annunciators for ministerial statements, urgent questions, PMQs and private notice questions; whether 10 Downing Street is streaming on YouTube; and GOV.UK speeches and statements from the last 90 minutes. It writes `live.json` to the `live-data` branch, which the site reads every minute to show a "Live now" alert. GitHub can delay scheduled runs, so alerts may lag by a few minutes.

## Data sources

- **GOV.UK Content API**: ministerial departments, ministers, boards and senior officials, and each department's official channels.
- **GOV.UK Search API**: press releases, news, speeches, statements, policy papers, consultations, and the seven-day activity counts.
- **UK Parliament Members API**: ministers' constituencies, Parliament profiles, and personal web and social links.
- **UK Parliament**: Parliament TV live event feed and player, What's On calendar, and the chamber annunciators.
- **Calls for evidence**: GOV.UK search and content APIs (every open call for evidence, with deadline, response route and call document) and the UK Parliament committees API (select committee inquiries accepting written evidence). See `calls.py`.
- **Wikidata**: current First Ministers and mayors, and their social links. `devolved.py` holds a researched baseline (Nov 2026); a Wikidata holder replaces it only when their start date is newer, so stale records can't overwrite verified data.
- **GOV.UK**: strategic authority tiers (Established, Mayoral, Foundation) under the English Devolution and Community Empowerment Act 2026.

Not an official government website. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) and Parliamentary information licensed under the [Open Parliament Licence v3.0](https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/).

## The Prime Minister's policies

The "What are the Prime Minister's policies?" section is a hand-curated summary kept in `pm_policies.json` (policy, status, start date, linked legislation, source). `gen.py` copies it into the page on each refresh. It is not fetched automatically, so edit the file and update `reviewed` when policies change.
