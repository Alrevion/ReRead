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

ReRead is built on your own Mac from source. There is no ready-made app to download: it is not
notarized by Apple.

**You need:**

- a Mac with macOS 11 or newer (ReRead is tested on Apple Silicon);
- about 15 GB of free disk space and an internet connection;
- time: on a Mac with Apple Silicon the first build takes up to half an hour, later updates about
  10 minutes;
- a Claude account that can use Claude Code;
- Google Chrome, only to print documents that have an HTML design.

Type the commands below in Terminal (press ⌘Space, type "Terminal", press Return), one at a time.

### 1. Apple's Command Line Tools

They include `git`, `swift` and `python3`, which the build uses.

```sh
xcode-select --install
```

A window asks to install them: click Install and wait until it finishes. If they are already
installed, the command says so: go on to step 2.

### 2. Rust

WordCraft is written in Rust.

```sh
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

Press Return to choose the standard installation. When it ends, close Terminal, open it again and
check that this prints a version number:

```sh
cargo --version
```

If Rust was installed on this Mac before, update it: `rustup update`.

### 3. Claude Code

Skip this step if you already use Claude Code.

```sh
curl -fsSL https://claude.ai/install.sh | bash
```

Then start it once with `claude`, sign in with your Claude account, and leave it with `/exit`.
Other ways to install it: [Claude Code](https://claude.com/claude-code).

### 4. Download ReRead

```sh
git clone https://github.com/Alrevion/ReRead.git ~/Developer/ReRead
cd ~/Developer/ReRead
```

Any other folder will do too, except `~/ReRead`: that is where ReRead keeps your documents.

### 5. Build and install

```sh
./build.sh
```

Leave Terminal open until it finishes. The script goes through these stages and stops at the
first one that fails; nothing is installed until all of them pass:

1. Downloads WordCraft's source at the release named in `UPSTREAM` (the one this version of ReRead
   was tested with), its translations and the Rust libraries it uses.
2. Applies ReRead's changes to it (`patch.py`) and adds ReRead's own files (`compare.rs`,
   `review_layout.rs`) and icon.
3. Compiles. This is the long part: Terminal shows `Compiling …` lines and the Mac's fans may
   spin up. You can keep working meanwhile.
4. Runs a test round in a hidden ReRead window, in a temporary folder: a test document gets a
   comment, Claude's edits, Accept all, Reject all and a PDF. Your documents and settings are not
   touched.
5. Installs `~/Applications/ReRead.app` (closing ReRead first if it is open) and creates
   `~/ReRead` for your documents.
6. Turns on automatic updates (see [Updates](#updates)). macOS may show a notification that a
   background item was added: that is ReRead's update agent.
7. Connects ReRead to Claude Code: adds the `reread` MCP server for all your projects.

The end looks like this; the last line means ReRead is installed:

```
logic ok
live ok /private/var/folders/…/reread-test-…
…
Ready: /Users/you/Applications/ReRead.app (v0.20.1)
```

### 6. Check

```sh
claude mcp get reread
```

It should say `Status: ✓ Connected`. ReRead itself is in the Applications folder of your home
folder: open it from Spotlight (⌘Space, "ReRead") or with `open ~/Applications/ReRead.app`.

### 7. Your first document

1. Start a new Claude Code session: `claude` in Terminal, or the Code tab of the Claude app.
   ReRead's tools are there in every session started after the install.
2. Ask: *open ~/Downloads/contract.docx in ReRead*. The first time, Claude Code asks whether to
   allow ReRead's tools. ReRead starts if it is not running, and the document opens in it. It is
   kept in `~/ReRead/contract/`; your original file is not changed.
3. In ReRead, select a passage, press the comment button on the bar that comes up over it (or
   Review › New Comment), and write what should change.
4. In Claude Code: *fix my comments*. Each changed paragraph shows as it was (red) and as it is
   now (green), with Accept, Reject and Comment under it for every changed sentence.
5. When everything is decided: *make the PDF*. It is saved in `~/ReRead/contract/final/`.

### Updates

ReRead follows WordCraft's releases by itself. At login and every day at 13:00 its update agent
asks GitHub for WordCraft's latest release. When there is a new one, the agent downloads, builds
and tests it in the background as in step 5, waits until ReRead is closed (a notification asks
you to close it), installs it and says so in a notification. The agent also runs once right after
the install.

Each of ReRead's changes must match WordCraft's source exactly, so a release that changes one of
those lines stops the update with that change's name. If any stage fails, your ReRead stays as it
was and a dialog offers to copy the error report. A release that fails to patch, build or test is
not tried again automatically; to try it by hand:

```sh
cd ~/Developer/ReRead
./build.sh update
```

### If something goes wrong

The last lines in Terminal say what failed. The usual cases:

| Terminal says | What to do |
|---|---|
| `xcrun: error: invalid active developer path` | Install the Command Line Tools (step 1). |
| `command not found: cargo` | Install Rust (step 2). |
| `requires rustc …` | Update Rust: `rustup update`. |
| `command not found: claude` | Install Claude Code (step 3), then run `./build.sh` again. |
| `another build of ReRead is running` | The update agent is building now. Wait for its notification, then run again. |
| `not installed: ReRead did not close` | Save or close what is open in ReRead, then run again. |

`./build.sh check` repeats the test round with the installed app.

### Where things are

| Path | What |
|---|---|
| `~/Applications/ReRead.app` | the app |
| `~/ReRead` | your documents, each in a folder with its versions, originals and PDFs |
| `~/Library/Caches/ReRead` | WordCraft's source and build files: several GB, growing with each update; safe to delete, the next build just takes longer |
| `~/Library/Application Support/ReRead` | ReRead's MCP server, the copy of the build files the update agent uses, the update log |
| `~/Library/LaunchAgents/com.alrevion.reread.update.plist` | the update agent |

### Remove

Your documents in `~/ReRead` stay.

```sh
launchctl bootout gui/$UID/com.alrevion.reread.update
rm ~/Library/LaunchAgents/com.alrevion.reread.update.plist
claude mcp remove -s user reread
rm -rf ~/Applications/ReRead.app ~/Library/Caches/ReRead ~/Library/Application\ Support/ReRead
```

Then delete the folder from step 4 (`~/Developer/ReRead`).

## Licence

ReRead's own files: MIT or Apache-2.0, at your option ([LICENSE-MIT](LICENSE-MIT),
[LICENSE-APACHE](LICENSE-APACHE)), like WordCraft's. The built app contains WordCraft, Copyright (c)
2026 ArtCraft Team and the WordCraft contributors; its licences, NOTICE and attribution ship inside
the app. ReRead does not use ArtCraft's name or marks: its About window says it is based on
WordCraft by the ArtCraft team, as WordCraft's brand terms allow.
