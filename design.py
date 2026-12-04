"""The owner's own design lives in HTML. Review happens in WordCraft; the accepted text changes are
carried back into that HTML and Chrome prints it, so the PDF keeps the original design exactly."""
import difflib, html, re, shutil, subprocess
from pathlib import Path

CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("chromium") or ""]
TOKEN = re.compile(r"<!--.*?-->|<(script|style|head)\b.*?</\1\s*>|<[^>]*>|&#?\w+;|\s+|[^<&\s]+|[<&]", re.S | re.I)
BLOCK = re.compile(r"</?(p|div|li|ul|ol|h\d|table|thead|tbody|tr|td|th|br|section|main|body)\b", re.I)


class Unmapped(Exception):
    pass


def norm(line):
    return re.sub(r"^(?:[•·]|//)\s*", "", " ".join(line.replace("\ufffc", "").split()))


def flat(source):
    """Visible text of the HTML and, for each of its characters, the source span it came from."""
    text, spans = [], []

    def add(ch, a, b):
        if ch.isspace():
            if not text or text[-1] in " \n":
                return
            ch = " "
        text.append(ch)
        spans.append((a, b))

    for m in TOKEN.finditer(source):
        tok, a, b = m.group(0), m.start(), m.end()
        if tok.startswith("<") and len(tok) > 1:
            if BLOCK.match(tok) and text and text[-1] != "\n":
                if text[-1] == " ":
                    text[-1] = "\n"
                else:
                    text.append("\n")
                    spans.append((a, a))
        elif tok.startswith("&") and len(tok) > 1:
            for ch in html.unescape(tok):
                add(ch, a, b)
        elif tok.isspace():
            add(" ", a, b)
        else:
            for i, ch in enumerate(tok):
                add(ch, a + i, a + i + 1)
    return "".join(text), spans


def align(lines, text):
    """Where each line of the document sits in the HTML text (None: not there). Mostly reading order;
    a document may list a design's side-by-side cards row by row, so a short step back is allowed."""
    text = text.replace("\n", " ")  # a <br> in the design may be a plain space in the document
    found, used, cursor = [], bytearray(len(text)), 0

    def free(line, start):
        i = text.find(line, start)
        while i >= 0:
            j = i + len(line)
            glued = (line[0].isalnum() and i and text[i - 1].isalnum()) or (line[-1].isalnum() and text[j:j + 1].isalnum())
            if not any(used[i:j]) and not (glued and len(line) < 4):
                return i
            i = text.find(line, i + 1)
        return -1

    for line in lines:
        i = free(line, cursor)
        if i < 0 or i - cursor > 300:
            back = free(line, max(0, cursor - 700))
            i = back if back >= 0 else free(line, 0)
        if i < 0 or (len(line) < 15 and abs(i - cursor) > 2000):
            found.append(None)
            continue
        found.append(i)
        used[i:i + len(line)] = b"\x01" * len(line)
        if len(line) >= 15 or i - cursor < 300:
            cursor = max(cursor, i + len(line))
    return found


def element(source, at):
    """The <p> or <li> around source position `at`, as (start, opening tag, name, end)."""
    opened = [m for m in re.finditer(r"<(p|li)\b[^>]*>", source[:at], re.I)]
    if not opened:
        return None
    m = opened[-1]
    close = f"</{m[1]}>"
    end = source.find(close, at)
    if end < 0 or close in source[m.end():at]:
        return None
    return m.start(), m[0], m[1], end + len(close)


