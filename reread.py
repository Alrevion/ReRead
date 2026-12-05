#!/usr/bin/python3
"""ReRead: Claude edits a document in WordCraft as tracked changes; only the owner accepts them.

    reread.py mcp              MCP server on stdio
    reread.py open [FILE...]   open files for review in ReRead.app
"""
import difflib, fcntl, hashlib, html, json, os, re, shutil, socket, subprocess, sys, time, zipfile
from pathlib import Path

import design

HOME = Path(os.environ.get("REREAD_HOME", "~/ReRead")).expanduser()
PROFILE = os.environ.get("REREAD_PROFILE")
SETTINGS = Path(PROFILE or "~/Library/Application Support/WordCraft").expanduser()
PORT = int(os.environ.get("REREAD_PORT", "7981"))
APP = os.environ.get("REREAD_APP") or str(Path("~/Applications/ReRead.app").expanduser())
AUTHOR = "Claude"
MM = 72 / 25.4


# id of the document every command goes to, so a window the owner clicks meanwhile is never touched
TARGET = None
# the document this server worked on last: edits go there unless told otherwise
LAST = None


class Fail(Exception):
    pass


# ---- WordCraft control channel -------------------------------------------

def call(method, **params):
    try:
        key = (SETTINGS / f"control-key.local-{PORT}").read_text().strip()
        with socket.create_connection(("127.0.0.1", PORT), timeout=60) as sock:
            f = sock.makefile("rw", encoding="utf-8")
            # WordCraft 0.20+: the first line of a connection authenticates it, then the request
            for line in ({"id": 0, "method": "auth", "params": {"token": key}}, {"id": 1, "method": method, "params": params}):
                f.write(json.dumps(line) + "\n")
                f.flush()
                reply = json.loads(f.readline())
                if not reply.get("ok"):
                    break
    except (OSError, ValueError) as e:
        raise ConnectionError(f"WordCraft is not reachable: {e}")
    if not reply.get("ok"):
        raise Fail(reply.get("error", "unknown error"))
    return reply.get("result")


def ex(command, **params):
    to = {} if TARGET is None else {"doc": TARGET}
    return call("engine.execute", command=command, params=params, **to)


def open_in_app(path, show=False):
    """Aims every following command at the document at `path`, opened if it is not. One already
    open comes to the front only with `show`: an edit never pulls the owner out of their window."""
    global TARGET
    TARGET = None
    found = find_open(path)
    if found is None or show:
        ex("file.open", path=str(path))
        # ReRead starts on File › Home: a document opened from here would stay hidden under it
        if call("ui.inspect")["ui"].get("backstage"):
            call("ui.backstage")  # a toggle
        found = find_open(path)
    if found is None:
        raise Fail(f"WordCraft did not open {path}")
    TARGET = found


def find_open(path):
    for x in call("ui.inspect")["documents"]:
        try:
            if x.get("path") and os.path.samefile(x["path"], path):
                return x["id"]
        except OSError:  # its file was moved or deleted
            pass
    return None


def running():
    try:
        call("ui.inspect")
        return True
    except (ConnectionError, Fail):
        return False


def launch():
    if running():
        return
    env = ["--env", f"WORDCRAFT_PROFILE_DIR={PROFILE}"] if PROFILE else []
    quiet = ["-g", "-j"] if os.environ.get("REREAD_QUIET") else []  # the test of an automatic update stays hidden
    # a second copy only for the test's own profile: a busy app must not get a twin
    subprocess.run(["open", *(["-n"] if PROFILE else []), *quiet, "-a", APP, *env, "--args", "--control", str(PORT)], check=True)
    for _ in range(60):
        time.sleep(0.5)
        if running():
            return
    raise Fail("ReRead did not start with the control port")


# ---- reading ---------------------------------------------------------------

def paragraphs():
    """Every body paragraph, table cells included, as (path, text, runs).
    ponytail: headers, footers, notes, text boxes and nested tables are not read."""
    out = []

    def one(path):
        p = ex("document.paragraph", path=path)["paragraph"]
        out.append((path, p["text"], p.get("runs", [])))

    to = {} if TARGET is None else {"doc": TARGET}
    blocks = call("document.inspect", **to)["blocks"]
    if len(blocks) >= 2000:  # WordCraft lists no more: the rest could not be read, edited or checked
        raise Fail("the document has 2000 blocks or more, which ReRead cannot read whole")
    for b in blocks:
        if b["type"] == "paragraph":
            one([b["index"]])
        elif b["type"] == "table":
            for r, row in enumerate(b["cells"]):
                for c, cell in enumerate(row):
                    seen, k = [], 0
                    while (not seen or "\n".join(seen).count("\n") < cell.count("\n")) and k <= cell.count("\n"):
                        try:
                            one([b["index"], r, c, k])
                            seen.append(out[-1][1])
                        except Fail:  # a table inside the cell: not read
                            pass
                        k += 1
    return out


