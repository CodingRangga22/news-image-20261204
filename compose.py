#!/usr/bin/env python3
"""Compose the Friday 4 December 2026 world-news front page (1024x1024).

Reads news.json in this directory, validates every story's date and sources,
lays out a three-tier newspaper front page with PIL, and writes entry.png
plus validation.log. Deterministic: fixed fonts, no random seed, no clock.
Any hard-rule violation stops the build with a clear error.

Layout (data-driven, same code from 2 stories to 29):
  Tier 1: one lead story, large, with illustration (about 25% of canvas).
  Tier 2: medium illustrated cards (1 wide card, or a 2/3/4-column grid).
  Tier 3: compact index lines, two columns, text only, numbered
  sequentially down each column. Then a footer repeating the date plus
  a UTC timeline strip and a DATE CHECK line.
"""
import json
import os
import sys
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image, ImageDraw, ImageFont

REPO = os.path.dirname(os.path.abspath(__file__))
NEWS_PATH = os.path.join(REPO, "news.json")
ENTRY_PATH = os.path.join(REPO, "entry.png")
LOG_PATH = os.path.join(REPO, "validation.log")

EDITION = date(2026, 12, 4)
WINDOW_START = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
MAX_BYTES = 1048576
W = H = 1024
MARGIN = 28
CONTENT_W = W - 2 * MARGIN
MASTHEAD_END = 124          # masthead block: y 0..124
FOOTER_START = 940          # footer block: y 940..1024
CONTENT_TOP = MASTHEAD_END + 10
CONTENT_BOTTOM = FOOTER_START - 10
CONTENT_H = CONTENT_BOTTOM - CONTENT_TOP
GAP = 8

INK = (17, 17, 17)
PAPER = (255, 255, 255)
RED = (178, 34, 34)
GREY = (110, 110, 110)
LIGHT_GREY = (235, 235, 235)
DOT_GREY = (155, 155, 155)
DECK = (48, 48, 48)

BANNED_WORDS = [
    "tonight", "this morning", "this evening", "this afternoon",
    "yesterday", "tomorrow", "last night",
]
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
FONT_REGULAR = os.path.join(FONT_DIR, "DejaVuSans.ttf")
FONT_BOLD = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")

MAX_STORIES = 29            # 1 lead + 8 tier-2 cards + 20 index lines
MAX_TIER2 = 8
MAX_TIER3 = 20


def fail(message):
    raise SystemExit("ERROR: " + message)


def load_font(path, size):
    if not os.path.exists(path):
        fail("font file missing: %s (DejaVu Sans required, no fallback)" % path)
    return ImageFont.truetype(path, size)



def wrap(font, text, max_width):
    lines = []
    current = ""
    for word in text.split():
        trial = (current + " " + word).strip()
        if font.getlength(trial) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def parse_iso(value, field, story_id):
    if not value or not isinstance(value, str):
        fail("story %s: field %s is empty or missing" % (story_id, field))
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        fail("story %s: field %s is not ISO-8601: %r" % (story_id, field, value))
    if parsed.tzinfo is None:
        fail("story %s: field %s has no timezone: %r" % (story_id, field, value))
    return parsed


