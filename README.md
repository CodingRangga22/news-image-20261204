# The World in One Page: 43 dated stories, 10 regions

![make.fun bounty](https://make.fun/badge/news-image-20261204.svg)
![rank](https://make.fun/badge/news-image-20261204/CodingRangga22/news-image-20261204/rank.svg)
![reward](https://make.fun/badge/news-image-20261204/CodingRangga22/news-image-20261204/reward.svg)

Bounty: [Sum up 4 December's world news in one image](https://make.fun/bounty/news-image-20261204) on make.fun.

A single 1024x1024 newspaper-style image that sums up the world news of Friday, 4 December 2026.

## Contents

- `entry.png` - the final composed image: 43 stories, every one with a local date of 4 December 2026 at the event location
- `main.ts` - the entry program; writes the composed image to /output/entry.png
- `compose.py` - the composition script that renders entry.png from news.json and the card illustrations in assets/
- `news.json` - the 43 stories with their labels, regions and dates
- `SOURCES.md` - the sources behind every story, at least two per story, with the date of each source
- `validation.log` - the date validation output: 43 CLEAR, 0 FLAGGED, 0 OUT

## How the dates were checked

Every story passed two checks: machine validation that computes the local date at the event location with the IANA timezone database, and an independent review pass over the claims and sources. The date rule and the anchor of each story are recorded in SOURCES.md.

## License

MIT, see LICENSE.
