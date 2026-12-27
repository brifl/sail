"""Extract likely Lean 4 binding sites from text, without loading a Lean environment.

Names are source spellings, including qualification and guillemets. This is a
lexical approximation. It does not expand syntax, infer names, resolve scopes,
or recognize every tactic and match pattern. Strings include interpolations.
"""

import re
from collections.abc import Iterator


# Erase comments and literals at fixed offsets. A quoted identifier may itself
# contain what looks like comment syntax, so skip it intact in both passes.
_SPECIAL = re.compile(r'''--|/-|«[^»\n]*»|'"'|r#+"|"''')
_BLOCK = re.compile(r"/-|-/")
_STRING = re.compile(r'\\.|"', re.DOTALL)


def _mask(source):
    if not ('"' in source or "--" in source or "/-" in source):
        return source
    chunks = []
    start = pos = 0
    while match := _SPECIAL.search(source, pos):
        token, pos = match[0], match.end()
        if token.startswith("«"):
            continue
        chunks.append(source[start:match.start()])
        if token == "--":
            pos = source.find("\n", pos)
        elif token == "/-":
            depth = 1
            for edge in _BLOCK.finditer(source, pos):
                depth += 1 if edge[0] == "/-" else -1
                if not depth:
                    pos = edge.end()
                    break
            else:
                pos = -1
        elif token == '"':
            for edge in _STRING.finditer(source, pos):
                if edge[0] == '"':
                    pos = edge.end()
                    break
            else:
                pos = -1
        elif token.startswith("r"):
            closing = '"' + token[1:-1]
            pos = source.find(closing, pos)
            if pos != -1:
                pos += len(closing)
        if pos == -1:
            break
        chunks.append(" " * (pos - match.start()))
        start = pos
    else:
        chunks.append(source[start:])
    return "".join(chunks)


_DECL = {"theorem", "lemma", "def", "abbrev", "opaque", "axiom", "instance",
         "structure", "class", "inductive", "coinductive"}
_GROUPED = {"variable", "variables", "example"}
_FUNCTION = {"fun", "λ", "∀", "∃", "∃!", "forall", "exists"}
_INTRO = {"intro", "intros", "rintro", "rename_i"}
_LOCAL = {"let", "letI", "have", "haveI", "suffices", "obtain", "set"}
_HEADS = _DECL | _GROUPED | _FUNCTION | _INTRO | _LOCAL
_SKIP = _HEADS | {"_", "rfl", "by", "where", "in", "from", "with", "at", "extends",
                   "then", "else", "match", "rec", "mutual", "do", "end", "private"}
_WORD = r"(?:[^\W\d][\w'!?\u0300-\u036f]*|«[^»\n]+»)"
_NAME = re.compile(_WORD)
_QUALIFIED = re.compile(_WORD + r"(?:\." + _WORD + ")*")
_HEAD = re.compile(
    r"«[^»\n]*»|∀|∃!?|(?<![\w.'])λ(?![\w'])|\b(?<![.'])("
    + "|".join(sorted(k for k in _HEADS if k.isascii())) + r")\b(?![!?'])"
)
_SPACE = re.compile(r"\s*")
_UNIVERSES = re.compile(r"\.\{[^{}]*\}\s*")
_PRIORITY = re.compile(r"\(\s*priority\s*:=")
_EXISTS_TYPED = re.compile(_WORD + r"(?:\s+" + _WORD + r")*\s*:(?!=)")
_SUFFICES_NAMED = re.compile(_WORD + r"\s*:(?!=)")
_OPEN = "({[⦃"
_BRACKET = re.compile(r"«[^»\n]*»|[(){}\[\]⦃⦄]")
_TYPED = re.compile(r"\s*(" + _WORD + r"(?:\s+" + _WORD + r")*)\s*(?::(?!=)|[)}⦄])")
_PATTERN = re.compile(r"\s*(" + _WORD + r"|[⟨⟩(),|–-])")


def _after_group(text, pos):
    """Skip a binder type, including nested applications and instance brackets."""
    depth = 1
    for edge in _BRACKET.finditer(text, pos + 1):
        char = edge[0]
        if char in _OPEN:
            depth += 1
        elif char in ")}]⦄":
            depth -= 1
            if not depth:
                return edge.end()
    return len(text)


def _pattern(text, pos, kind, names):
    """Read simple destructuring patterns, stopping before any type annotation."""
    depth = 0
    while match := _PATTERN.match(text, pos):
        word, pos = match[1], match.end()
        if word in "⟨(":
            depth += 1
        elif word in "⟩)":
            depth -= 1
            if not depth:
                break
        elif word not in _SKIP and word not in ",|–-":
            names.append((match.start(1), kind, word))
    return pos


def _binders(text, pos, head, names):
    """Recognize groups only after a binding head, avoiding term ascriptions."""
    kind = "local" if head in _INTRO else "binder"
    while pos < len(text):
        char = text[pos]
        if char in _OPEN:
            group = _TYPED.match(text, pos + 1)
            if group:
                for name in _NAME.finditer(text, *group.span(1)):
                    if name[0] not in _SKIP:
                        names.append((name.start(), kind, name[0]))
            pos = _after_group(text, pos)
        elif char == "⟨" and (head in _INTRO or head in _FUNCTION):
            pos = _pattern(text, pos, kind, names)
        elif head in _FUNCTION or head in _INTRO:
            name = _NAME.match(text, pos)
            if not name or (name[0] in _SKIP and name[0] != "_"):
                return
            if name[0] != "_":
                names.append((pos, kind, name[0]))
            pos = name.end()
        else:
            return
        previous = pos
        pos = _SPACE.match(text, pos).end()
        if head in _INTRO and "\n" in text[previous:pos]:
            return


def scan_names(text: str) -> Iterator[tuple[int, str, str]]:
    """Yield (one-based line, 'decl'/'binder'/'local', name) in source order."""
    clean = _mask(text)
    names = []
    for match in _HEAD.finditer(clean):
        head = match[0]
        if head.startswith("«"):
            continue
        pos = _SPACE.match(clean, match.end()).end()
        if head in _INTRO and "\n" in text[match.end():pos]:
            continue
        # Lean's 'exists witness' tactic supplies a term rather than a name.
        if head == "exists" and not _EXISTS_TYPED.match(clean, pos):
            continue
        # An unnamed 'suffices P x by ...' starts with the goal itself.
        if head == "suffices" and not _SUFFICES_NAMED.match(clean, pos):
            continue
        if head in _DECL or head in _LOCAL:
            if head == "instance" and _PRIORITY.match(clean, pos):
                pos = _SPACE.match(clean, _after_group(clean, pos)).end()
            if head == "let" and clean.startswith("rec", pos) and clean[pos+3:pos+4].isspace():
                pos = _SPACE.match(clean, pos + 3).end()
            if head in _LOCAL and clean.startswith("⟨", pos):
                _pattern(clean, pos, "local", names)
                continue
            name = (_QUALIFIED if head in _DECL else _NAME).match(clean, pos)
            if name and name[0] not in _SKIP:
                names.append((pos, "decl" if head in _DECL else "local", name[0]))
                universes = _UNIVERSES.match(clean, name.end())
                pos = universes.end() if universes else _SPACE.match(clean, name.end()).end()
        _binders(clean, pos, head, names)

    # A type in an earlier group may introduce more binders. Recover source
    # order before counting newlines so each part of the file is counted once.
    line, previous = 1, 0
    for offset, kind, word in sorted(names):
        line += text.count("\n", previous, offset)
        previous = offset
        yield line, kind, word