def validate_stories(data):
    """Validate dates and sources. Returns (stories, results, notes).

    Tier rules (local date at the event location decides; the UTC window is
    only the outer bound). The date checked is the story's 4 Dec ANCHOR:
    the event itself, or its first official announcement where the event
    predates 4 Dec (Sarov blast announced 4 Dec, Japan ruling announced
    by lawyers 4 Dec, Papua toll announced 4 Dec, Hormuz strikes announced
    4 Dec, Macron attendance 4 Dec). event_local_datetime records that
    anchor, and first_reported says which it is, so the rule is honest
    about what is dated 4 Dec.
      CLEAR  - anchor local date is 4 Dec 2026 and the UTC stamp is in
               the window.
      FLAG   - anchor local date is not 4 Dec but the UTC stamp is in the
               window, or the zone cannot be mapped to one IANA zone.
      OUT    - UTC stamp outside the window, or time evidence insufficient.
    An OUT story stops the build: it must be removed from news.json by a
    human, never silently dropped. A FLAG story is kept only by explicit
    human decision (it is in news.json) and is printed at the top of the
    build report.
    """
    errors = []
    results = []
    stories = data.get("stories")
    if not isinstance(stories, list) or not stories:
        fail("news.json holds no stories list")
    if len(stories) > MAX_STORIES:
        fail("news.json holds %d stories, layout maximum is %d; trim the "
             "lowest-confidence index rows first" % (len(stories), MAX_STORIES))
    for story in stories:
        sid = story.get("id", "?")
        sources = story.get("sources") or []
        if len(sources) < 2:
            errors.append("story %s: only %d source(s), need at least 2"
                          % (sid, len(sources)))
        dates = story.get("source_dates") or {}
        for url in sources:
            if url not in dates:
                errors.append("story %s: no publish date for source %s"
                              % (sid, url))
            else:
                try:
                    date.fromisoformat(dates[url])
                except ValueError:
                    errors.append("story %s: bad publish date %r for %s"
                                  % (sid, dates[url], url))
        for field in ("event_timezone", "event_local_datetime",
                      "event_utc_datetime", "first_reported", "label",
                      "event_location", "region"):
            if not story.get(field):
                errors.append("story %s: field %s is empty or missing"
                              % (sid, field))
        if story.get("tier") not in (1, 2, 3):
            errors.append("story %s: tier must be 1, 2 or 3, got %r"
                          % (sid, story.get("tier")))
        label = (story.get("label") or "").lower()
        for word in BANNED_WORDS:
            if word in label:
                errors.append("story %s: label holds banned relative-time "
                              "word %r" % (sid, word))
        deck = (story.get("first_reported") or "").lower()
        for word in BANNED_WORDS:
            if word in deck:
                errors.append("story %s: first_reported holds banned "
                              "relative-time word %r" % (sid, word))
        if errors:
            continue
        utc_dt = parse_iso(story["event_utc_datetime"],
                           "event_utc_datetime", sid)
        local_dt = parse_iso(story["event_local_datetime"],
                             "event_local_datetime", sid)
        if abs((local_dt.astimezone(timezone.utc) - utc_dt).total_seconds()) > 60:
            errors.append("story %s: event_local_datetime and "
                          "event_utc_datetime disagree by more than 60s"
                          % sid)
            continue
        zone_name = story["event_timezone"]
        try:
            zone = ZoneInfo(zone_name)
        except (ZoneInfoNotFoundError, ValueError):
            results.append({"id": sid, "tier": "FLAG",
                            "reason": "event_timezone %r is not a known "
                            "IANA zone; local date cannot be computed, "
                            "needs human check" % zone_name})
            continue
        local_date = utc_dt.astimezone(zone).date()
        if local_date != local_dt.date():
            errors.append("story %s: event_local_datetime date %s does not "
                          "match UTC stamp converted to %s (%s)"
                          % (sid, local_dt.date(), zone_name, local_date))
            continue
        reported = story.get("reported_date", "")
        in_window = WINDOW_START <= utc_dt <= WINDOW_END
        if not in_window:
            results.append({"id": sid, "tier": "OUT",
                            "reason": "UTC stamp %s is outside the window "
                            "%s to %s"
                            % (story["event_utc_datetime"],
                               WINDOW_START.isoformat(),
                               WINDOW_END.isoformat())})
        # CLEAR needs the local event date itself to be 4 Dec. A 4 Dec
        # report date alone does not clear a 3 Dec event (second checker
        # pass, 5 Dec: the old escape hatch cleared stories whose local
        # date was 3 Dec because some source was published on 4 Dec).
        elif local_date == EDITION:
            results.append({"id": sid, "tier": "CLEAR",
                            "reason": "local date %s in %s, UTC stamp %s "
                            "inside window, reported %s"
                            % (local_date, zone_name,
                               story["event_utc_datetime"], reported)})
        else:
            results.append({"id": sid, "tier": "FLAG",
                            "reason": "local date %s in %s is not 4 Dec, "
                            "but UTC stamp %s is inside the window; "
                            "needs human check"
                            % (local_date, zone_name,
                               story["event_utc_datetime"])})
    if errors:
        for message in errors:
            print("ERROR: " + message)
        fail("validation failed with %d problem(s); fix news.json" % len(errors))
    outs = [r for r in results if r["tier"] == "OUT"]
    if outs:
        for r in outs:
            print("ERROR: OUT story %s: %s" % (r["id"], r["reason"]))
        fail("%d story/stories are OUT of the 4 Dec window; remove them "
             "from news.json (never silently dropped)" % len(outs))
    notes = []
    tier1 = [s for s in stories if s["tier"] == 1]
    if not tier1:
        fail("news.json holds no tier-1 lead story")
    if len(tier1) > 1:
        notes.append("more than one tier-1 story; only %s stays lead, "
                     "%s demoted to tier 2"
                     % (tier1[0]["id"],
                        ", ".join(s["id"] for s in tier1[1:])))
    return stories, results, notes


