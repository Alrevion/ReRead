# ReRead

Writing documents together with Claude: select text, comment, watch the fixes appear as tracked
changes, accept or reject them, get a final PDF in a standard layout.

Status: 0.4.1, public, on WordCraft v0.20.2; ReRead's own words follow WordCraft's interface
language, Russian or English for every other (2026-12-08).

## Design: a small fork of WordCraft

ReRead.app is [WordCraft](https://github.com/storytold/wordcraft) (MIT / Apache-2.0: editor,
comments, tracked changes, accept and reject by selection, PDF export, localhost control channel)
built from source at the tag in `UPSTREAM` with the few exact replacements in `patch.py`, our name
and icon, and two files of ours copied in: `review_layout.rs` (the layout of a change on the page)
and `compare.rs` (the bar, the buttons under a change, versions). Everything else of ReRead is
`reread.py` and `design.py` beside it, between Claude and the control channel. Source:
github.com/Alrevion/ReRead, MIT or Apache-2.0 like WordCraft.

The patch removes upstream's self-updater (it would replace ReRead with plain WordCraft) and the
community buttons, and About names ReRead "based on WordCraft by the ArtCraft team" without
ArtCraft's links: WordCraft's brand terms ask that of a modified version
(`docs/brand/LICENSE-brand.txt`). It also makes the app start on File › Home (drop a file there) although the
control channel is on. ⌘Q asks Save / Don't Save / Cancel in WordCraft itself since 0.20 (its
native menu runs `ui.quit`). Licences, NOTICE and attribution ship inside the app. The app keeps WordCraft's
settings folder, and some inner texts (Help, the menu's About and Quit) still say WordCraft.

## Guarantees

- Claude has no accept, reject or overwrite tool.
- Every Claude edit is a tracked change. After each one the program checks that the original text
  is unchanged and the new text differs exactly by the requested edit; otherwise it undoes it.
- A numbered copy (`.docx` and text) is kept whenever the text changes, the owner's own edits included.
- The imported source file is copied to `originals/` and never written.
- `export_pdf` refuses while a change is undecided or a comment is open, and while the saved file
  holds a tracked change anywhere (notes, headers and text boxes too).
- One Claude at a time works on documents (a lock), and an edit goes to the document last read or
  edited, so a click on another window between two edits changes nothing.

- No name is saved: not the document's author or last editor (any save in the app), and in ReRead
  documents not the names on edits and comments either (they reload as "Author"); PDFs carry no
  author, creator or producer. Resolved comments' text stays in the `.docx`.

The text check covers the body and tables, not headers, footers, footnotes or text boxes.

## Flow

1. Open or drop a file in ReRead, or ask Claude to open or create one. A file you opened yourself
   becomes a ReRead document the first time Claude works on it; the file itself is not written.
2. Select text: the bar over it has Comment, Accept and Reject.
3. "Fix the comments" in chat. Each fix appears at once and the comment turns resolved. On the page
   itself, with the document's formatting, a changed paragraph shows as it was (red, the removed
   words marked) and as it is now (green, the added words marked), like a pull request: «Столбиком»
   (was above, now below) or «Рядом» (side by side), switched in the bar over the page. Under the
   new version, for every changed sentence: Принять, Отклонить, Комментарий (pointing at a row
   lights its sentence). The bar counts what waits and has Принять все and Отклонить все.
4. Or select a passage on the page and Accept or Reject it from the bar over the selection.
5. «Версии» in the bar lists every version: when and why. «Что изменилось» opens a version against
   the one before it, «Сравнить с текущим» against the text now, each in a window of its own with
   the formatting (read only; kept in `<name>/.compare/`).
6. A newer copy of a document (the client's edit of it: the same file name and mostly the same
   words, or Claude told which document it is) opened through Claude becomes the document's next
   version: what differs shows as tracked changes to accept or reject. Refused while changes are
   undecided or comments open (the comparison would drop them). Another file that only shares the
   name opens as "<name> 2".
