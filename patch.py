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
    ("apps/wordcraft/src/main.rs",
     ".with_title(wordcraft_ui_egui::os_window::name_for(wordcraft_ui_egui::os_window::identity()))",
     '.with_title("ReRead")'),
    # and each window's title (not `name_for` itself: it also names the settings folder ReRead shares with WordCraft)
    ("crates/ui-egui/src/windows.rs", "channel_title(name, dirty, crate::os_window::name_for(crate::os_window::identity()))",
     'channel_title(name, dirty, "ReRead")'),
    ("crates/ui-egui/src/windows.rs", "return crate::os_window::name_for(crate::os_window::identity()).to_string();",
     'return "ReRead".to_string();'),
    ("crates/ui-egui/src/windows.rs", "None => crate::os_window::name_for(crate::os_window::identity()).to_string(),",
     'None => "ReRead".to_string(),'),
    # ReRead always runs the control channel for Claude: still start on File › Home, where a file can be dropped
    ("apps/wordcraft/src/main.rs", "&& !sample && control.port.is_none() {", "&& !sample {"),
    # (⌘Q asks about unsaved documents upstream since 0.20: its native menu runs ui.quit)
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
    ("crates/engine/src/session/layout.rs", "            bookmark_error: None,\n            ..revisions\n        };",
     "            bookmark_error: None,\n"
     "            review: if self.view.show_markup { wordcraft_layout::review_mode() } else { 0 },\n"
     "            ..revisions\n        };"),
    ("crates/engine/src/session/layout.rs", "let rev = (self.rev, wordcraft_proof::dictionary_generation());",
     "let rev = (self.rev, wordcraft_proof::dictionary_generation() + wordcraft_layout::review_generation());"),
    # what goes with it (compare.rs): the bar over the page with the versions beside it, and under
    # each changed paragraph Accept / Reject / Comment for every changed sentence
    ("crates/ui-egui/src/lib.rs", "pub mod md_source;\n", "pub mod md_source;\npub mod compare;\n"),
    ("crates/ui-egui/src/app/frame.rs", "                        canvas::show(app, ui);\n",
     "                        crate::compare::bar(app, ui);\n                        canvas::show(app, ui);\n"),
    # the rows, once the page view has placed the pages (compare.rs puts each in a layer over the page)
    ("crates/ui-egui/src/canvas.rs", "    balloons::balloons(app, ui, &out, layout);\n",
     "    balloons::balloons(app, ui, &out, layout);\n"
     "    {\n"
     "        let mut ui = ui.new_child(egui::UiBuilder::new().max_rect(view_rect));\n"
     "        ui.set_clip_rect(view_rect.intersect(ui.clip_rect()));\n"
     "        crate::compare::on_page(app, &mut ui, layout, &|pi, x, y, w, h| {\n"
     "            let p = out.pages.iter().find(|p| p.page == pi)?;\n"
     "            let s = p.scale as f32;\n"
     "            Some((Rect::from_min_size(p.to_screen(Point::new(f64::from(x), f64::from(y))), vec2(w * s, h * s)), s))\n"
     "        });\n"
     "    }\n"),
    # Comment, Accept and Reject on the bar that comes up over selected text
    ("crates/ui-egui/src/mini_toolbar.rs",
     "                        toggle(ui, app, id, icon, align == a, preview);\n                    }\n",
     "                        toggle(ui, app, id, icon, align == a, preview);\n                    }\n"
     "                    let _ = Divider::vertical().show(ui);\n"
     "                    for (id, icon) in [(\"review.newComment\", \"newComment\"), (\"review.accept\", \"accept\"), (\"review.reject\", \"reject\")] {\n"
     "                        toggle(ui, app, id, icon, false, false);\n"
     "                    }\n"),
    # upstream's updater would replace ReRead with plain WordCraft
    ("apps/wordcraft/src/main.rs", "app.set_startup_update_check(true);", "app.disable_self_update();"),
    ("crates/ui-egui/src/updates_ui.rs",
     '"Updates are off in this window: WordCraft was started with another program\'s AppImage settings. '
     'Start WordCraft from its own menu entry to update it."',
     'if crate::i18n::current().code().starts_with("ru") { "ReRead обновляется своим скриптом сборки: попросите Claude обновить ReRead '
     'или запустите build.sh update." } else { "ReRead updates from its own build script: ask Claude to update ReRead, or run build.sh update." }'),
    # the community buttons belong to upstream, not to a modified build
    ("crates/ui-egui/src/backstage.rs", "let show_discord = app.ui.show_discord;", "let show_discord = false;"),
    ("crates/ui-egui/src/chrome/title_bar.rs", "if app.ui.show_discord {", "if false {"),
    ("crates/ui-egui/src/ribbon/review.rs",
     '        Button::command(CommandRef::new("ui.discord"))\n'
     '            .label(tl!("Community\\nDiscord").to_string())\n'
     '            .icon(IconId::new("discord"))\n'
     '            .arrangement(Arrangement::Stacked)\n'
     '            .show(ui);\n', ""),
    ("crates/ui-egui/src/keytips.rs", 'c("Community Discord", "ui.discord"), ', ""),
    # WordCraft's brand terms: a modified version shows neither ArtCraft's name nor its links, and may say
    # in plain text that it is based on WordCraft by the ArtCraft team (docs/brand/LICENSE-brand.txt);
    # the copyright line stays
    ("crates/ui-egui/src/credits.rs",
     '                tl!("WordCraft").to_string(),\n'
     '                tl!("A free, open-source word processor written from scratch in Rust.\\nPart of the Crafting Apps from the ArtCraft team.")\n'
     '                    .to_string(),\n',
     '                "ReRead".to_string(),\n'
     '                if crate::i18n::current().code().starts_with("ru") { "Проверка договоров и предложений с Claude.\\nОснован на WordCraft от команды ArtCraft." }\n'
     '                else { "Review contracts and proposals with Claude.\\nBased on WordCraft by the ArtCraft team." }.to_string(),\n'),
    ("crates/ui-egui/src/credits.rs",
     '            AboutLink::new(tl!("getartcraft.com/apps/wordcraft").to_string(), "https://getartcraft.com/apps/wordcraft"),\n'
     '            AboutLink::new(tl!("Join us on Discord: discord.gg/artcraft").to_string(), "https://discord.gg/artcraft"),\n'
     '            AboutLink::new(tl!("Source code: github.com/storytold/wordcraft").to_string(), "https://github.com/storytold/wordcraft"),\n',
     '            AboutLink::new(if crate::i18n::current().code().starts_with("ru") { "Исходный код: github.com/Alrevion/ReRead" } else { "Source code: github.com/Alrevion/ReRead" }\n'
     '                .to_string(), "https://github.com/Alrevion/ReRead"),\n'
     '            AboutLink::new("WordCraft: github.com/storytold/wordcraft".to_string(), "https://github.com/storytold/wordcraft"),\n'),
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