def order_stories(stories):
    """Display order: lead, tier 2, tier 3. Demote overflow, never drop."""
    tier1 = [s for s in stories if s["tier"] == 1]
    tier2 = [s for s in stories if s["tier"] == 2]
    tier3 = [s for s in stories if s["tier"] == 3]
    lead = tier1[0]
    tier2 = tier1[1:] + tier2
    if len(tier2) > MAX_TIER2:
        overflow = tier2[MAX_TIER2:]
        tier2 = tier2[:MAX_TIER2]
        tier3 = overflow + tier3
    if len(tier3) > MAX_TIER3:
        fail("too many index stories: %d (max %d); trim the "
             "lowest-confidence index rows first" % (len(tier3), MAX_TIER3))
    ordered = [lead] + tier2 + tier3
    for i, story in enumerate(ordered, 1):
        story["_num"] = i
        story["_display_tier"] = 1 if i == 1 else (
            2 if story in tier2 else 3)
    return lead, tier2, tier3, ordered


class Composer:
    def __init__(self, lead, tier2, tier3, ordered):
        self.lead = lead
        self.tier2 = tier2
        self.tier3 = tier3
        self.ordered = ordered
        self.img = Image.new("RGB", (W, H), PAPER)
        self.draw = ImageDraw.Draw(self.img)
        self.boxes = []       # text boxes (x0, y0, x1, y1, what)
        self.img_boxes = []   # image boxes, text must not cross them
        self.fonts = {
            "mast": load_font(FONT_BOLD, 72),
            "lead": load_font(FONT_BOLD, 44),
            "lead_small": load_font(FONT_BOLD, 42),
            "card": load_font(FONT_BOLD, 24),
            "card_wide": load_font(FONT_BOLD, 26),
            "deck": load_font(FONT_REGULAR, 18),
            "kick": load_font(FONT_BOLD, 16),
            "idx": load_font(FONT_REGULAR, 18),
            "foot": load_font(FONT_REGULAR, 16),
            "foot_bold": load_font(FONT_BOLD, 16),
        }

    # -- drawing helpers -------------------------------------------------
    def text(self, xy, string, font, fill=INK):
        bbox = self.draw.textbbox(xy, string, font=font)
        self.boxes.append((bbox[0], bbox[1], bbox[2], bbox[3], string[:48]))
        self.draw.text(xy, string, font=font, fill=fill)
        return bbox

    def text_centered(self, y, string, font, fill=INK):
        width = font.getlength(string)
        x = (W - width) / 2
        return self.text((x, y), string, font, fill)

    def tracked_text(self, y, string, font, max_width, fill=INK):
        """Draw with tightened tracking so a wide masthead still fits.

        Centres the actual ink (not the advance width) so the left and
        right margins match visually: the last glyph's side bearing
        otherwise leaves one margin visibly shorter than the other.
        """
        natural = font.getlength(string)
        factor = min(1.0, max_width / natural)
        layer = Image.new("RGBA", (W, font.size + 24), (0, 0, 0, 0))
        layer_draw = ImageDraw.Draw(layer)
        cursor = 0.0
        for char in string:
            layer_draw.text((cursor, 4), char, font=font,
                            fill=fill + (255,))
            cursor += font.getlength(char) * factor
        bbox = layer.getbbox()
        if bbox is None:
            return factor
        ink_w = bbox[2] - bbox[0]
        x = MARGIN + (CONTENT_W - ink_w) / 2 - bbox[0]
        self.img.paste(layer, (round(x), y), layer)
        self.boxes.append((int(x + bbox[0]), int(y + bbox[1]),
                           int(x + bbox[2]), int(y + bbox[3]),
                           string[:48]))
        return factor

    def paste_image(self, path, box):
        """Center-crop the illustration into box (x0, y0, x1, y1)."""
        if not os.path.exists(path):
            fail("illustration missing: %s" % path)
        x0, y0, x1, y1 = box
        target_w, target_h = x1 - x0, y1 - y0
        photo = Image.open(path).convert("RGB")
        pw, ph = photo.size
        scale = max(target_w / pw, target_h / ph)
        resized = photo.resize((max(1, round(pw * scale)),
                                max(1, round(ph * scale))),
                               Image.LANCZOS)
        left = (resized.size[0] - target_w) // 2
        top = (resized.size[1] - target_h) // 2
        cropped = resized.crop((left, top, left + target_w, top + target_h))
        self.img.paste(cropped, (x0, y0))
        self.img_boxes.append((x0, y0, x1, y1, os.path.basename(path)))
        self.draw.rectangle([x0, y0, x1 - 1, y1 - 1], outline=INK, width=1)

    def kicker(self, story, y, x, width, short=False):
        if short:
            # Short region: only the part before "/", so a long region
            # such as "Middle East/Central Asia" never wraps the kicker
            # to a second line in a narrow card column.
            region = story["region"].split("/")[0].upper()
            line = "%d - %s" % (story["_num"], region)
        else:
            line = "%d - %s - %s" % (story["_num"],
                                     story["region"].upper(),
                                     story["event_location"].upper())
        lines = wrap(self.fonts["kick"], line, width)
        for part in lines:
            self.text((x, y), part, self.fonts["kick"], fill=RED)
            y += 20
        return y

    # -- layout ----------------------------------------------------------
    def tier2_card_height(self, mode):
        """Natural card height for the tier-2 mode, measured from the
        labels. This is also the minimum: a card never shrinks below the
        text it must hold (the solver fails loudly instead)."""
        if mode == "wide":
            # Fixed geometry: 300px image, 652px text column.
            story = self.tier2[0]
            kick = wrap(self.fonts["kick"],
                        "%d - %s - %s" % (story["_num"],
                                          story["region"].upper(),
                                          story["event_location"].upper()),
                        652)
            label = wrap(self.fonts["card_wide"], story["label"], 652)
            deck = wrap(self.fonts["deck"], story["first_reported"], 652)
            if len(label) > 3:
                fail("tier-2 label needs %d lines at 26px; shorten the "
                     "label in news.json" % len(label))
            return 6 + len(kick) * 20 + len(label) * 32 + 6 + \
                min(len(deck), 3) * 22 + 6
        if mode == "2col":
            # 478px card, 150px thumb, 316px text column.
            max_lines = 1
            kick_lines = 1
            for story in self.tier2:
                lines = wrap(self.fonts["card"], story["label"], 316)
                max_lines = max(max_lines, len(lines))
                kick = wrap(self.fonts["kick"],
                            "%d - %s" % (story["_num"],
                                         story["region"].split("/")[0].upper()),
                            316)
                kick_lines = max(kick_lines, len(kick))
            if max_lines > 4:
                fail("tier-2 label needs %d lines at 24px in 2col mode; "
                     "shorten the label in news.json" % max_lines)
            return max(150, 6 + kick_lines * 20 + max_lines * 28 + 6)
        if mode == "3col":
            strip, col_w = 40, 314
        else:  # 4col
            strip, col_w = 36, 232
        max_lines = 1
        kick_lines = 1
        for story in self.tier2:
            lines = wrap(self.fonts["card"], story["label"], col_w)
            max_lines = max(max_lines, len(lines))
            kick = wrap(self.fonts["kick"],
                        "%d - %s" % (story["_num"],
                                     story["region"].split("/")[0].upper()),
                        col_w)
            kick_lines = max(kick_lines, len(kick))
        if max_lines > 4:
            fail("tier-2 label needs %d lines at 24px in %s mode; shorten "
                 "the label in news.json" % (max_lines, mode))
        return strip + 6 + kick_lines * 20 + max_lines * 28 + 6

    def solve(self):
        """Allocate the 796px content zone across lead / tier2 / tier3.

        The index is numbered sequentially down each column: the left
        column holds the first ceil(n/2) stories in display order, the
        right column the rest. Index rows are set in 18px (line height
        22px); a long label may wrap to two lines and its row grows.
        The lead is capped at 240px, below the 250px deck threshold, so
        the lead stays headline-only (the deck would need ~308px).
        """
        n2 = len(self.tier2)
        if n2 == 0:
            mode, rows, card_h = None, 0, 0
        elif n2 == 1:
            mode, rows, card_h = "wide", 1, self.tier2_card_height("wide")
        elif n2 == 2:
            mode, rows, card_h = "2col", 1, self.tier2_card_height("2col")
        elif n2 <= 6:
            mode, rows = "3col", (n2 + 2) // 3
            card_h = self.tier2_card_height("3col")
        else:
            mode, rows = "4col", (n2 + 3) // 4
            card_h = self.tier2_card_height("4col")
        t3_rows = (len(self.tier3) + 1) // 2
        self.t3_left = (len(self.tier3) + 1) // 2
        # Tier-3 row heights follow the measured lines at 18px (22px line
        # height); each row is at least one line.
        self.t3_row_heights = []
        col_w = (CONTENT_W - 24) // 2
        for row in range(t3_rows):
            need = 1
            for col in range(2):
                index = row + col * self.t3_left
                if index >= len(self.tier3):
                    continue
                story = self.tier3[index]
                line = "%d. %s" % (story["_num"], story["label"])
                need = max(need, len(wrap(self.fonts["idx"], line, col_w)))
            self.t3_row_heights.append(need * 22)
        t3_natural = sum(self.t3_row_heights)
        t3_min = t3_natural
        blocks = [
            {"key": "lead", "h": 240, "min": 180, "max": 240},
        ]
        if n2:
            blocks.append({"key": "tier2", "h": rows * card_h,
                           "min": rows * card_h,
                           "max": rows * (card_h + 20)})
        if self.tier3:
            blocks.append({"key": "tier3", "h": t3_natural,
                           "min": t3_min,
                           "max": max(t3_natural, t3_rows * 30)})
        avail = CONTENT_H - GAP * (len(blocks) - 1)
        total = sum(b["h"] for b in blocks)
        if total <= avail:
            slack = avail - total
            for key in ("lead", "tier2", "tier3"):
                if slack <= 0:
                    break
                block = next((b for b in blocks if b["key"] == key), None)
                if block is None:
                    continue
                grow = min(slack, block["max"] - block["h"])
                block["h"] += grow
                slack -= grow
        else:
            over = total - avail
            for key in ("lead", "tier2", "tier3"):
                if over <= 0:
                    break
                block = next((b for b in blocks if b["key"] == key), None)
                if block is None:
                    continue
                cut = min(over, block["h"] - block["min"])
                block["h"] -= cut
                over -= cut
            if over > 0:
                fail("layout overflow by %dpx with %d stories; trim the "
                     "lowest-confidence index rows first"
                     % (over, len(self.ordered)))
        rects = {}
        y = CONTENT_TOP
        for block in blocks:
            rects[block["key"]] = (MARGIN, y, W - MARGIN, y + block["h"])
            y += block["h"] + GAP
        self.mode = mode
        self.card_h = card_h if n2 else 0
        self.t3_rows = t3_rows
        if n2:
            # The tier-2 block may have grown; the extra height goes to
            # the image strips (and to the square thumb in 2col mode).
            self.card_h_final = ((rects["tier2"][3] - rects["tier2"][1])
                                 // rows)
        if self.tier3:
            # Spread any extra tier-3 height over the rows, on top of
            # their measured minimums, so no row shrinks below its text.
            block_h = rects["tier3"][3] - rects["tier3"][1]
            extra = block_h - t3_natural
            add = extra // t3_rows
            rem = extra % t3_rows
            self.t3_row_heights_final = [
                h + add + (1 if i < rem else 0)
                for i, h in enumerate(self.t3_row_heights)]
        return rects

    # -- blocks ----------------------------------------------------------
    def draw_masthead(self, data):
        masthead = data.get("masthead", "FRIDAY 4 DECEMBER 2026")
        self.tracked_text(14, masthead, self.fonts["mast"], CONTENT_W)
        self.draw.rectangle([MARGIN, 96, W - MARGIN, 98], fill=INK)
        self.draw.rectangle([MARGIN, 101, W - MARGIN, 101], fill=INK)
        # Regions count by broad area (the part before any "/"), so
        # "Europe/Russia" and "Europe" are one region, not two.
        regions = sorted({s["region"].split("/")[0] for s in self.ordered})
        strip = ("FRIDAY EDITION - %d %s FROM %d %s"
                 % (len(self.ordered),
                    "STORY" if len(self.ordered) == 1 else "STORIES",
                    len(regions),
                    "REGION" if len(regions) == 1 else "REGIONS"))
        if self.fonts["foot_bold"].getlength(strip) > CONTENT_W:
            strip = ("FRIDAY EDITION - %d STORIES" % len(self.ordered))
        self.text_centered(106, strip, self.fonts["foot_bold"])

    def draw_lead(self, rect):
        x0, y0, x1, y1 = rect
        height = y1 - y0
        img_w = min(470, round(height * 1.5))
        img_box = (x0, y0, x0 + img_w, y0 + height)
        self.paste_image(os.path.join(REPO, self.lead["image"]), img_box)
        tx = x0 + img_w + 16
        tw = x1 - tx
        y = y0 + 4
        y = self.kicker(self.lead, y, tx, tw)
        font = self.fonts["lead"] if height >= 240 else self.fonts["lead_small"]
        lines = wrap(font, self.lead["label"], tw)
        if len(lines) > 3 and font == self.fonts["lead"]:
            font = self.fonts["lead_small"]
            lines = wrap(font, self.lead["label"], tw)
        if len(lines) > 3:
            fail("lead label needs %d lines even at 42px; shorten the "
                 "label in news.json" % len(lines))
        line_h = font.size + 8
        for line in lines:
            self.text((tx, y), line, font)
            y += line_h
        # The deck (first_reported) is drawn only when the lead block is
        # tall enough for it whole; a short lead shows headline only
        # rather than a deck cut mid-sentence.
        if height < 250:
            return
        y += 6
        deck_lines = wrap(self.fonts["deck"], self.lead["first_reported"], tw)
        for line in deck_lines:
            if y + 22 > y1:
                fail("lead deck does not fit the lead block; shorten "
                     "first_reported in news.json")
            self.text((tx, y), line, self.fonts["deck"], fill=DECK)
            y += 22

    def draw_tier2(self, rect):
        x0, y0, x1, y1 = rect
        if self.mode == "wide":
            story = self.tier2[0]
            img_w = 300  # fixed: the measured card height assumes this
            self.paste_image(os.path.join(REPO, story["image"]),
                             (x0, y0, x0 + img_w, y1))
            tx = x0 + img_w + 16
            tw = x1 - tx
            y = y0 + 6
            y = self.kicker(story, y, tx, tw)
            lines = wrap(self.fonts["card_wide"], story["label"], tw)
            for line in lines:
                self.text((tx, y), line, self.fonts["card_wide"])
                y += 32
            y += 6
            for line in wrap(self.fonts["deck"],
                             story["first_reported"], tw):
                if y + 22 > y1:
                    fail("tier-2 deck does not fit the wide card; shorten "
                         "first_reported in news.json")
                self.text((tx, y), line, self.fonts["deck"], fill=DECK)
                y += 22
            return
        cols = {"2col": 2, "3col": 3, "4col": 4}[self.mode]
        gap = 12 if cols == 2 else 13
        card_w = (CONTENT_W - gap * (cols - 1)) // cols
        card_h = self.card_h_final
        for index, story in enumerate(self.tier2):
            row, col = divmod(index, cols)
            cx = x0 + col * (card_w + gap)
            cy = y0 + row * card_h
            if cols == 2:
                thumb = card_h
                self.paste_image(os.path.join(REPO, story["image"]),
                                 (cx, cy, cx + thumb, cy + thumb))
                tx = cx + thumb + 12
                tw = (cx + card_w) - tx
                ty = cy + 6
                ty = self.kicker(story, ty, tx, tw, short=True)
                for line in wrap(self.fonts["card"], story["label"], tw):
                    self.text((tx, ty), line, self.fonts["card"])
                    ty += 28
            else:
                # The strip grows with the card: extra block height goes
                # to the image, so a taller card shows a taller strip.
                strip = (40 if cols == 3 else 36) + (card_h - self.card_h)
                self.paste_image(os.path.join(REPO, story["image"]),
                                 (cx, cy, cx + card_w, cy + strip))
                ty = cy + strip + 6
                ty = self.kicker(story, ty, cx, card_w, short=True)
                for line in wrap(self.fonts["card"], story["label"],
                                 card_w):
                    self.text((cx, ty), line, self.fonts["card"])
                    ty += 28

    def draw_tier3(self, rect):
        x0, y0, x1, y1 = rect
        col_w = (CONTENT_W - 24) // 2
        y = y0
        # Numbered sequentially down each column: the left column holds
        # the first t3_left stories, the right column the rest, each in
        # display order. Row heights are the solver's final heights.
        for row, row_h in enumerate(self.t3_row_heights_final):
            for col in range(2):
                index = row + col * self.t3_left
                if index >= len(self.tier3):
                    continue
                story = self.tier3[index]
                cx = x0 + col * (col_w + 24)
                line = "%d. %s" % (story["_num"], story["label"])
                parts = wrap(self.fonts["idx"], line, col_w)
                # Centre a short entry in a tall row so the two columns
                # stay visually aligned when a row wraps to two lines.
                cy = y + (row_h - len(parts) * 22) // 2
                for part in parts:
                    self.text((cx, cy), part, self.fonts["idx"])
                    cy += 22
            y += row_h

    def draw_footer(self):
        y = FOOTER_START
        self.draw.rectangle([MARGIN, y, W - MARGIN, y], fill=INK)
        self.text((MARGIN, y + 8), "FRIDAY 4 DECEMBER 2026",
                  self.fonts["foot_bold"])
        right = "THE WORLD IN ONE PAGE"
        rw = self.fonts["foot"].getlength(right)
        self.text((W - MARGIN - rw, y + 8), right, self.fonts["foot"])
        # UTC timeline strip: window 03 Dec 10:00Z to 05 Dec 12:00Z (50h).
        line_y = y + 30
        span = (WINDOW_END - WINDOW_START).total_seconds()
        self.draw.rectangle([MARGIN, line_y - 1, W - MARGIN, line_y + 1],
                            fill=GREY)
        day4_start = (datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)
                      - WINDOW_START).total_seconds() / span
        day4_end = (datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)
                    - WINDOW_START).total_seconds() / span
        self.draw.rectangle(
            [MARGIN + day4_start * CONTENT_W, line_y - 5,
             MARGIN + day4_end * CONTENT_W, line_y + 5], fill=LIGHT_GREY)
        self.draw.line([MARGIN, line_y, W - MARGIN, line_y], fill=INK,
                       width=1)
        for hours in range(0, 51, 6):
            moment = WINDOW_START.timestamp() + hours * 3600
            # ticks every 6h from 10:00 Dec 3; labels only on four ticks
            frac = hours * 3600 / span
            tx = MARGIN + frac * CONTENT_W
            self.draw.line([tx, line_y - 4, tx, line_y + 4], fill=INK,
                           width=1)
        for label, frac in (("3 DEC 10:00Z", 0.0),
                            ("4 DEC 00:00Z", 14 / 50),
                            ("4 DEC 12:00Z", 26 / 50),
                            ("5 DEC 12:00Z", 1.0)):
            lw = self.fonts["foot"].getlength(label)
            lx = MARGIN + frac * CONTENT_W - lw / 2
            lx = max(MARGIN, min(W - MARGIN - lw, lx))
            self.text((lx, line_y + 7), label, self.fonts["foot"],
                      fill=GREY)
        for story in self.ordered:
            utc_dt = parse_iso(story["event_utc_datetime"],
                               "event_utc_datetime", story["id"])
            frac = (utc_dt - WINDOW_START).total_seconds() / span
            px = MARGIN + frac * CONTENT_W
            self.draw.ellipse([px - 4, line_y - 4, px + 4, line_y + 4],
                              fill=RED, outline=PAPER, width=1)
        flagged = sum(1 for r in self._results if r["tier"] == "FLAG")
        # The footer says "reported on", not "verified": several stories
        # are 4 Dec announcements about earlier events (Sarov, Japan,
        # Papua, Hormuz), so "verified / local date confirmed" overstates
        # what the date line means (third checker pass, 5 Dec).
        check = ("DATE CHECK: %d %s reported on Friday 4 December 2026, "
                 "local time at each event location."
                 % (len(self.ordered),
                    "story" if len(self.ordered) == 1 else "stories"))
        if flagged:
            check += " %d needs human check." % flagged
        if self.fonts["foot"].getlength(check) > CONTENT_W:
            check = ("DATE CHECK: %d stories, Friday 4 December 2026."
                     % len(self.ordered))
            if flagged:
                check += " %d need human check." % flagged
        self.text((MARGIN, y + 62), check, self.fonts["foot"])

    # -- checks ----------------------------------------------------------
    def check_collisions(self):
        for i, box in enumerate(self.boxes):
            x0, y0, x1, y1, what = box
            if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
                fail("text clipped or outside canvas: %r at %s"
                     % (what, (x0, y0, x1, y1)))
            for other in self.boxes[i + 1:]:
                a0, b0, a1, b1, other_what = other
                if x0 < a1 and a0 < x1 and y0 < b1 and b0 < y1:
                    fail("text boxes overlap: %r vs %r" % (what, other_what))
        for box in self.boxes:
            x0, y0, x1, y1, what = box
            for img in self.img_boxes:
                ix0, iy0, ix1, iy1, name = img
                if x0 < ix1 and ix0 < x1 and y0 < iy1 and iy0 < y1:
                    fail("text %r overlaps image %s" % (what, name))

    def save(self):
        self.check_collisions()
        for colors in (256, 192, 128, 96, 64):
            quant = self.img.quantize(colors=colors,
                                      method=Image.MEDIANCUT)
            quant.save(ENTRY_PATH, optimize=True)
            size = os.path.getsize(ENTRY_PATH)
            if size <= MAX_BYTES:
                break
        else:
            fail("entry.png still %d bytes at 64 colours, over the %d "
                 "byte gate" % (size, MAX_BYTES))
        check = Image.open(ENTRY_PATH)
        if check.size != (W, H):
            fail("entry.png is %s, expected 1024x1024" % (check.size,))
        return size, colors