def view(text, runs, hide):
    """Text without runs marked `hide` ('ins' gives the original, 'del' the accepted text),
    plus the raw byte span of every kept character."""
    spans, pos = [], 0
    for r in runs:
        if hide in (r.get("props") or {}):
            spans.append((pos, pos + r["len"]))
        pos += r["len"]
    chars, at, off = [], [], 0
    for ch in text:
        n = len(ch.encode())
        if ch != "￼" and not any(a <= off < b for a, b in spans):
            chars.append(ch)
            at.append((off, off + n))
        off += n
    return "".join(chars), at


def snapshot_texts(pars):
    original = "".join(view(t, r, "ins")[0] for _, t, r in pars).replace("\n", "")
    accepted = [view(t, r, "del")[0] for _, t, r in pars]
    return original, "\n".join(a for a in accepted if a)


def hunks(old, new):
    """Word-level differences as (start, end, replacement) in characters of `old`."""
    a, b = (re.findall(r"\s+|\w+|[^\w\s]", s) for s in (old, new))
    starts = [0]
    for tok in a:
        starts.append(starts[-1] + len(tok))
    ops = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if ops and all(t.isspace() for t in a[ops[-1][1]:i1]):
            ops[-1][1], ops[-1][3] = i2, j2
        else:
            ops.append([i1, i2, j1, j2])
    return [(starts[i1], starts[i2], "".join(b[j1:j2])) for i1, i2, j1, j2 in ops]


# ---- documents -------------------------------------------------------------

def folder(name=None):
    if name:
        if not HOME.is_dir() or name not in os.listdir(HOME):
            raise Fail("no such ReRead document: use list_documents")
        d = HOME / name
    else:
        docs = call("ui.inspect")["documents"]
        path = next((x.get("path") for x in docs if x["active"]), None)
        d = Path(path).parent if path else None
    if not d or d.parent.resolve() != HOME.resolve() or not (d / f"{d.name}.docx").exists():
        raise Fail("no ReRead document: use list_documents or open_document")
    return d


def activate(name=None, fresh=False):
    """ReRead document `name`; without it the one this server worked on last, or with `fresh` (and
    the first time) the one in front, so a click elsewhere between two edits changes nothing."""
    global TARGET, LAST
    launch()
    TARGET = None
    if name is None and not fresh and LAST and (HOME / LAST / f"{LAST}.docx").exists():
        name = LAST
    if name is None:
        name = adopt_front()
    d = folder(name)
    open_in_app(d / f"{d.name}.docx")
    LAST = d.name
    return d


def inside_home(path):
    """The ReRead document whose folder holds `path` (its versions and comparisons too), or None."""
    home = HOME.resolve()
    if home not in path.parents:
        return None
    name = path.relative_to(home).parts[0]
    return name if not name.startswith(".") and (home / name / f"{name}.docx").exists() else None


def adopt_front():
    """The owner may open or type a document straight in the app. The first time Claude works on it,
    it becomes a ReRead document; the file it came from is not written. Returns its name or None."""
    global TARGET
    front = next((x for x in call("ui.inspect")["documents"] if x["active"]), None)
    if not front:
        return None
    path = front.get("path")
    src = Path(path).resolve() if path else None
    if src and inside_home(src):
        return inside_home(src)
    TARGET = front["id"]
    if src and not front["dirty"]:
        got = open_document(src)
        name = got["document"] if isinstance(got, dict) else got
        kept = TARGET
        TARGET = front["id"]
        ex("file.close")
        TARGET = kept
        return name
    if not snapshot_texts(paragraphs())[1]:
        return None
    stem = src.stem if src else f"Документ {time.strftime('%F %H-%M-%S')}"
    n, name = 1, stem
    while (HOME / name).exists():
        n += 1
        name = f"{stem} {n}"
    d = HOME / name
    (d / "originals").mkdir(parents=True)
    if src and src.is_file():
        # no HTML design: the window's unsaved edits are not in it, so the PDF is WordCraft's own
        shutil.copy(src, d / "originals" / src.name)
    private()
    ex("file.saveAs", path=str(d / f"{name}.docx"))  # unsaved edits and comments go into the copy
    ex("review.trackChanges", value=True)
    snapshot(d, "adopted from the open window")
    return name


