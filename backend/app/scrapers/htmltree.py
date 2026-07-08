"""Minimal stdlib-only HTML tree builder.

Deliberately not a full CSS-selector engine — just enough traversal to
extract marketplace search-result cards (find-by-tag, find-by-attribute,
first-descendant-matching). Built on `html.parser.HTMLParser` (stdlib) so the
scraping/parsing path — the most safety-critical part of Ethos, since a wrong
match means recommending the wrong product — has no third-party dependency
that could go missing, break on a version bump, or fail to install in a
locked-down environment.
"""

from __future__ import annotations

from html.parser import HTMLParser

_VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


class Element:
    __slots__ = ("tag", "attrs", "children", "parent", "text_parts")

    def __init__(self, tag: str, attrs: dict[str, str], parent: "Element | None" = None):
        self.tag = tag
        self.attrs = attrs
        self.children: list["Element"] = []
        self.parent = parent
        self.text_parts: list[str] = []

    def get(self, key: str, default: str | None = None) -> str | None:
        return self.attrs.get(key, default)

    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def get_text(self, strip: bool = False) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.get_text())
        text = "".join(parts)
        return text.strip() if strip else text

    def find_all(self, tag: str | None = None, attr: str | None = None,
                 attr_predicate=None, class_contains: str | None = None) -> list["Element"]:
        """Depth-first search of all descendants matching the given filters.
        All provided filters must match (AND semantics).
        """
        results: list[Element] = []
        for child in self.children:
            if child._matches(tag, attr, attr_predicate, class_contains):
                results.append(child)
            results.extend(child.find_all(tag, attr, attr_predicate, class_contains))
        return results

    def find(self, tag: str | None = None, attr: str | None = None,
             attr_predicate=None, class_contains: str | None = None) -> "Element | None":
        for child in self.children:
            if child._matches(tag, attr, attr_predicate, class_contains):
                return child
            found = child.find(tag, attr, attr_predicate, class_contains)
            if found is not None:
                return found
        return None

    def _matches(self, tag, attr, attr_predicate, class_contains) -> bool:
        if tag is not None and self.tag != tag:
            return False
        if attr is not None and attr not in self.attrs:
            return False
        if attr_predicate is not None and not attr_predicate(self.attrs):
            return False
        if class_contains is not None and class_contains not in self.classes():
            return False
        return True


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("root", {})
        self._stack: list[Element] = [self.root]

    def handle_starttag(self, tag: str, attrs_list):
        attrs = dict(attrs_list)
        el = Element(tag, attrs, parent=self._stack[-1])
        self._stack[-1].children.append(el)
        if tag not in _VOID_TAGS:
            self._stack.append(el)

    def handle_startendtag(self, tag: str, attrs_list):
        attrs = dict(attrs_list)
        el = Element(tag, attrs, parent=self._stack[-1])
        self._stack[-1].children.append(el)

    def handle_endtag(self, tag: str):
        # Pop back to (and including) the matching open tag if found; tolerate
        # malformed/unbalanced HTML (common in real-world scraped pages)
        # instead of raising.
        for i in range(len(self._stack) - 1, 0, -1):
            if self._stack[i].tag == tag:
                del self._stack[i:]
                return

    def handle_data(self, data: str):
        self._stack[-1].text_parts.append(data)


def parse(html: str) -> Element:
    builder = _TreeBuilder()
    builder.feed(html)
    return builder.root