7. "Make the PDF". It lands in `~/ReRead/<name>/final/`.

A file you open yourself is shown as WordCraft reads it. Claude opening it (or its first edit)
gives HTML the review copy and keeps the original design for the final PDF.

## Layout

New documents made from `.md` or `.txt` get the layout of the owner's thesis: A4, margins 20 mm,
Times New Roman 14, line spacing 1.2, indent 10 mm, justified; chapter heading bold capitals
centred; subheadings bold with indent; table text 12; page number bottom centre.
An imported `.docx` keeps its own design.

## Designs

- `.html` source: WordCraft shows it (flex rows become plain tables), the page size and margins
  come from its `@page`.
- `.docx` with a same-named `.html` beside it (proposals from the kp-estimate skill): same.
- A window adopted with unsaved edits keeps no HTML design (its edits are not in the HTML).
- The final PDF of such a document is the original HTML (or the newer copy's) with the accepted
  text changes carried into it, printed by Chrome. If a change cannot be placed, or the proof fails, export is refused
  and WordCraft's own rendering is available with `plain=true`.
- Formatting changes made in the window, new tables and new rows are not carried into the HTML.
- The proposal `.docx` itself is styled by `build_kp.py` in the kp-estimate skill (dark cover,
  Onest). It is close to the HTML design, not identical.

## Files

```
~/ReRead/rules.md                 rules for all documents
~/ReRead/<name>/<name>.docx       the working document
~/ReRead/<name>/versions/         v001.docx, v001.txt, …
~/ReRead/<name>/history.jsonl     when and why each version appeared
~/ReRead/<name>/rules.md
~/ReRead/<name>/originals/       every file it came from, newer copies dated
~/ReRead/<name>/design.html       the HTML design, if any (design.txt: its text, from a newer copy)
~/ReRead/<name>/.compare/         version comparisons opened from the window
~/ReRead/<name>/final/            PDFs
```

## MCP tools

`list_documents`, `open_document` (`version_of`: the document a file is a newer copy of),
`create_document`, `read_document` (text, rules, open comments, undecided changes),
`edit_document`, `insert_paragraphs`, `get_changes`, `add_rule`, `export_pdf`.

## Updates

Automatic. A launchd agent (`com.alrevion.reread.update`, at login and daily at 13:00) runs a copy of
`build.sh` from `~/Library/Application Support/ReRead/build`: on a new WordCraft release it applies
`patch.py`, builds, runs the live test in a hidden window and installs only if everything passed,
then says so in a notification ("ReRead обновлён: WordCraft v…"). This check is ReRead's own:
WordCraft's built-in updater stays off. An open ReRead is never closed: a notification asks to close it. A failure keeps the old app and
shows a dialog with a button that copies the report (`update-error.txt`); a release that failed to
patch, build or test is not retried until `./build.sh` is run again.

By hand: `./build.sh update`. After any change to ReRead run `./build.sh`: it also refreshes the
copy the agent uses. Source and build output are cached in `~/Library/Caches/ReRead` (several GB;
deleting it makes the next build long).

## Not yet

- Automatic contents page and table or figure captions (WordCraft's References tab can insert them).
- A newer copy dropped straight into the window opens as a file of its own; it becomes a version
  when Claude next works on it (or is asked to open it).
- No PDF button or rules panel inside the window: ask Claude, or open the folder.
- Changes inside tables, in notes and headers, and formatting-only changes show WordCraft's own
  marks (struck, underlined) without the was/now display and the sentence buttons: accept or reject
  them by selection or all at once. A sentence ends at . ! ? before a capital letter, so an
  abbreviation like «им. Ленина» splits one.
- A document edited in Word while ReRead has it open: ReRead's next save overwrites that edit.
- WordCraft is alpha: check a complex `.docx` before sending it; the original is always kept.
