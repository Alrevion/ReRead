"""/usr/bin/python3 test_reread.py        logic only
/usr/bin/python3 test_reread.py live   full round against a real WordCraft window, isolated profile"""
import os, re, signal, subprocess, sys, tempfile, zipfile
from pathlib import Path

LIVE = sys.argv[1:] == ["live"]
if LIVE:
    TMP = Path(tempfile.mkdtemp(prefix="reread-test-")).resolve()
    os.environ.update(REREAD_HOME=str(TMP / "home"), REREAD_PROFILE=str(TMP / "profile"), REREAD_PORT="7994")
    (TMP / "profile").mkdir()

import reread as r


def logic():
    sample = Path(tempfile.mktemp(suffix=".pdf"))
    body = b"<</Title (t)\n/Creator (Mozilla/5.0 \\(Mac\\) x)\n/Author <FEFF0041>\n/Producer (Skia/PDF (m1))>>"
    sample.write_bytes(body)
    r.design.anonymous(sample)
    clean = sample.read_bytes()
    sample.unlink()
    assert len(clean) == len(body) and b"/Title (t)" in clean and not re.search(rb"Creator|Author|Producer|Skia", clean), clean
    text = "￼Цена 12 000.￼"
    runs = [{"len": 3}, {"len": 9, "props": {"ins": 1}}]
    assert r.view("abcd", [{"len": 2}, {"len": 2, "props": {"del": 0}}], "del")[0] == "ab"
    assert r.view(text, [], "del")[0] == "Цена 12 000."
    assert r.view("abcd", [{"len": 2, "props": {"ins": 0}}, {"len": 2}], "ins")[0] == "cd"
    for old, new in [("Цена 12 000 долларов.", "Цена 14 000 долларов."), ("a b c", "a x y c"),
                     ("Оплата в течение 10 дней.", "Оплата в течение 5 банковских дней."), ("abc", ""), ("a", "b a")]:
        out = old
        for a, b, t in reversed(r.hunks(old, new)):
            out = out[:a] + t + out[b:]
        assert out == new, (old, new, out)
    assert r.hunks("Цена 12 000 долларов.", "Цена 14 000 долларов.") == [(5, 7, "14")]
    page = ("<html><head><title>x</title></head><body><h2>1. Цена</h2>\n<p>1.1. Цена&nbsp;<b>12 000</b> долларов.</p>"
            "<ul><li>раз</li><li>два</li></ul></body></html>")
    old = ["1. Цена", "1.1. Цена 12 000 долларов.", "• раз", "• два"]
    same = r.design.carry(page, old, old, r.hunks)
    assert same == page
    out = r.design.carry(page, old, ["1. Цена", "1.1. Цена 14 000 долларов.", "1.2. Новый <пункт>.", "• раз"], r.hunks)
    assert "<b>14 000</b>" in out and "<p>1.2. Новый &lt;пункт&gt;.</p>" in out and "два" not in out, out
    try:
        r.design.carry(page, old + ["нет в html"], old + ["изменено"], r.hunks)
        raise AssertionError("a change outside the design must be refused")
    except r.design.Unmapped:
        pass
    assert r.design.page_margins("@page { size: A4; margin: 18mm 18mm 18mm 25mm; }") == (18, 18, 18, 25)
    # an undecided change anywhere in the saved file stops the export, the body's or a footer's
    pkg = Path(tempfile.mktemp(suffix=".docx"))
    with zipfile.ZipFile(pkg, "w") as z:
        z.writestr("word/document.xml", "<w:body><w:p><w:r><w:delText>x</w:delText></w:r></w:p><w:insideH/></w:body>")
    assert not r.undecided_in(pkg)
    with zipfile.ZipFile(pkg, "a") as z:
        z.writestr("word/footer1.xml", '<w:ftr><w:ins w:id="1" w:author="A"><w:r/></w:ins></w:ftr>')
    assert r.undecided_in(pkg)
    pkg.unlink()
    # a newer copy is told from another document of the same name by its words
    assert r.similar("Своё\nТекст владельца, 7 дней.", "# Своё\n\nТекст владельца, 10 дней.")
    assert not r.similar("Своё\nТекст владельца, 7 дней.", "# Другое\n\nСовсем иной документ про погоду и море.")
    # zsh reads an unbraced `$TAG:r` as a modifier (it broke the 0.20.1 download): build.sh braces them
    code = re.sub(r"#.*", "", (Path(__file__).parent / "build.sh").read_text()).replace("$0:A:h", "")
    assert not re.search(r"\$[A-Za-z_]\w*:[A-Za-z]", code), re.search(r".*\$[A-Za-z_]\w*:[A-Za-z].*", code)[0]


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except r.Fail as e:
        return str(e)
    raise AssertionError(f"{fn.__name__} should have been refused")


