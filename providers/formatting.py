"""Clean AI formatting metadata before matching it to the generated post."""

import re
from . import copy_rules as rules, hashtags, roman

STYLED = {"linkedin", "instagram", "facebook"}
GUIDE = """
Use the title as a short opening hook. Put the insight or story in description. Separate ideas with a blank line. Return plain text, never Markdown or HTML.
For LinkedIn, Facebook and Instagram supply these optional JSON fields inside EACH platform_copy entry:
- bold and italic are each ONE short exact phrase from the description or points, up to six words. For a video or document on Facebook or LinkedIn, give the description its own brief, bold opening because the title is a separate field. Choose a meaningful result or takeaway for bold and a contrasting thought or aside for italic. Do not repeat the title or style entire paragraphs. Omit emphasis that adds nothing.
- points is an array of two to four short concrete strings without bullet characters. Use when the source actually has distinct lessons, steps or examples. Do not repeat the description. closing may be one relevant question or reflection after the list.
LinkedIn: professional observation, white space and concrete takeaways. Allow up to 900 characters including the list. Facebook: conversational short paragraphs and up to three points. Instagram: compact visual storytelling and up to three points. A single joke needs no forced bullets. Other channels use plain text and natural line breaks.
"""


def clean_line(value, limit, native=False):
    if not isinstance(value, str):
        return ""
    text = re.sub(r"</?(?:b|i|strong|em|p|br|li|ul)\s*/?>", "", value, flags=re.I)
    text = re.sub(r"(\*\*|__|~~|\x60|\*|_)(.+?)\1", r"\2", text)
    text = rules._text(hashtags._TAG_IN_TEXT.sub("", text), limit)
    return (text if native else roman.to_roman(text)).strip()[:limit]


def description(raw, platform, native=False):
    limit = {"linkedin": 900, "facebook": 650, "instagram": 550, "twitter": 110}.get(
        platform, 300
    )
    value = raw.get("description")
    if not isinstance(value, str):
        return ""
    lines = []
    for line in value.splitlines():
        line = re.sub(r"^\s*[-*•]\s+", "• ", line)
        cleaned = clean_line(line, limit, native)
        if cleaned or (lines and lines[-1]):
            lines.append(cleaned)
    body = "\n".join(lines).strip()[:limit]
    if not body or platform not in STYLED:
        return body
    bullets = []
    points = raw.get("points")
    if isinstance(points, list):
        for entry in points[: 4 if platform == "linkedin" else 3]:
            point = re.sub(r"^(?:[-•*]|\d+[.)])\s+", "", clean_line(entry, 150, native))
            if (
                point
                and point.casefold() not in body.casefold()
                and point not in bullets
            ):
                bullets.append(point)
    if len(bullets) > 1:
        block = "\n".join("• " + point for point in bullets)
        if len(body) + 2 + len(block) <= limit:
            body += "\n\n" + block
    closing = clean_line(raw.get("closing"), 150, native)
    if (
        closing
        and closing.casefold() not in body.casefold()
        and len(body) + 2 + len(closing) <= limit
    ):
        body += "\n\n" + closing
    return body


def emphasis(raw, body, native=False):
    result = {}
    for style in ("bold", "italic"):
        phrase = clean_line(raw.get(style), 80, native)
        if not phrase or len(phrase.split()) > 6 or len(phrase) > 60 or phrase == body:
            continue
        match = re.search(r"(?<![\w#@])" + re.escape(phrase) + r"(?!\w)", body)
        if match and not any(
            match.start() < end and start < match.end()
            for start, end in result.values()
        ):
            result[style] = match.span()
    return result
