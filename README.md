<p align="center"><img src="docs/icon.png" width="128" height="128" alt="ReRead icon"></p>

<h1 align="center">ReRead</h1>

Review contracts and proposals with Claude in a word processor. Claude answers your comments with
tracked changes; each changed paragraph shows on the page as it was (red) and as it is now (green),
and you accept or reject every changed sentence. Claude has no tool to accept or reject: only you
decide.

![A contract in ReRead: three changed sentences wait for a decision](docs/screenshot.png)

ReRead is a small fork of [WordCraft](https://github.com/storytold/wordcraft), the open-source
word processor by the ArtCraft team: WordCraft built from source at a release tag, with a few exact
source replacements (`patch.py`) and two files of its own (`compare.rs`, `review_layout.rs`), plus
an MCP server for [Claude Code](https://claude.com/claude-code) (`reread.py`). It is not made,
endorsed or supported by the ArtCraft team. ReRead's own buttons follow WordCraft's interface
language: English or Russian.

## What it does

- Claude reads the document, its open comments and your rules, and answers each comment with one
  tracked edit. After every edit ReRead checks that the original text is intact and that the new
  text differs by exactly that edit; otherwise the edit is undone.
- Under every changed paragraph: Accept, Reject and Comment for each changed sentence. The bar over
  the page counts what waits, has Accept all and Reject all, and shows the old text either above
  the new one or beside it.
- Every version is kept (`.docx` and text) with when and why. Any version opens against the one
  before it or against the text now.
- A newer copy of a document, such as the other side's edit of a contract, becomes its next
  version, with their changes as tracked changes.
- The final PDF is refused while a change is undecided or a comment is open. Saved files and PDFs
  carry no author names.

Details: [SPEC.md](SPEC.md).

## Install

macOS only. You need the Xcode Command Line Tools, [Rust](https://rustup.rs) and
[Claude Code](https://claude.com/claude-code). Google Chrome is needed only to print documents
that have an HTML design.

    git clone https://github.com/Alrevion/ReRead
    cd ReRead
    ./build.sh

The first build compiles WordCraft from source: it takes a while and keeps several GB in
`~/Library/Caches/ReRead`. `build.sh`:

- builds WordCraft at the tag in `UPSTREAM` with ReRead's changes, runs a test round in a hidden
  window, and only then installs `~/Applications/ReRead.app`;
- registers the `reread` MCP server with Claude Code (user scope);
- adds a launchd agent (`com.alrevion.reread.update`) that looks for a new WordCraft release at
  login and daily and updates ReRead the same way. It never closes an open ReRead, and a failed
  update keeps the old app. Each change must match WordCraft's source exactly, so a release that
  changes one stops the update with that change's name.

Documents live in `~/ReRead`. Then, in Claude Code: "open ~/Downloads/contract.docx in ReRead and
fix my comments".

To remove ReRead (your documents in `~/ReRead` stay):

    launchctl bootout gui/$UID/com.alrevion.reread.update
    rm ~/Library/LaunchAgents/com.alrevion.reread.update.plist
    claude mcp remove -s user reread
    rm -rf ~/Applications/ReRead.app ~/Library/Caches/ReRead ~/Library/Application\ Support/ReRead

## Licence

ReRead's own files: MIT or Apache-2.0, at your option ([LICENSE-MIT](LICENSE-MIT),
[LICENSE-APACHE](LICENSE-APACHE)), like WordCraft's. The built app contains WordCraft, Copyright (c)
2026 ArtCraft Team and the WordCraft contributors; its licences, NOTICE and attribution ship inside
the app. ReRead does not use ArtCraft's name or marks: its About window says it is based on
WordCraft by the ArtCraft team, as WordCraft's brand terms allow.