def live():
    md = ("# Договор\n\nИсполнитель оказывает услуги. Цена составляет 12 000 долларов. Оплата в течение 10 дней.\n\n"
          "## Сроки\n\nСрок действия договора один год.\n\n| Этап | Дней |\n|---|---|\n| Анализ | 10 |\n")
    try:
        name = r.create_document("Тест", md)
        assert not r.call("ui.inspect")["ui"].get("backstage"), "the document is hidden under File › Home"
        doc = r.read_document(name)
        assert "12 000" in doc["text"] and not doc["undecided_changes"], doc
        r.ex("select.text", text="Срок действия договора один год.")
        r.ex("review.newComment", text="сделай два года")
        [c] = r.read_document(name)["open_comments"]
        assert "Срок действия" in c["on"], c
        assert "comments" in refused(r.export_pdf, name)
        r.edit_document("Срок действия договора один год.", "Срок действия договора два года.", "по комментарию", name, c["id"])
        r.edit_document("Цена составляет 12 000 долларов.", "Цена составляет 14 000 долларов.", "новая цена", name)
        # a second edit on top of a pending one, and a table cell
        r.edit_document("Цена составляет 14 000 долларов.", "Цена равна 15 000 долларов.", "ещё раз", name)
        r.edit_document("Анализ", "Аудит", "название этапа", name)
        r.insert_paragraphs("Срок действия", "Договор продлевается автоматически.", "новый пункт", name)
        # a failed verification must leave the document exactly as it was
        before = r.paragraphs()
        hit = next((p, x) for p, x, _ in before if x.startswith("Договор") and len(p) == 1)
        start = {"story": "body", "path": hit[0], "off": 0}
        why = refused(r.tracked, r.HOME / name, "x", "not this", [("select.range", {"anchor": start, "focus": start}),
                                                                ("text.insert", {"text": "ZZ", "raw": True})])
        assert why.endswith("; undone") and r.paragraphs() == before, why
        assert r.ex("file.options")["author"] != "Claude"
        assert "no such" in refused(r.read_document, name.lower())
        assert "exactly once" in refused(r.edit_document, "д", "х", "неоднозначно", name)
        doc = r.read_document(name)
        assert "равна 15 000" in doc["text"] and "Аудит" in doc["text"] and "продлевается" in doc["text"], doc["text"]
        assert not doc["open_comments"] and doc["undecided_changes"]
        assert {x["author"] for x in doc["undecided_changes"]} == {"Claude"}
        assert "undecided" in refused(r.export_pdf, name)
        r.ex("file.exportPng", path=str(TMP / "review.png"), page=1, markup=True)
        # rejecting everything must give back the first version exactly
        r.ex("review.rejectAll")
        first = r.versions(r.HOME / name)[0].read_text()
        assert r.snapshot_texts(r.paragraphs())[1] == first
        r.ex("edit.undo")
        r.ex("review.acceptAll")  # the owner's button, not exposed to Claude
        # a file the owner opens in the app themselves becomes a ReRead document, untouched on disk
        mine = TMP / "Своё.md"
        mine.write_text("# Своё\n\nТекст владельца, 7 дней.\n")
        before = mine.read_bytes()
        r.TARGET = None
        r.ex("file.open", path=str(mine))
        got = r.read_document()
        assert got["document"] == "Своё" and "7 дней" in got["text"] and mine.read_bytes() == before, got
        assert str(mine) not in [x.get("path") for x in r.call("ui.inspect")["documents"]]
        r.activate(name)
        r.add_rule("Цены в долларах США")
        assert "долларах США" in r.read_document(name)["rules"]
        pdf = r.export_pdf(name)["pdf"]
        assert Path(pdf).stat().st_size > 1000
        # nobody's name in what leaves ReRead
        with zipfile.ZipFile(Path(pdf).with_suffix(".docx")) as z:
            inside = " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
        names = re.findall(r'w:author="([^"]*)"|<(?:dc:creator|cp:lastModifiedBy)>([^<]+)<', inside)
        assert all(a in ("Author", "") and not b for a, b in names), names
        raw = Path(pdf).read_bytes()
        assert not re.search(rb"/(Author|Creator|Producer)\s*[(<]|<dc:creator>|CreatorTool>|pdf:Producer>", raw), "PDF names its maker"
        assert "+Цена равна 15 000" in r.get_changes(name)["diff"].replace("Исполнитель оказывает услуги. ", "")
        r.ex("file.exportPng", path=str(TMP / "page.png"), page=1)
        # a paragraph with line breaks in it (Shift+Enter, "\n" inside it) still takes edits
        r.create_document("Переносы", "Первая строка. Вторая строка.\n")
        path, text, _ = next(p for p in r.paragraphs() if p[1].startswith("Первая"))
        end = {"story": "body", "path": path, "off": len("Первая строка.".encode())}
        r.ex("select.range", anchor=end, focus=end)
        r.ex("text.insert", text="\n\n", raw=True)
        assert any("\n\n" in t for _, t, _ in r.paragraphs()), "no line break was typed"
        r.edit_document("Вторая строка.", "Вторая строка, исправленная.", "переносы", "Переносы")
        # a newer copy of a document becomes its next version; another file of the same name does not
        (TMP / "copy").mkdir()
        newer = TMP / "copy" / "Своё.md"
        newer.write_text("# Своё\n\nТекст владельца, 10 дней.\n")
        got = r.open_document(str(newer))
        assert isinstance(got, dict) and got["document"] == "Своё", got
        doc = r.read_document("Своё")
        assert "10 дней" in doc["text"] and doc["undecided_changes"], doc
        (TMP / "other").mkdir()
        (TMP / "other" / "Своё.md").write_text("# Другое\n\nСовсем иной документ про погоду и море.\n")
        assert r.open_document(str(TMP / "other" / "Своё.md")) == "Своё 2"
        print("live ok", TMP)
    finally:
        subprocess.run(["pkill", "-f", "MacOS/ReRead --control 7994"])


logic()
print("logic ok")
if LIVE:
    live()
