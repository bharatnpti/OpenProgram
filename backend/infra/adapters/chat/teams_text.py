"""Message text between OpenProgram's plain words and what Teams sends and shows.

Outbound text is escaped and sent as Teams' HTML subset, so a Jira title or a
model's words are never read as markup or as a mention, and line breaks are
kept (Teams' default Markdown joins single line breaks).

Inbound, a direct message is plain text. Direct messages have no threads, but
a person can quote a message when replying: Teams then attaches the reply as
HTML, with the quoted message in a ``blockquote`` that carries its id.
"""

from __future__ import annotations

import re
from html import escape, unescape
from html.parser import HTMLParser

_URL = re.compile(r"https?://[^\s<>\"']+")
_INDENT = re.compile(r"^ +", re.MULTILINE)
_MENTION = re.compile(r"</?at(?:\s[^<>]*)?>", re.IGNORECASE)
_REPLY_TYPE = "schema.skype.com/reply"
_LINE_TAGS = frozenset({"br", "div", "li", "p", "tr"})


def teams_html(text: str) -> str:
    """Plain text as Teams HTML: everything escaped, web links clickable, lines kept."""
    parts: list[str] = []
    position = 0
    for match in _URL.finditer(text):
        parts.append(_escaped(text[position : match.start()]))
        # The label is always the address itself, so a link never hides where it goes.
        url = match.group(0).rstrip(".,;:!?)")
        parts.append(f'<a href="{escape(url, quote=True)}">{escape(url)}</a>')
        position = match.start() + len(url)
    parts.append(_escaped(text[position:]))
    return "".join(parts)


def plain_text(text: str) -> str:
    """Inbound text with the ``<at>`` tags and entities Teams adds taken out."""
    return unescape(_MENTION.sub("", text)).replace("\xa0", " ").strip()


def quoted_reply(html: str) -> tuple[str, str] | None:
    """The quoted message's id and the person's own words, or None when nothing is quoted.

    The quoted words are left out: they are usually OpenProgram's own question,
    which must not be read as the person's status.
    """
    parser = _QuotedReplyParser()
    parser.feed(html)
    parser.close()
    if parser.quoted_id is None:
        return None
    lines = (" ".join(line.split()) for line in "".join(parser.words).split("\n"))
    return parser.quoted_id, "\n".join(line for line in lines if line)


def _escaped(text: str) -> str:
    indented = _INDENT.sub(lambda match: "\xa0" * len(match.group(0)), text)
    return escape(indented, quote=False).replace("\n", "<br/>")


class _QuotedReplyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.quoted_id: str | None = None
        self.words: list[str] = []
        # Blockquotes open around here, counting from the quoted message; 0 is outside it.
        self._depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._depth:
            if tag == "blockquote":
                self._depth += 1
            return
        values = dict(attrs)
        if tag == "blockquote" and _REPLY_TYPE in (values.get("itemtype") or "").lower():
            self._depth = 1
            # Several quotes: the last one is what the words after it answer.
            self.quoted_id = values.get("itemid") or self.quoted_id
            return
        if tag in _LINE_TAGS:
            self.words.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._depth:
            if tag == "blockquote":
                self._depth -= 1
            return
        if tag in _LINE_TAGS:
            self.words.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._depth:
            self.words.append(data)
