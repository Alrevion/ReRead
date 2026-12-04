# ReRead: plan

```
patch.py         every change to WordCraft's source, exact replacements
review_layout.rs a change on the page: was and now (copied into WordCraft's layout crate)
compare.rs       the bar over the page, the buttons under a change, versions (copied into its UI)
build.sh         build WordCraft at the tag in UPSTREAM as ReRead.app, test, install, register MCP; `update`, `check`
icon.swift       draws the icon
reread.py        control channel, versions, tracked edits, layout, MCP, `open`
design.py        carry accepted text into the original HTML design, print with Chrome
test_reread.py   logic checks; `live` runs a full round in a real window with an isolated profile
```

Done: open and create, comments, tracked edits with verification, versions, rules, layout, PDF,
designs, one app with its own name and icon, safe updates, changes shown on the page with
buttons per sentence, versions in the window, a newer copy as the next version.

Next, on the owner's feedback after real use: PDF and rules buttons inside the window, contents
page and captions.
