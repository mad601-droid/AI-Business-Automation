#!/usr/bin/env python3
"""
Marketing Campaign Planner
Part of AI-Business-Automation (MIT License)

Turns a goal and a budget into a campaign plan: channel budget split, weekly
timeline with spend pacing, KPIs, message angles, content ideas and risks.
Zero dependencies (standard library only).

Modes:
  * Offline - rule-based planning (default when no API key is set, or --offline).
  * AI      - set ANTHROPIC_API_KEY and Claude writes the positioning, message
              angles, content ideas and risks. The budget maths stays rule-based.

The channel weights are sensible starting points, not benchmarks: review them
against your own results and move budget to what actually works.

Examples:
  python marketing_campaign_planner.py --business "Handmade candle shop" \
      --goal sales --budget 50000 --weeks 4 --audience "gift shoppers in India"

  python marketing_campaign_planner.py --business "B2B invoicing app" --goal leads \
      --budget 200000 --weeks 8 --channels google_ads linkedin email \
      --target 150 --target-unit "qualified leads" --output plan.md
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

CHANNELS = {
    "google_ads": ("Google Search Ads", "Capture people already searching"),
    "meta_ads": ("Meta Ads (Instagram + Facebook)", "Visual reach and retargeting"),
    "youtube": ("YouTube / short video", "Build awareness with video"),
    "linkedin": ("LinkedIn", "B2B reach and lead generation"),
    "influencer": ("Influencer partnerships", "Borrowed trust and reach"),
    "email": ("Email marketing", "Nurture and convert existing contacts"),
    "whatsapp": ("WhatsApp broadcasts", "Direct, high-attention messaging"),
    "content_seo": ("Content & SEO", "Compounding organic traffic"),
}

# Starting-point weights per goal (relative, normalised later).
GOAL_WEIGHTS = {
    "awareness": {"meta_ads": 30, "youtube": 25, "influencer": 25, "content_seo": 10, "google_ads": 10},
    "leads": {"google_ads": 30, "linkedin": 20, "meta_ads": 20, "content_seo": 15, "email": 15},
    "sales": {"google_ads": 30, "meta_ads": 30, "influencer": 15, "email": 15, "whatsapp": 10},
    "retention": {"email": 40, "whatsapp": 30, "meta_ads": 20, "content_seo": 10},
    "launch": {"meta_ads": 25, "influencer": 25, "google_ads": 15, "youtube": 15, "email": 10, "whatsapp": 10},
}

GOAL_KPIS = {
    "awareness": [("Reach / impressions", "Platform analytics"),
                  ("Video views and watch time", "YouTube / Meta analytics"),
                  ("Branded search volume", "Google Search Console / Trends"),
                  ("Follower growth", "Platform analytics")],
    "leads": [("Leads captured", "Forms / CRM"),
              ("Cost per lead", "Ad spend ÷ leads"),
              ("Lead-to-qualified rate", "CRM"),
              ("Landing page conversion rate", "Analytics")],
    "sales": [("Orders / purchases", "Store or payment dashboard"),
              ("Cost per acquisition (CPA)", "Ad spend ÷ orders"),
              ("Return on ad spend (ROAS)", "Revenue ÷ ad spend"),
              ("Conversion rate", "Analytics")],
    "retention": [("Repeat purchase rate", "Store dashboard"),
                  ("Email open and click rate", "Email tool"),
                  ("Churn / unsubscribe rate", "Email / CRM"),
                  ("Customer lifetime value", "Store dashboard")],
    "launch": [("Waitlist / sign-ups before launch", "Forms / CRM"),
               ("Launch-week orders or sign-ups", "Store or app dashboard"),
               ("Cost per acquisition (CPA)", "Ad spend ÷ conversions"),
               ("Press / creator mentions", "Manual tracking")],
}

CONTENT_IDEAS = {
    "google_ads": "Search ads on high-intent keywords, each pointing to a focused landing page.",
    "meta_ads": "Short video and carousel ads, plus retargeting for site visitors.",
    "youtube": "A 30-60 second explainer or demo, cut into vertical shorts.",
    "linkedin": "Thought-leadership posts plus a lead-gen offer such as a guide or checklist.",
    "influencer": "Send the product or demo to a few niche creators for honest reviews.",
    "email": "A 3-email sequence: introduce, show proof, make the offer with a deadline.",
    "whatsapp": "Opt-in broadcast with a short message, one image and a single clear link.",
    "content_seo": "Two helpful articles that answer the questions your audience searches for.",
}


# ------------------------------------------------------------------- AI call
def call_ai(prompt):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    body = json.dumps({
        "model": DEFAULT_MODEL,
        "max_tokens": 1500,
        "system": "You are a senior marketing strategist. Be specific and practical. "
                  "Do not invent statistics or benchmarks.",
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


# ------------------------------------------------------------- budget maths
def money(amount, cur):
    return f"{cur}{amount:,.0f}"


def allocate(budget, goal, channels, reserve_pct):
    """Split the budget across channels; returns (rows, reserve)."""
    base = GOAL_WEIGHTS[goal]
    chosen = channels or list(base)
    fallback = sum(base.values()) / len(base)
    weights = {c: base.get(c, fallback) for c in chosen}
    total_w = sum(weights.values())

    reserve = round(budget * reserve_pct / 100)
    spendable = budget - reserve
    rows = [{"channel": c, "name": CHANNELS[c][0], "role": CHANNELS[c][1],
             "share": weights[c] / total_w,
             "amount": round(spendable * weights[c] / total_w)} for c in chosen]
    rows.sort(key=lambda r: r["amount"], reverse=True)
    rows[0]["amount"] += spendable - sum(r["amount"] for r in rows)  # fix rounding
    return rows, reserve


def phases_for(weeks):
    """Return [(name, weeks_in_phase, share_of_spend, focus)]."""
    test = ("Prepare & test", "Set up tracking, test 2-3 creatives per channel, small budgets")
    main = ("Launch & scale", "Push budget to the best-performing channels and creatives")
    close = ("Optimise & close", "Cut losers, retarget warm audiences, run the final offer push")
    if weeks == 1:
        return [("Launch & optimise", 1, 1.0, "Launch, check results daily, shift spend to winners")]
    if weeks == 2:
        return [(test[0], 1, 0.35, test[1]), (main[0], 1, 0.65, main[1])]
    n_test = max(1, round(weeks * 0.2))
    n_close = max(1, round(weeks * 0.2))
    n_main = weeks - n_test - n_close
    shares = (0.20, 0.55, 0.25)
    return [(test[0], n_test, shares[0], test[1]),
            (main[0], n_main, shares[1], main[1]),
            (close[0], n_close, shares[2], close[1])]


def timeline(start, weeks, spendable):
    rows, week = [], 1
    for name, n, share, focus in phases_for(weeks):
        for _ in range(n):
            s = start + timedelta(days=7 * (week - 1))
            rows.append({"week": week, "start": s.isoformat(),
                         "end": (s + timedelta(days=6)).isoformat(),
                         "phase": name, "focus": focus,
                         "spend": round(spendable * share / n)})
            week += 1
    rows[-1]["spend"] += spendable - sum(r["spend"] for r in rows)  # fix rounding
    return rows


# ---------------------------------------------------------- offline writer
def offline_copy(a, channels):
    usp = a.usp or "it solves a real problem simply and reliably"
    return {
        "positioning": f"For {a.audience}, {a.business} stands out because {usp}.",
        "message_angles": [
            f"Problem / solution: show the pain {a.audience} feel today and how {a.business} removes it.",
            "Social proof: reviews, testimonials and real results from early customers.",
            "Offer and urgency: a clear, time-limited reason to act this week.",
        ],
        "content_ideas": [{"channel": CHANNELS[c][0], "idea": CONTENT_IDEAS[c]} for c in channels[:6]],
        "risks": [
            "Tracking not ready at launch: set up UTM links and conversion tracking first.",
            "Creative fatigue: refresh ads and subject lines around the halfway point.",
            "Spreading budget too thin: if results lag, drop the lowest-share channel "
            "and move its budget to the best performer.",
        ],
    }


def ai_copy(a, channels):
    names = ", ".join(CHANNELS[c][0] for c in channels)
    prompt = (
        f"Business: {a.business}\nGoal: {a.goal}\nAudience: {a.audience}\n"
        f"Unique selling point: {a.usp or 'not provided'}\nChannels: {names}\n"
        f"Duration: {a.weeks} weeks\n\n"
        "Write the strategy copy for a marketing campaign plan. Return ONLY a JSON "
        "object with keys: positioning (one sentence), message_angles (array of 3 "
        "strings), content_ideas (array of objects with keys channel and idea, one "
        "per channel), risks (array of 3 specific strings)."
    )
    return parse_json(call_ai(prompt))


def build_plan(a):
    start = datetime.strptime(a.start, "%Y-%m-%d").date() if a.start else date.today()
    alloc, reserve = allocate(a.budget, a.goal, a.channels, a.reserve)
    channels = [r["channel"] for r in alloc]
    spendable = a.budget - reserve

    copy = offline_copy(a, channels)
    if not a.offline:
        try:
            ai = ai_copy(a, channels)
            copy = {k: ai.get(k) or copy[k] for k in copy}
        except Exception as exc:  # noqa: BLE001 - fall back to templates
            print(f"[info] AI unavailable ({exc}); using offline templates.", file=sys.stderr)
    if len(channels) > 4:
        copy["risks"].append(f"{len(channels)} channels at once is a lot to manage well; "
                             "consider starting with the top 3.")

    kpis = [{"kpi": k, "source": s} for k, s in GOAL_KPIS[a.goal]]
    ceiling = None
    if a.target:
        ceiling = a.budget / a.target
    return {
        "business": a.business, "goal": a.goal, "audience": a.audience,
        "currency": a.currency, "budget": a.budget, "weeks": a.weeks,
        "start": start.isoformat(), "end": (start + timedelta(days=7 * a.weeks - 1)).isoformat(),
        "reserve": reserve, "channels": alloc,
        "timeline": timeline(start, a.weeks, spendable), "kpis": kpis,
        "target": a.target, "target_unit": a.target_unit, "cost_ceiling": ceiling,
        **copy,
    }


# ----------------------------------------------------------------- output
def render_markdown(p):
    c = p["currency"]
    out = [f"# Campaign plan: {p['business']}\n",
           f"- **Goal:** {p['goal']}",
           f"- **Audience:** {p['audience']}",
           f"- **Budget:** {money(p['budget'], c)} over {p['weeks']} week(s) "
           f"({p['start']} to {p['end']})\n",
           "## Positioning\n", p["positioning"] + "\n",
           "## Message angles\n"]
    out += [f"{i}. {m}" for i, m in enumerate(p["message_angles"], 1)]
    out += ["", "## Budget split\n", "| Channel | Role | Share | Amount |", "|---|---|---|---|"]
    for r in p["channels"]:
        out.append(f"| {r['name']} | {r['role']} | {r['share']:.0%} | {money(r['amount'], c)} |")
    if p["reserve"]:
        out.append(f"| Reserve | Held back to move to winning channels | "
                   f"{p['reserve'] / p['budget']:.0%} | {money(p['reserve'], c)} |")
    out += ["", "_Shares are starting points. Review weekly and move money to what works._\n",
            "## Weekly timeline\n", "| Week | Dates | Phase | Focus | Spend |", "|---|---|---|---|---|"]
    for t in p["timeline"]:
        out.append(f"| {t['week']} | {t['start']} to {t['end']} | {t['phase']} | "
                   f"{t['focus']} | {money(t['spend'], c)} |")
    out += ["", "## KPIs to track\n", "| KPI | Where to measure |", "|---|---|"]
    out += [f"| {k['kpi']} | {k['source']} |" for k in p["kpis"]]
    if p["cost_ceiling"]:
        out.append(f"\nTo hit {p['target']:,.0f} {p['target_unit']} within budget, your average "
                   f"cost per {p['target_unit'].rstrip('s')} must stay under "
                   f"{money(p['cost_ceiling'], c)}.")
    out += ["", "## Content ideas\n"]
    out += [f"- **{i['channel']}:** {i['idea']}" for i in p["content_ideas"]]
    out += ["", "## Risks and checks\n"]
    out += [f"- {r}" for r in p["risks"]]
    return "\n".join(out) + "\n"


def save(p, path):
    if path.endswith(".json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=2, ensure_ascii=False)
    elif path.endswith(".csv"):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["week", "start", "end", "phase", "focus", "spend"])
            w.writeheader()
            w.writerows(p["timeline"])
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(render_markdown(p))
    print(f"Saved plan to {path}")


def build_parser():
    ap = argparse.ArgumentParser(description="Generate a marketing campaign plan.")
    ap.add_argument("--business", required=True, help="Business or product name")
    ap.add_argument("--goal", default="sales", choices=list(GOAL_WEIGHTS))
    ap.add_argument("--budget", type=float, required=True, help="Total budget (number)")
    ap.add_argument("--weeks", type=int, default=4)
    ap.add_argument("--audience", default="your target customers")
    ap.add_argument("--usp", default="", help="What makes you different (sharper copy)")
    ap.add_argument("--channels", nargs="+", choices=list(CHANNELS),
                    help="Limit the plan to these channels")
    ap.add_argument("--target", type=float, help="Result you want, e.g. 200")
    ap.add_argument("--target-unit", default="results", help='e.g. "sales" or "leads"')
    ap.add_argument("--reserve", type=float, default=10, help="Percent held in reserve")
    ap.add_argument("--currency", default="₹", help="Currency symbol")
    ap.add_argument("--start", help="Start date YYYY-MM-DD (default: today)")
    ap.add_argument("--offline", action="store_true", help="Skip AI, use templates")
    ap.add_argument("--output", help="Save as .md, .json or .csv (timeline only)")
    return ap


def main():
    a = build_parser().parse_args()
    if a.budget <= 0 or a.weeks < 1 or not 0 <= a.reserve < 100:
        sys.exit("Error: budget must be > 0, weeks >= 1 and reserve between 0 and 99.")
    a.budget = int(round(a.budget))  # plan in whole currency units
    if a.budget <= 0:
        sys.exit("Error: budget must round to at least 1.")
    plan = build_plan(a)
    if a.output:
        save(plan, a.output)
    else:
        print(render_markdown(plan))


if __name__ == "__main__":
    main()
