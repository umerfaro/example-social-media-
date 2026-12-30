"""Post-writing rules adapted from PeakCut. See providers/LICENSE."""

import re
from . import games

MIXED_ENGLISH = (
    "English words they mix in (ability, focus, plane, game terms) keep their real English spelling, never "
    "spelled as they sound (ebiliti, phokas, plen)"
)
POST_RULES = (
    """
  A hook should make a stranger stop scrolling and want to see how it ends: tease the
  moment with curiosity or tension (what's at stake, what's about to go wrong, a question they need answered), be
  specific (who, what, the number), and never give the ending away. Match the creator's energy from the channel name
  and video title: an IShowSpeed clip should feel punchy, chaotic and high-retention like Speed; a Ducky Bhai clip
  should feel like Ducky; a calm podcast should stay calm. Write how that creator's audience talks, not a generic
  caption. Vary how headings start: never begin every one with "Bro" or "When". Write it the way a sharp friend
  would caption it, like "He put his rent money on red", "She didn't know the mic was still on",
  "Nobody explains this part of buying a house" or "He really thought that would work 💀".
  A sentence, never a list of keywords, never ALL CAPS: start it with a capital letter and write the rest normally. If the moment is funny, be funny; if it
  is serious, sad, shocking, wholesome or informative (a podcast, an interview, advice), match that.
  Stay safe for YouTube and TikTok: never pair words like "kid", "child", "boy" or "girl" with violence, killing,
  shooting or similar actions, even when it is only a game. Prefer punchy wording that keeps the chaos without
  those filter-bait pairings.
  An emoji is optional, and most headings have none: only about one clip in four gets one. Add ONE at the end only
  when it really adds to the moment: 😭 or 💀 on a funny fail, 🤯 on a mind-blowing fact, 😳 on a shocking reveal.
  Serious, informative and emotional moments read better with none. In a podcast, interview or advice video, add one only for a truly
  mind-blowing fact (🤯), never 💀 or 😭. Never add one just to have one. If you add one, choose it only from:
  😭 💀 😂 🤣 💔 🔥 👀 😳 😱 🤯 😤 🥶 🤡 🫡 🙏 💯 👑 🐐 😈 🥹 😬. The hook must be true to what happens in the clip.
- title: at most 70 characters, for the post.
- description: one or two sentences.
- hashtags: 5 tags without the # sign.
- Write title, description and hashtags in the language the video is in, when that language
  is written in Latin letters (a Spanish video gets Spanish ones, a French video French ones), with its proper
  spelling and accents. Russian, Ukrainian, Belarusian and Bulgarian also stay in their own language, in Cyrillic
  letters (a Russian video gets Russian ones: "Он реально поверил, что это сработает 💀"), never transliterated.
  If the video is in Hindi or Urdu, write them in Roman letters the way people type Hindi and
  Urdu in chats (Hinglish: "yaar ye kya ho gaya"), never in Devanagari or Urdu script; """
    + MIXED_ENGLISH
    + """. For a language in another
  script (Arabic, Japanese, Korean...), write them in English.
"""
)
CATEGORIES = {"funny", "fail", "clutch", "rage", "shock", "take", "story", "other"}
_CTRL = re.compile(r"[\x00-\x1f\x7f]+")

GAME_RULES = """
This stream is {game}. Pick the moments that only mean something with that game in mind:
- A play, a death, a jump scare, a glitch, a discovery, or the streamer reacting to one.
- The hook is what was said at that moment, or, if nothing was said, the name of what happened in
  two or three words ("1 vs 3", "The shot", "He got me", "Clutch"), still in that creator's energy.
  Never a sentence that needs the game explained. Never pair "kid"/"child" with violence, even in-game.
- The title names the game when the clip is about it.
- The hashtags include {tags}.
"""

_LINKS = re.compile(
    r"(?i)(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|net|org|io|gg|tv|ly|me|co|xyz|app|link|shop)\b\S*|@\w+"
)


def _safe(v, limit=200):
    """Text from the video (title, channel, speech) on its way into a prompt: one line, and unable to close our tags."""
    return _CTRL.sub(" ", str(v or "")).replace("<", "‹").strip()[:limit]


def _text(v, limit):
    """Text the AI wrote, on its way to a post or the screen: one line, no links or @handles, and a firm length."""
    s = _LINKS.sub("", _CTRL.sub(" ", str(v or "")))
    return re.sub(r"\s{2,}", " ", s).strip()[:limit]


def _game_rules(game):
    """The extra rules for a known game, or nothing."""
    if not game:
        return ""
    tags = ", ".join(games.tags_of(game)) or "the game's own tags"
    # The creator types the game in themselves, so it is treated like any other text from outside.
    return GAME_RULES.format(
        game=_safe(games.name_of(game) or str(game), 40), tags=tags
    )