def main():
    # Zone-database gate: refuse to guess offsets if tz data is missing.
    try:
        ny = ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        fail("zoneinfo database unavailable: ZoneInfo('America/New_York') "
             "failed; refusing to fall back to a fixed offset")
    offset = ny.utcoffset(datetime(2026, 12, 4, 12, 0))
    if offset is None or offset.total_seconds() != -5 * 3600:
        fail("zoneinfo sanity check failed: America/New_York offset in "
             "December is not -05:00")
    with open(NEWS_PATH, encoding="utf-8") as handle:
        data = json.load(handle)
    stories, results, notes = validate_stories(data)
    lead, tier2, tier3, ordered = order_stories(stories)
    composer = Composer(lead, tier2, tier3, ordered)
    composer._results = results
    rects = composer.solve()
    composer.draw_masthead(data)
    composer.draw_lead(rects["lead"])
    if tier2:
        composer.draw_tier2(rects["tier2"])
    if tier3:
        composer.draw_tier3(rects["tier3"])
    composer.draw_footer()
    size, colors = composer.save()

    flagged = [r for r in results if r["tier"] == "FLAG"]
    clear = [r for r in results if r["tier"] == "CLEAR"]
    with open(LOG_PATH, "w", encoding="utf-8") as log:
        log.write("NEWS-IMAGE-20261204 VALIDATION LOG\n")
        log.write("Edition date: 2026-12-04 (local date at event location "
                  "decides)\n")
        log.write("UTC window: %s to %s\n"
                  % (WINDOW_START.isoformat(), WINDOW_END.isoformat()))
        log.write("Stories checked: %d\n" % len(results))
        log.write("CLEAR: %d | FLAGGED (needs_human_check): %d | OUT: 0\n"
                  % (len(clear), len(flagged)))
        log.write("\nFLAGGED STORIES (needs_human_check):\n")
        if flagged:
            for item in flagged:
                log.write("- %s: %s\n" % (item["id"], item["reason"]))
        else:
            log.write("(none)\n")
        log.write("\nPER STORY:\n")
        for item in results:
            log.write("[%s] %s - %s\n"
                      % (item["tier"], item["id"], item["reason"]))
        for note in notes:
            log.write("NOTE: %s\n" % note)
        log.write("OUTPUT: entry.png 1024x1024, %d bytes, %d-colour "
                  "palette\n" % (size, colors))

    print("=== BUILD REPORT: news-image-20261204 ===")
    print("FLAGGED STORIES (needs_human_check):")
    if flagged:
        for item in flagged:
            print("- %s: %s" % (item["id"], item["reason"]))
    else:
        print("(none)")
    print("--- validation ---")
    for item in results:
        print("[%s] %s - %s" % (item["tier"], item["id"], item["reason"]))
    for note in notes:
        print("NOTE: " + note)
    print("--- layout ---")
    print("stories: %d (lead 1, tier2 %d, tier3 %d); tier-2 mode: %s"
          % (len(ordered), len(tier2), len(tier3), composer.mode))
    for key, rect in rects.items():
        print("block %-6s y %d..%d height %d"
              % (key, rect[1], rect[3], rect[3] - rect[1]))
    print("--- output ---")
    print("entry.png: 1024x1024, %d bytes (gate 1048576), %d-colour "
          "palette" % (size, colors))
    print("validation.log written to %s" % LOG_PATH)


if __name__ == "__main__":
    main()
