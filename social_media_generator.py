#!/usr/bin/env python3
"""
Social Media Caption & Content Calendar Generator
Part of AI-Business-Automation (MIT License)

Zero dependencies (standard library only). Works in two modes:
  * AI mode      - set ANTHROPIC_API_KEY and captions are written by Claude.
  * Offline mode - no key needed; built-in templates are used (also used
                   automatically if the API call fails, or with --offline).

Examples:
  python social_media_generator.py caption --topic "new eco-friendly water bottle" \
      --platform instagram --tone playful --count 3

  python social_media_generator.py calendar --topic "handmade candle shop" \
      --days 7 --platforms instagram linkedin x --output calendar.csv
"""
import argparse
import csv
import json
import os
import random
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

PLATFORMS = {
    "instagram": {"limit": 2200, "hashtags": 5},
    "linkedin": {"limit": 3000, "hashtags": 3},
    "x": {"limit": 280, "hashtags": 2},
    "facebook": {"limit": 1000, "hashtags": 2},
    "tiktok": {"limit": 300, "hashtags": 4},
}

THEMES = [
    "Educational tip",
    "Behind the scenes",
    "Product spotlight",
    "Engagement question",
    "Customer story",
    "Quick win / how-to",
    "Announcement",
]

TEMPLATES = {
    "Educational tip": [
        "Did you know? Here's one thing most people get wrong about {topic}. Save this for later! {cta}",
        "3 quick tips to get more out of {topic} (your {audience} will thank you). {cta}",
    ],
    "Behind the scenes": [
        "A peek behind the curtain: how we work on {topic} every day. {cta}",
        "Ever wondered what goes into {topic}? Here's a look at our process. {cta}",
    ],
    "Product spotlight": [
        "Meet the star of the week: {topic}. Built with {audience} in mind. {cta}",
        "Why {topic} is worth a closer look. {cta}",
    ],
    "Engagement question": [
        "Quick question for our {audience}: what's your biggest challenge with {topic}? Tell us below! {cta}",
        "This or that? Share your take on {topic} in the comments. {cta}",
    ],
    "Customer story": [
        "Real results, real people: how {topic} made a difference for one of our {audience}. {cta}",
        "We love hearing how {topic} helps. Here's a story that made our week. {cta}",
    ],
    "Quick win / how-to": [
        "Try this 2-minute trick with {topic} today. {cta}",
        "Your quick how-to for {topic}, step by step. {cta}",
    ],
    "Announcement": [
        "Big news! Something new is coming for {topic}. Stay tuned. {cta}",
        "We have an update on {topic} and we can't wait to share it. {cta}",
    ],
}

CTAS = ["Follow for more.", "Share with a friend.", "Drop a comment below.",
        "Tap the link in our bio.", "Tell us what you think."]

TONE_OPENERS = {
    "professional": "",
    "friendly": "Hey there! ",
    "playful": "Okay, hear us out. ",
    "bold": "Let's be real. ",
    "inspirational": "Start where you are. ",
}


