# Whitehall Watch

An independent tracker of the UK government: who leads each ministerial department (ministers and senior civil servants), their official links, and the latest policy announcements, papers and consultations.

**Live site:** https://profandymiah.github.io/whitehall-watch/

## How it stays up to date

`gen.py` pulls fresh data and writes it into the `<script id="ww-data">` block in `index.html`. A GitHub Actions workflow (`.github/workflows/refresh.yml`) runs it twice a day (07:47 and 17:47 UK time), commits the result and republishes the site. You can also run it any time from the repo's **Actions** tab → *Refresh and publish* → *Run workflow*.

To run it locally: `python3 gen.py index.html` (Python 3.9+, no extra packages).

## Data sources

- **GOV.UK Content API**: ministerial departments, ministers, boards and senior officials, and each department's official channels.
- **GOV.UK Search API**: press releases, news, speeches, statements, policy papers, consultations, and the seven-day activity counts.
- **UK Parliament Members API**: ministers' constituencies, Parliament profiles, and personal web and social links.

Not an official government website. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) and Parliamentary information licensed under the [Open Parliament Licence v3.0](https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/).