def carry(source, before, after, hunks):
    """Applies the difference between two versions of the document's lines to the HTML source."""
    old = [x for x in map(norm, before) if x]
    new = [x for x in map(norm, after) if x]
    text, spans = flat(source)
    where = align(old, text)
    edits, changed, lost = [], [], []

    def span(i):
        return spans[where[i]][0], spans[where[i] + len(old[i]) - 1][1]

    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        pairs = min(i2 - i1, j2 - j1)
        for k in range(pairs):
            i, line = i1 + k, new[j1 + k]
            if where[i] is None:
                lost.append(old[i])
                continue
            changed.append(line)
            base = where[i]
            for a, b, t in hunks(old[i], line):
                if b > a:
                    for n in range(base + a, base + b):
                        edits.append((*spans[n], html.escape(t, quote=False) if n == base + a else ""))
                else:
                    at = spans[base + a - 1][1] if a else spans[base][0]
                    edits.append((at, at, html.escape(t, quote=False)))
        extra = new[j1 + pairs:j2]
        if extra:
            i = i1 + pairs - 1
            if i < 0 or where[i] is None:
                lost.extend(extra)
            else:
                changed.extend(extra)
                around = element(source, span(i)[1])
                if around:
                    _, opening, name, end = around
                else:
                    m = re.compile(r"</(p|h\d|div|table)>", re.I).search(source, span(i)[1])
                    opening, name, end = "<p>", "p", m.end() if m else span(i)[1]
                edits.append((end, end, "".join(f"\n{opening}{html.escape(x, quote=False)}</{name}>" for x in extra)))
        for i in range(i1 + pairs, i2):
            if where[i] is None:
                lost.append(old[i])
                continue
            around = element(source, span(i)[1])
            whole = around and norm(flat(source[around[0]:around[3]])[0]) == old[i]
            if whole:
                edits.append((around[0], around[3], ""))
            else:
                edits.extend((*spans[n], "") for n in range(where[i], where[i] + len(old[i])))
    for a, b, t in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        source = source[:a] + t + source[b:]

    # proof: every changed line is there, and the text grew or shrank by exactly the requested amount
    result = flat(source)[0]
    size = lambda s: len("".join(s.split()))
    grown = size("".join(new)) - size("".join(old))
    missing = [x for x in changed if x not in result.replace("\n", " ")]
    if lost or missing or size(result) - size(text) != grown:
        raise Unmapped("these changes could not be carried into the original design: "
                       + "; ".join((lost + missing)[:5] or ["text length differs"]))
    return source


def reviewable(source):
    """A copy WordCraft can show: it has no flexbox, so a 'left ... right' row becomes a plain table."""
    flex = [c for c, body in re.findall(r"\.([\w-]+)\s*{([^}]*)}", source) if "space-between" in body]
    cell = '<td style="border:none{}">{}</td>'
    for cls in flex:
        source = re.sub(
            rf'<div class="{cls}">\s*<(span|strong)>(.*?)</\1>\s*<(span|strong)>(.*?)</\3>\s*</div>',
            lambda m: '<table style="width:100%;border:none"><tr>' + cell.format("", m[2])
            + cell.format(";text-align:right", m[4]) + "</tr></table>", source, flags=re.S)
    return source


def page_margins(source):
    """Margins of the first plain @page rule, in millimetres, as (top, right, bottom, left)."""
    m = re.search(r"@page\s*{[^}]*?margin:\s*([^;}]+)", source)
    values = [float(v) for v in re.findall(r"([\d.]+)mm", m[1])] if m else []
    if not values:
        return None
    t = values[0]
    r = values[1] if len(values) > 1 else t
    b = values[2] if len(values) > 2 else t
    return t, r, b, values[3] if len(values) > 3 else r


def anonymous(pdf):
    """Blanks who or what made the PDF (Finder shows Chrome's browser string as the author).
    Same length, so the file's byte offsets stay valid."""
    pdf = Path(pdf)
    data = pdf.read_bytes()
    for pattern in (rb"/(?:Author|Creator|Producer)\s*\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)",
                    rb"/(?:Author|Creator|Producer)\s*<[0-9A-Fa-f\s]*>",
                    rb"<(dc:creator|xmp:CreatorTool|pdf:Producer)>.*?</\1>"):
        data = re.sub(pattern, lambda m: b" " * len(m[0]), data, flags=re.S)
    pdf.write_bytes(data)


def print_pdf(source, base, html_out, pdf_out):
    """`base` is the folder the original HTML came from, so its relative pictures still resolve."""
    if "<base " not in source:
        source = re.sub(r"(<head[^>]*>)", lambda m: f'{m[1]}<base href="{Path(base).as_uri()}/">', source, count=1)
    html_out.write_text(source, encoding="utf-8")
    chrome = next((p for p in CHROME if p and Path(p).exists()), None)
    if not chrome:
        raise Unmapped("Google Chrome is needed to print the original design")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=15000",
                    f"--print-to-pdf={pdf_out}", html_out.as_uri()], check=True, capture_output=True, timeout=120)
    anonymous(pdf_out)