def versions(d):
    found = [p for p in (d / "versions").glob("v*.txt") if p.stem[1:].isdigit()]
    return sorted(found, key=lambda p: int(p.stem[1:]))


def private():
    if not ex("file.privacy")["removePersonalInfo"]:
        ex("file.privacyOptions", removePersonalInfo=True)  # no names in the saved file, Claude's included


def snapshot(d, why):
    """Saves the document and keeps a numbered copy when its text changed since the last one."""
    private()
    ex("file.save")
    text = snapshot_texts(paragraphs())[1]
    have = versions(d)
    if have and have[-1].read_text() == text:
        return have[-1].stem
    (d / "versions").mkdir(exist_ok=True)
    stem = f"v{int(have[-1].stem[1:]) + 1 if have else 1:03d}"
    (d / "versions" / f"{stem}.txt").write_text(text)
    shutil.copy(d / f"{d.name}.docx", d / "versions" / f"{stem}.docx")
    with open(d / "history.jsonl", "a") as log:
        log.write(json.dumps({"version": stem, "time": time.strftime("%F %T"), "why": why}, ensure_ascii=False) + "\n")
    return stem


def front():
    """Brings ReRead forward: only when it opens a document, not on every read or edit."""
    if not os.environ.get("REREAD_QUIET"):
        subprocess.run(["open", "-a", APP], check=False)


def open_document(path, version_of=None):
    name = _open_document(path, version_of)
    front()
    return name


def _open_document(path, version_of=None):
    global LAST
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        raise Fail(f"no such file: {src}")
    launch()
    if inside_home(src):  # the working document, a version or a comparison: shown as it is
        open_in_app(src, show=True)
        return inside_home(src)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    n, name = 1, src.stem
    while (HOME / name).exists():
        mark = HOME / name / "source.sha256"
        if mark.exists() and mark.read_text() == digest:
            activate(name)
            open_in_app(HOME / name / f"{name}.docx", show=True)
            return name
        n += 1
        name = f"{src.stem} {n}"
    base = version_of or src.stem
    if (HOME / base / f"{base}.docx").exists():
        activate(base)
        if version_of or similar(file_text(src), snapshot_texts(paragraphs())[1]):
            return new_copy(HOME / base, src, digest)
    elif version_of:
        raise Fail(f"no ReRead document {version_of}: use list_documents")
    d = HOME / name
    (d / "originals").mkdir(parents=True)
    try:
        import_into(d, src)
    except BaseException:
        try:  # its windows go too: the folder moves away
            for x in call("ui.inspect")["documents"]:
                if x.get("path") and Path(x["path"]).resolve().is_relative_to(d.resolve()):
                    call("engine.execute", command="file.close", params={"force": True}, doc=x["id"])
        except Exception:
            pass
        (HOME / ".failed").mkdir(exist_ok=True)
        shutil.move(str(d), str(HOME / ".failed" / f"{name} {int(time.time())}"))
        raise
    (d / "source.sha256").write_text(digest)
    LAST = name
    return name