# ---------------------------------------------------------------- AI helpers
def call_ai(prompt, system="You are an expert social media copywriter."):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    body = json.dumps({
        "model": DEFAULT_MODEL,
        "max_tokens": 2000,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "content-type": "application/json",
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    return "".join(b.get("text", "") for b in data.get("content", []))


def parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    return json.loads(text)


# ------------------------------------------------------------ offline helpers
def hashtags_for(topic, n):
    words = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in topic.split()]
    tags = ["#" + w for w in words if len(w) > 3][:n]
    return tags


def fit(text, platform):
    limit = PLATFORMS[platform]["limit"]
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def offline_caption(topic, platform, tone, audience, theme=None):
    theme = theme or random.choice(THEMES)
    template = random.choice(TEMPLATES[theme])
    body = TONE_OPENERS.get(tone, "") + template.format(
        topic=topic, audience=audience, cta=random.choice(CTAS))
    tags = " ".join(hashtags_for(topic, PLATFORMS[platform]["hashtags"]))
    return fit(f"{body}\n\n{tags}".strip(), platform)


# ------------------------------------------------------------------- commands
def cmd_caption(args):
    info = PLATFORMS[args.platform]
    captions = None
    if not args.offline:
        prompt = (
            f"Write {args.count} distinct {args.platform} captions about: {args.topic}.\n"
            f"Tone: {args.tone}. Audience: {args.audience}.\n"
            f"Each must be under {info['limit']} characters, include a call to action "
            f"and at most {info['hashtags']} relevant hashtags.\n"
            "Return ONLY a JSON array of strings."
        )
        try:
            captions = [fit(c, args.platform) for c in parse_json(call_ai(prompt))][: args.count]
        except Exception as exc:  # noqa: BLE001 - fall back to templates
            print(f"[info] AI unavailable ({exc}); using offline templates.\n", file=sys.stderr)
    if not captions:
        captions = [offline_caption(args.topic, args.platform, args.tone, args.audience)
                    for _ in range(args.count)]
    for i, text in enumerate(captions, 1):
        print(f"--- Caption {i} ({args.platform}, {len(text)} chars) ---\n{text}\n")


def build_calendar(args):
    start = datetime.strptime(args.start, "%Y-%m-%d").date() if args.start else date.today()
    rows = None
    if not args.offline:
        prompt = (
            f"Create a {args.days}-day social media content calendar about: {args.topic}.\n"
            f"Platforms: {', '.join(args.platforms)}. Tone: {args.tone}. Audience: {args.audience}.\n"
            "Post once per day on one platform (rotate platforms, vary themes).\n"
            "Return ONLY a JSON array of objects with keys: "
            "day (int starting at 1), platform, theme, caption."
        )
        try:
            items = parse_json(call_ai(prompt))
            rows = []
            for item in items[: args.days]:
                plat = item.get("platform", args.platforms[0]).lower()
                plat = plat if plat in PLATFORMS else args.platforms[0]
                d = start + timedelta(days=int(item.get("day", len(rows) + 1)) - 1)
                rows.append({"date": d.isoformat(), "platform": plat,
                             "theme": item.get("theme", ""),
                             "caption": fit(item.get("caption", ""), plat)})
        except Exception as exc:  # noqa: BLE001
            print(f"[info] AI unavailable ({exc}); using offline templates.\n", file=sys.stderr)
            rows = None
    if not rows:
        rows = []
        for i in range(args.days):
            plat = args.platforms[i % len(args.platforms)]
            theme = THEMES[i % len(THEMES)]
            rows.append({
                "date": (start + timedelta(days=i)).isoformat(),
                "platform": plat,
                "theme": theme,
                "caption": offline_caption(args.topic, plat, args.tone, args.audience, theme),
            })
    return rows


def cmd_calendar(args):
    rows = build_calendar(args)
    if args.output and args.output.endswith(".csv"):
        with open(args.output, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["date", "platform", "theme", "caption"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"Saved {len(rows)} posts to {args.output}")
        return
    lines = [f"# Content calendar: {args.topic}\n"]
    for r in rows:
        lines.append(f"## {r['date']} · {r['platform']} · {r['theme']}\n\n{r['caption']}\n")
    output = "\n".join(lines)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"Saved {len(rows)} posts to {args.output}")
    else:
        print(output)


# ------------------------------------------------------------------------ CLI
def build_parser():
    parser = argparse.ArgumentParser(
        description="Generate social media captions and content calendars.")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--topic", required=True, help="What the content is about")
        p.add_argument("--tone", default="friendly", choices=list(TONE_OPENERS))
        p.add_argument("--audience", default="followers", help="Who you're talking to")
        p.add_argument("--offline", action="store_true", help="Skip AI, use templates")

    c = sub.add_parser("caption", help="Generate captions for one platform")
    common(c)
    c.add_argument("--platform", default="instagram", choices=list(PLATFORMS))
    c.add_argument("--count", type=int, default=3, help="Number of captions")
    c.set_defaults(func=cmd_caption)

    k = sub.add_parser("calendar", help="Generate a multi-day content calendar")
    common(k)
    k.add_argument("--days", type=int, default=7)
    k.add_argument("--platforms", nargs="+", default=["instagram"], choices=list(PLATFORMS))
    k.add_argument("--start", help="Start date, YYYY-MM-DD (default: today)")
    k.add_argument("--output", help="Save to .csv or .md file instead of printing")
    k.set_defaults(func=cmd_calendar)
    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
