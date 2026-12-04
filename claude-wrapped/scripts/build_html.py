#!/usr/bin/env python3
"""Assemble the single-file Claude Wrapped page.

Reads stats.json (from build_stats.py) plus a small hand-picked extras.json (name, quotes,
captions, and which theme and mention to feature), keeps only the numbers the slides show,
embeds the fonts as base64 and writes one self-contained HTML file that loads nothing from
the network.

Usage
  python3 -I build_html.py --stats data/stats.json --extras private/extras.json \
      --template private/template.html --fonts private/fonts --out out/claude-wrapped.html
"""
import argparse
import base64
import json
from pathlib import Path

FONT_FACES = [
    ("Fraunces", "fraunces-full.woff2", "100 900", "normal"),
    ("Fraunces", "fraunces-full-italic.woff2", "100 900", "italic"),
    ("Inter", "inter-Regular.woff2", "400", "normal"),
    ("Inter", "inter-Medium.woff2", "500", "normal"),
    ("Inter", "inter-SemiBold.woff2", "600", "normal"),
]


def pick(stats, extras):
    """Only the facts the slides use, so nothing else from the export ends up in the page."""
    dr, did, push = stats["date_range"], stats["claude_did"], stats["pushback"]
    groups = dict(did["groups"])
    busiest = stats["busiest_days"][0]
    longest = stats["longest_conversations"]
    theme_prompts = stats["themes"]["prompts"]
    theme_convs = dict(stats["themes"]["conversations"])
    hol = stats["holiday_days"][0] if stats["holiday_days"] else None
    months = stats["months"]
    top_month = max(months.items(), key=lambda kv: kv[1])
    return {
        **extras,
        "range": {"first": dr["first_prompt_local"], "last": dr["last_prompt_local"], "days": dr["calendar_days"],
                  "active": dr["days_active"], "streak": dr["longest_daily_streak"],
                  "idleDays": len(dr["days_without_typed_prompts"])},
        "totals": stats["totals"],
        "themes": [{"name": n, "prompts": p, "chats": theme_convs.get(n, 0)} for n, p in theme_prompts[:6]],
        "sideThemeChats": theme_convs.get(extras.get("sideTheme", ""), 0),
        "hours": stats["hours_local"], "peakHour": stats["peak_hour"],
        "weekdays": stats["weekdays"], "weekendShare": stats["weekend_share"],
        "busiest": {"date": busiest["date"], "weekday": busiest["weekday"], "prompts": busiest["prompts"],
                    "chats": busiest["conversations"], "first": busiest["first_prompt_local"],
                    "last": busiest["last_prompt_local"], "top": busiest["top_conversations"][0]},
        "holiday": hol, "topMonth": {"month": top_month[0], "prompts": top_month[1]},
        "did": {"total": did["tool_calls_total"], "chats": did["conversations_with_tools"],
                "code": groups.get("Ran code", 0), "read": groups.get("Read files and images", 0),
                "visuals": groups.get("Drew visuals and diagrams", 0), "web": groups.get("Searched the web", 0),
                "files": did["files_handed_over"], "artifacts": did["artifacts_published"],
                "thinking": did["extended_thinking_blocks"], "memory": groups.get("Remembered things about you", 0)},
        "uploads": {**stats["uploads"]["by_kind"], "chats": stats["uploads"]["conversations_with_uploads"]},
        "rabbit": {k: longest[0][k] for k in ("title", "prompts", "start_local", "span_hours", "active_hours")},
        "runnerUp": {k: longest[1][k] for k in ("title", "prompts", "span_hours")},
        "words": stats["top_words"][:5],
        "uh": stats["fillers"]["uh / um"],
        "typos": [{"typo": t["typo"], "meant": t["meant"], "count": t["count"]} for t in stats["typos"]["top"][:5]],
        "shorthand": stats["shorthand"][:3],
        "emoji": stats["emoji"]["top"][:3],
        "pushback": {"no": dict(push["by_kind"]).get("opens with no", 0), "any": push["any"],
                     "followUps": push["follow_ups"], "share": push["share_of_follow_ups"]},
        "polite": stats["politeness"], "spice": stats["spice"],
        "featured": stats["mentions"].get(extras.get("featuredMention", "")),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", type=Path, required=True)
    ap.add_argument("--extras", type=Path, required=True)
    ap.add_argument("--template", type=Path, required=True)
    ap.add_argument("--fonts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    data = pick(json.loads(a.stats.read_text(encoding="utf-8")), json.loads(a.extras.read_text(encoding="utf-8")))
    faces = []
    for family, file, weight, style in FONT_FACES:
        b64 = base64.b64encode((a.fonts / file).read_bytes()).decode()
        faces.append(f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{b64}) format('woff2');"
                     f"font-weight:{weight};font-style:{style};font-display:block}}")
    html = a.template.read_text(encoding="utf-8")
    html = html.replace("/*FONTS_CSS*/", "\n".join(faces))
    html = html.replace("/*DATA_JSON*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(html, encoding="utf-8")
    print(f"wrote {a.out} ({a.out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
