"""Every change ReRead makes to WordCraft's source: patch.py <checkout> <icon.png>.

Exact replacements, so an upstream change under one of them stops the build with its name
instead of applying somewhere wrong. Keep this list short."""
import subprocess
import sys
from pathlib import Path

CHANGES = [
    # saving never writes who wrote or last saved the document
    ("crates/engine/src/session/history.rs", "core.last_modified_by = self.author.clone();",
     "core.creator.clear();\n        core.last_modified_by.clear();"),
    # window title
    ("apps/wordcraft/src/main.rs", '.with_title("WordCraft")', '.with_title("ReRead")'),
    # ReRead always runs the control channel for Claude: still start on File › Home, where a file can be dropped
    ("apps/wordcraft/src/main.rs", "&& !sample && control_port.is_none() {", "&& !sample {"),
    # ⌘Q comes from the macOS menu, and winit ended the app at once: make it a close request, which
    # asks Save / Don't Save / Cancel about every unsaved document (winit is already in Cargo.lock)
    ("apps/wordcraft/Cargo.toml", "[target.'cfg(target_os = \"macos\")'.dependencies]\n",
     "[target.'cfg(target_os = \"macos\")'.dependencies]\nwinit = { version = \"0.30\", default-features = false }\n"),
    ("apps/wordcraft/src/main.rs", "    #[cfg(all(unix, not(target_os = \"macos\")))]\n    {\n        let (x11, why)",
     "    #[cfg(target_os = \"macos\")]\n    {\n        options.event_loop_builder = Some(Box::new(|b| {\n"
     "            use winit::platform::macos::EventLoopBuilderExtMacOS;\n"
     "            b.with_close_requested_on_terminate(true);\n        }));\n    }\n"
     "    #[cfg(all(unix, not(target_os = \"macos\")))]\n    {\n        let (x11, why)"),
    # on the page, a paragraph with tracked text changes shows its old version above or beside the
    # new one, with the document's formatting (review.rs); the screen only, output keeps review 0
    ("crates/layout/src/lib.rs", "pub mod wordart;\nmod work;\n",
     "pub mod wordart;\nmod work;\npub mod review;\npub use review::{review_generation, review_mode, set_review_mode};\n"),
    ("crates/layout/src/lib.rs", "    pub bookmark_error: Option<Arc<str>>,\n}\n",
     "    pub bookmark_error: Option<Arc<str>>,\n"
     "    /// ReRead: tracked text changes as the old and the new version, 1 above, 2 beside; 0 off.\n"
     "    pub review: u8,\n}\n"),
    ("crates/layout/src/flow.rs", "\nfn place_para_in_flow(ctx: &mut Ctx,", "\npub(crate) fn place_para_in_flow(ctx: &mut Ctx,"),
    ("crates/layout/src/flow.rs", "        return;\n    }\n    place_para_in_flow(ctx, pb, p, block, body_top);\n}\n",
     "        return;\n    }\n    if super::review::place(ctx, pb, p, block, body_top) {\n        return;\n    }\n"
     "    place_para_in_flow(ctx, pb, p, block, body_top);\n}\n"),
    ("crates/layout/src/cache.rs", "    opts.proof.hash(&mut h);\n", "    opts.proof.hash(&mut h);\n    opts.review.hash(&mut h);\n"),
    ("crates/engine/src/session/layout.rs", "            bookmark_error: None,\n        };",
     "            bookmark_error: None,\n"
     "            review: if self.view.show_markup { wordcraft_layout::review_mode() } else { 0 },\n        };"),
    ("crates/engine/src/session/layout.rs", "let rev = (self.rev, wordcraft_proof::dictionary_generation());",
     "let rev = (self.rev, wordcraft_proof::dictionary_generation() + wordcraft_layout::review_generation());"),
    # what goes with it (compare.rs): the bar over the page with the versions beside it, and under
    # each changed paragraph Accept / Reject / Comment for every changed sentence
    ("crates/ui-egui/src/lib.rs", "pub mod md_source;\n", "pub mod md_source;\npub mod compare;\n"),
    ("crates/ui-egui/src/app/frame.rs", "                    canvas::show(self, ui);\n",
     "                    crate::compare::bar(self, ui);\n                    canvas::show(self, ui);\n"),
    ("crates/ui-egui/src/canvas.rs", "        // Find › Reading Highlight. Its places are the document's, not the preview's.\n",
     "        crate::compare::on_page(app, ui, &layout, &|pi, x, y, w, h| {\n"
     "            let pr = rects.get(pi)?;\n"
     "            let scale = layout.pages.get(pi).map_or(geo.scale, |page| page_screen_scale(*pr, page, geo.scale));\n"
     "            Some((Rect::from_min_size(pos2(pr.min.x + x * scale, pr.min.y + y * scale), vec2(w * scale, h * scale)), scale))\n"
     "        });\n"
     "        // Find › Reading Highlight. Its places are the document's, not the preview's.\n"),
    # Comment, Accept and Reject on the bar that comes up over selected text
    ("crates/ui-egui/src/mini_toolbar.rs",
     'hover_small(ui, app, "justify", "Justify", "para.justify", align == A::Justify, preview_on_hover);\n',
     'hover_small(ui, app, "justify", "Justify", "para.justify", align == A::Justify, preview_on_hover);\n'
     '        sep(ui, t);\n'
     '        hover_small(ui, app, "newComment", "New Comment", "review.newComment", false, false);\n'
     '        hover_small(ui, app, "accept", "Accept", "review.accept", false, false);\n'
     '        hover_small(ui, app, "reject", "Reject", "review.reject", false, false);\n'),
    # upstream's updater would replace ReRead with plain WordCraft
    ("apps/wordcraft/src/main.rs", "app.set_startup_update_check(true);", "app.disable_self_update();"),
    ("crates/ui-egui/src/updates_ui.rs",
     "Updates are off in this window: WordCraft was started with another program's AppImage settings. "
     "Start WordCraft from its own menu entry to update it.",
     "ReRead updates from its own build script: ask Claude to update ReRead, or run build.sh update."),
    # the community buttons belong to upstream, not to a modified build
    ("crates/ui-egui/src/chrome.rs", "TitleBarFit::new(room, app.ui.show_discord, control_h)",
     "TitleBarFit::new(room, false, control_h)"),
    ("crates/ui-egui/src/chrome.rs", "if app.ui.show_discord {", "if false {"),
    ("crates/ui-egui/src/backstage.rs", "if app.ui.show_discord {", "if false {"),
    ("crates/ui-egui/src/ribbon/review.rs",
     '        big(ui, app, "discord", "Community\\nDiscord", "ui.discord", json!({}), false);\n', ""),
]


# the icon the running app puts in the Dock and in its own dialogs is compiled in
ICONS = [("assets/app-icon/wordcraft-macos-512.png", 512),
         ("assets/app-icon/hicolor/128x128/apps/ai.storyteller.wordcraft.png", 128)]


# ReRead's own source files, copied in beside WordCraft's
FILES = [("compare.rs", "crates/ui-egui/src/compare.rs"), ("review_layout.rs", "crates/layout/src/review.rs")]


def main(root, icon):
    for mine, there in FILES:
        (Path(root) / there).write_text((Path(__file__).parent / mine).read_text(encoding="utf-8"), encoding="utf-8")
    for name, size in ICONS:
        path = Path(root) / name
        if not path.is_file():
            sys.exit(f"patch.py: {name}: upstream moved its icon")
        subprocess.run(["sips", "-z", str(size), str(size), icon, "--out", str(path)], check=True, capture_output=True)
    for name, old, new in CHANGES:
        path = Path(root) / name
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            sys.exit(f"patch.py: {name}: expected exactly one `{old[:60]}`, found {text.count(old)}")
        path.write_text(text.replace(old, new), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