def file_text(src):
    """Roughly the words of a file, to tell a newer copy of a document from another one of the same name."""
    kind = src.suffix.lower()
    try:
        if kind == ".docx":
            with zipfile.ZipFile(src) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            return " ".join(html.unescape(t) for t in re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", xml))
        if kind in (".html", ".htm"):
            page = src.read_text(encoding="utf-8", errors="ignore")
            return html.unescape(re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", page))
        if kind in (".md", ".markdown", ".txt"):
            return src.read_text(encoding="utf-8", errors="ignore")
    except (OSError, KeyError, zipfile.BadZipFile):
        pass
    return ""


def similar(a, b):
    """Mostly the same words. ponytail: word counts only (quick_ratio), not their order."""
    a, b = a.split(), b.split()
    return bool(a and b) and difflib.SequenceMatcher(None, a, b, autojunk=False).quick_ratio() >= 0.6


def new_copy(d, src, digest):
    """`src` is a newer copy of document `d` (the client's edit of it, say): its differences become
    tracked changes in the document, for the owner to accept or reject, and its next version."""
    if pending() or comments():
        raise Fail(f"{src.name} is a newer copy of {d.name}, which still has undecided changes or open comments: "
                   f"the owner decides them first, then open the file again")
    kind = src.suffix.lower()
    revised = src
    if kind in (".html", ".htm"):
        revised = d / ".review-new.html"
        revised.write_text(design.reviewable(src.read_text(encoding="utf-8")), encoding="utf-8")
    # formatting differences count in a .docx; from text and HTML only words do
    ex("review.compare", path=str(revised), author="ReRead", formatting=kind == ".docx")
    shutil.copy(src, d / "originals" / f"{time.strftime('%F %H-%M-%S')} {src.name}")
    master = src if kind in (".html", ".htm") else src.with_suffix(".html")
    if master.is_file():
        # the final PDF follows the new design; its text is the copy's (`design.txt`)
        shutil.copy(master, d / "design.html")
        (d / "design.base").write_text(str(master.parent))
        (d / "design.txt").write_text(snapshot_texts(paragraphs())[1])
    (d / "source.sha256").write_text(digest)
    return {"document": d.name, "version": snapshot(d, f"new copy {src.name}"),
            "note": "a newer copy of this document: what differs is shown as tracked changes for the owner to accept or reject"}


def import_into(d, src):
    shutil.copy(src, d / "originals" / src.name)
    target = d / f"{d.name}.docx"
    kind = src.suffix.lower()
    master = src if kind in (".html", ".htm") else src.with_suffix(".html")
    if master.is_file():
        shutil.copy(master, d / "design.html")
        (d / "design.base").write_text(str(master.parent))
    if kind == ".docx":
        shutil.copy(src, target)
        open_in_app(target)
    elif kind in (".html", ".htm"):
        source = src.read_text(encoding="utf-8")
        copy = d / ".review.html"
        copy.write_text(design.reviewable(source), encoding="utf-8")
        open_in_app(copy)
        private()
        ex("file.saveAs", path=str(target))
        margins = design.page_margins(source)
        if margins:
            ex("review.trackChanges", value=False)
            ex("layout.size", width=210 * MM, height=297 * MM)
            ex("layout.margins", **{k: v * MM for k, v in zip(("top", "right", "bottom", "left"), margins)})
    else:
        open_in_app(d / "originals" / src.name)
        private()
        ex("file.saveAs", path=str(target))
        if kind in (".md", ".markdown", ".txt"):  # the thesis layout is for text; other files keep their own
            apply_layout()
    ex("review.trackChanges", value=True)
    snapshot(d, f"opened {src.name}")


def create_document(name, markdown):
    if not name or "/" in name or name.startswith("."):
        raise Fail("name must be a plain file name")
    inbox = HOME / ".inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    src = inbox / f"{name}.md"
    src.write_text(markdown)
    return open_document(src)


def apply_layout():
    """The layout of the owner's thesis (university GOST style). Not tracked: used on new documents."""
    ex("review.trackChanges", value=False)
    try:
        layout()
    finally:
        ex("review.trackChanges", value=True)


def layout():
    ex("layout.size", width=210 * MM, height=297 * MM)
    ex("layout.margins", top=20 * MM, bottom=20 * MM, left=20 * MM, right=20 * MM)
    body = {"lineSpacing": {"rule": "multiple", "value": 1.2}, "spaceBefore": 0, "spaceAfter": 0}
    font = {"font": "Times New Roman", "size": 14, "color": "000000"}
    ex("styles.modify", style="Normal", chr=font, para={**body, "indentFirst": 10 * MM, "align": "justify"})
    ex("styles.modify", style="Heading1", chr={**font, "bold": True, "caps": True},
       para={**body, "indentFirst": 0, "align": "center", "keepNext": True})
    for style in ("Heading2", "Heading3"):
        ex("styles.modify", style=style, chr={**font, "bold": True},
           para={**body, "indentFirst": 10 * MM, "align": "justify", "keepNext": True})
    for path, text, _ in paragraphs():
        if len(path) > 1:
            end = len(text.encode())
            ex("select.range", anchor={"story": "body", "path": path, "off": 0},
               focus={"story": "body", "path": path, "off": end})
            ex("format.set", props={"size": 12})
            ex("para.set", props={"indentFirst": 0, "align": "left", "lineSpacing": {"rule": "multiple", "value": 1.0}})
    ex("insert.pageNumber", position="bottom", align="center")
    ex("caret.docStart")


# ---- editing ---------------------------------------------------------------

def roll_back(before, steps):
    """Undoes at most Claude's own `steps`. If that does not restore `before`, something else
    happened in between (the owner typed): redo everything, so nothing of theirs is lost."""
    done = 0
    while paragraphs() != before and done < steps:
        ex("edit.undo")
        done += 1
    if paragraphs() == before:
        return True
    for _ in range(done):
        ex("edit.redo")
    return False


def owner_name():
    """The owner's author name, remembered on disk in case a run dies while it is Claude."""
    memo = HOME / ".author"
    current = ex("file.options")["author"]
    if current != AUTHOR:
        memo.write_text(current)
        return current
    return memo.read_text() if memo.exists() else "WordCraft User"


def tracked(d, reason, expected, action, comment_id=None):
    """Runs one edit as Claude and undoes it unless the program can prove nothing else moved."""
    was = snapshot(d, "state before Claude's edit")
    before = paragraphs()
    original, _ = snapshot_texts(before)
    author = owner_name()
    if comment_id is not None:
        action = action + [("review.reply", {"id": comment_id, "text": reason}),
                           ("review.resolveComment", {"id": comment_id, "value": True})]
    steps = 0
    try:
        ex("review.trackChanges", value=True)
        ex("file.setAuthor", name=AUTHOR)
        for command, params in action:
            ex(command, **params)
            if command != "select.range":
                steps += 1
        now_original, now_accepted = snapshot_texts(paragraphs())
        if now_original != original or now_accepted != expected:
            raise Fail("the result differs from the requested edit")
    except BaseException as e:
        if roll_back(before, steps):
            raise Fail(f"{e}; undone")
        raise Fail(f"{e}; NOT undone (the document changed meanwhile): compare with version {was}")
    finally:
        ex("file.setAuthor", name=author)
    return {"was": was, "now": snapshot(d, reason)}


def pos(path, off):
    return {"story": "body", "path": path, "off": off}


def edit_document(old, new, reason, document=None, comment_id=None):
    if not old or old == new or "\n" in old + new:
        raise Fail("old and new must differ and stay inside one paragraph (new paragraphs: insert_paragraphs)")
    d = activate(document)
    pars = paragraphs()
    found = []
    for path, text, runs in pars:
        shown, at = view(text, runs, "del")
        i = shown.find(old)
        while i >= 0:
            found.append((path, at, i))
            i = shown.find(old, i + 1)
    if len(found) != 1:
        raise Fail(f"`old` must occur exactly once in {d.name}, found {len(found)} times")
    path, at, base = found[0]
    raw = next(t for p, t, _ in pars if p == path).encode()
    action = []
    for a, b, text in reversed(hunks(old, new)):
        a, b = a + base, b + base
        start = at[a - 1][1] if a == b and a > 0 else at[a][0]
        end = at[b - 1][1] if b > a else start
        if "\ufffc" in raw[start:end].decode():
            raise Fail("this edit spans a picture, note or comment mark: edit the text on each side separately")
        action.append(("select.range", {"anchor": pos(path, start), "focus": pos(path, end)}))
        action.append(("text.insert", {"text": text, "raw": True}))
    # paragraph by paragraph: a line break inside one is "\n" too
    shown = [view(t, r, "del")[0] for _, t, r in pars]
    k = next(i for i, (p, _, _) in enumerate(pars) if p == path)
    shown[k] = shown[k][:base] + new + shown[k][base + len(old):]
    return tracked(d, reason, "\n".join(x for x in shown if x), action, comment_id)


def insert_paragraphs(after, text, reason, document=None, comment_id=None):
    d = activate(document)
    pars = paragraphs()
    hit = [i for i, (_, t, r) in enumerate(pars) if after and after in view(t, r, "del")[0]]
    if len(hit) != 1:
        raise Fail(f"`after` must match exactly one paragraph, matched {len(hit)}")
    path, raw, _ = pars[hit[0]]
    lines = [x for x in text.split("\n") if x]
    if not lines:
        raise Fail("nothing to insert")
    shown = [view(t, r, "del")[0] for _, t, r in pars]
    shown[hit[0] + 1:hit[0] + 1] = lines
    end = pos(path, len(raw.encode()))
    action = [("select.range", {"anchor": end, "focus": end}),
              ("text.insert", {"text": "\n" + "\n".join(lines), "paragraphs": True, "raw": True})]
    return tracked(d, reason, "\n".join(x for x in shown if x), action, comment_id)


def comments():
    pars = {tuple(p): t for p, t, _ in paragraphs()}
    out = []
    for c in ex("review.comments"):
        if c["parent"] is None and not c["resolved"]:
            a = c.get("anchor") or {}
            # only the body's paragraphs are read: a note's or header's comment gets no quote
            quote = pars.get(tuple(a.get("path", [])), "") if a.get("story") == "body" else ""
            parts = quote.encode()[a.get("off", 0):].decode(errors="ignore").split("￼")
            quote = next((x for x in parts if x), "")
            out.append({"id": c["id"], "author": c["author"], "text": c["text"], "on": quote})
    return out


def pending():
    return [{"kind": c["kind"], "author": c["author"], "text": c["text"]} for c in ex("review.changes")]


def rules(d):
    files = [HOME / "rules.md", d / "rules.md"]
    return "\n".join(f.read_text() for f in files if f.exists())


def read_document(document=None):
    d = activate(document, fresh=True)
    return {"document": d.name, "version": snapshot(d, "read"),
            "rules": rules(d),
            "text": snapshot_texts(paragraphs())[1],
            "open_comments": comments(), "undecided_changes": pending()}


def get_changes(document=None, since="", until=""):
    d = activate(document)
    snapshot(d, "compare")
    order = versions(d)
    have = {v.stem: v for v in order}
    since, until = since or order[0].stem, until or order[-1].stem
    if since not in have or until not in have:
        raise Fail(f"versions available: {order[0].stem}..{order[-1].stem}")
    diff = difflib.unified_diff(have[since].read_text().split("\n"), have[until].read_text().split("\n"),
                                since, until, n=0, lineterm="")
    history = (d / "history.jsonl").read_text().splitlines()
    return {"diff": "\n".join(diff), "history": [json.loads(x) for x in history]}


def add_rule(text, document=None):
    d = activate(document) if document else None
    target = (d or HOME) / "rules.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a") as f:
        f.write(f"- {' '.join(text.split())}\n")
    return {"saved": str(target)}


def export_pdf(document=None, plain=False):
    d = activate(document)
    left, open_ = pending(), comments()
    if left or open_:
        raise Fail(f"not exported: {len(left)} undecided changes, {len(open_)} open comments. "
                   "The owner clears them in WordCraft (Review tab: Accept All, Resolve).")
    stem = snapshot(d, "export")
    if undecided_in(d / f"{d.name}.docx"):
        raise Fail("not exported: the saved file still has tracked changes (in notes, headers, text boxes or formatting). "
                   "The owner accepts or rejects them in ReRead (Принять все or Отклонить все).")
    (d / "final").mkdir(exist_ok=True)
    out = d / "final" / f"{d.name} {stem}.pdf"
    docx = out.with_suffix(".docx")
    shutil.copy(d / f"{d.name}.docx", docx)
    text = (d / "versions" / f"{stem}.txt").read_text()
    original = (d / "design.html").exists() and not plain
    if original:
        # the design's own text: the first version's, or that of the newer copy it came with
        base = d / "design.txt" if (d / "design.txt").exists() else versions(d)[0]
        try:
            source = design.carry((d / "design.html").read_text(encoding="utf-8"),
                                  base.read_text().split("\n"), text.split("\n"), hunks)
            design.print_pdf(source, (d / "design.base").read_text(), out.with_suffix(".html"), out)
        except design.Unmapped as e:
            raise Fail(f"{e}. Ask the owner, or export with plain=true (WordCraft's own rendering).")
    else:
        ex("file.exportPdf", path=str(out), markup=False)
        design.anonymous(out)
    return {"pdf": str(out), "docx": str(docx), "design": "original HTML" if original else "WordCraft",
            "text_sha256": hashlib.sha256(text.encode()).hexdigest()}


def undecided_in(docx):
    """Tracked changes anywhere in a saved file: notes, headers and text boxes too."""
    with zipfile.ZipFile(docx) as z:
        return any(re.search(rb"<w:(?:ins|del|moveFrom|moveTo)[\s>/]|<w:\w*PrChange[\s>/]", z.read(n))
                   for n in z.namelist() if n.startswith("word/") and n.endswith(".xml"))


def list_documents():
    if not HOME.exists():
        return []
    return [{"document": d.name, "version": versions(d)[-1].stem if versions(d) else None}
            for d in sorted(HOME.iterdir()) if (d / f"{d.name}.docx").exists()]


# ---- MCP -------------------------------------------------------------------

S = {"type": "string"}
DOC = {"document": {**S, "description": "ReRead document name; default: the one last read or edited here; read_document's default is "
                                     "the one in front (a file the owner opened themselves becomes a ReRead document)"}}
EDIT = {"reason": {**S, "description": "why, one line, in the owner's language"},
        "comment_id": {"type": "integer", "description": "the comment this fixes"}, **DOC}
TOOLS = [
    (list_documents, "Documents under review.", {}, []),
    (open_document, "Open a .html, .docx, .md or .txt file for review in a window. A .docx with a same-named .html beside it keeps that HTML design in the final PDF. "
     "A newer copy of a document already here (same file name and mostly the same text, or `version_of` naming it) becomes its next "
     "version: what differs shows as tracked changes for the owner to decide.",
     {"path": S, "version_of": {**S, "description": "the ReRead document this file is a newer copy of, when its name differs"}}, ["path"]),
    (create_document, "Create a new document from markdown in the standard layout and open it. Once per document: never recreate, edit.",
     {"name": S, "markdown": S}, ["name", "markdown"]),
    (read_document, "Text, the owner's rules (obey them), open comments and undecided changes.", DOC, []),
    (edit_document, "Replace text inside one paragraph as a tracked change. One call per comment, so the owner watches live. "
     "`old` is usually one whole sentence and must occur exactly once. Empty `new` deletes.",
     {"old": S, "new": S, **EDIT}, ["old", "new", "reason"]),
    (insert_paragraphs, "Insert paragraphs (one per line) after the paragraph containing `after`, as a tracked change.",
     {"after": S, "text": S, **EDIT}, ["after", "text", "reason"]),
    (get_changes, "Text diff between two saved versions (default: first and latest), the owner's own edits included.",
     {"since": S, "until": S, **DOC}, []),
    (add_rule, "Remember a rule for this document, or for all documents when `document` is omitted.",
     {"text": S, "document": {**S, "description": "ReRead document name; omitted: the rule is for every document"}}, ["text"]),
    (export_pdf, "Final PDF and .docx. A document with an HTML design prints from that design; plain=true uses WordCraft's rendering. "
     "Refused while changes are undecided or comments open; only the owner can accept them.", {"plain": {"type": "boolean"}, **DOC}, []),
]


def handle(msg):
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "reread", "version": "0.1.0"},
                "instructions": "Review loop: read_document, then one edit per open comment. You cannot accept or reject."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": f.__name__, "description": text,
                           "inputSchema": {"type": "object", "properties": props, "required": req,
                                           "additionalProperties": False}} for f, text, props, req in TOOLS]}
    if method == "tools/call":
        try:
            fn, _, props, _ = next(t for t in TOOLS if t[0].__name__ == params["name"])
            args = params.get("arguments") or {}
            if set(args) - set(props):
                raise Fail(f"unknown arguments: {sorted(set(args) - set(props))}")
            HOME.mkdir(parents=True, exist_ok=True)
            with open(HOME / ".lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)  # one Claude at a time: an undo in one must not take another's edit
                result, error = json.dumps(fn(**args), ensure_ascii=False, indent=1), False
        except Exception as e:  # every failure goes back to the model as a tool error
            result, error = f"{type(e).__name__}: {e}", True
        return {"content": [{"type": "text", "text": result}], "isError": error}
    raise KeyError(method)


def serve():
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:
            continue
        try:
            out = {"result": handle(msg)}
        except KeyError:
            out = {"error": {"code": -32601, "message": "method not found"}}
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], **out}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["mcp"]:
        serve()
    elif sys.argv[1:2] == ["open"]:
        try:
            launch()
            for f in sys.argv[2:]:
                open_document(f)
            call("ui.focus")  # the document's own window, in front of the others
        except Exception as e:
            sys.exit(str(e))
    else:
        sys.exit(__doc__)
