//! ReRead's review on the page (patch.py copies it in). The layout shows every changed paragraph as
//! it was and as it is now, with the document's formatting (crates/layout/src/review.rs); this file
//! draws what goes with it: the bar over the page (how many sentences wait for a decision, Accept
//! all, Reject all, the two ways to show a change, the versions), and under each changed paragraph
//! a row of Accept / Reject / Comment for every changed sentence. Two versions are compared with
//! their formatting in a tab of their own, kept in the document's `.compare` folder.

use crate::WordApp;
use craft::theme::ControlSize;
use craft::ui::buttons::{Button, ToggleButton};
use craft::ui::contract::{Bind, Props as _, Show as _, TooltipSpec};
use egui::{Color32, RichText};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use wordcraft_doc::{Block, Document, Paragraph, Pos, StoryRef};
use wordcraft_layout::review::{ROW, ROWS_TOP, changed_sentences};

/// Where comparisons are kept, inside the document's folder.
const COMPARED: &str = ".compare";

#[derive(Clone, Default)]
struct Versions {
    open: bool,
    stamp: Option<std::time::SystemTime>,
    list: Vec<Version>,
    error: Option<String>,
}

#[derive(Clone)]
struct Version {
    stem: String,
    time: String,
    why: String,
}

fn folder(app: &WordApp) -> Option<PathBuf> {
    app.session.path.as_ref()?.parent().map(Path::to_path_buf)
}

/// A comparison's tab: read only.
fn compared(app: &WordApp) -> bool {
    folder(app).is_some_and(|d| d.file_name().is_some_and(|n| n == COMPARED))
}

/// The bar over the page; with the version list beside the page when it is open.
pub fn bar(app: &mut WordApp, ui: &mut egui::Ui) {
    let id = egui::Id::unique(("reread_versions", app.session.document_id()));
    let mut st: Versions = ui.ctx().data(|d| d.get_temp(id)).unwrap_or_default();
    let (dir, read_only) = (folder(app), compared(app));
    match dir.as_deref() {
        Some(d) if !read_only => load(d, &mut st),
        _ => st.list.clear(),
    }
    let (n, other) = waiting(&app.session.doc.body);
    if n + other == 0 && st.list.is_empty() && !read_only {
        return;
    }
    // The theme's colours, the ones WordCraft's buttons here have: since 0.20 its theme no longer
    // drives egui's own, which stay dark where the system names no appearance (#7975).
    let env = craft::ui::runtime::env::Env::of(ui);
    let c = &env.tokens.color;
    let [fill, ink, muted, line] = [c.surface.chrome, c.text.normal, c.text.muted, c.line.border].map(craft::ui::style::rgba_color);
    let mut act: Option<&str> = None;
    // (older version, newer version or None: the text now)
    let mut cmp: Option<(String, Option<String>)> = None;
    egui::Panel::top("reread_bar").frame(egui::Frame::NONE.fill(fill).inner_margin(egui::Margin::symmetric(12, 6))).show(ui, |ui| {
        themed(ui, ink, line);
        ui.horizontal_wrapped(|ui| {
            if read_only {
                ui.label(RichText::new(tr("Сравнение версий, только просмотр: красным — как было, зелёным — как стало", "Comparing versions, read only: red is how it was, green is how it is now")).strong().color(ink));
            } else if n + other == 0 {
                ui.label(tr("Правок нет", "No changes"));
            } else {
                ui.label(RichText::new(waiting_label(n, other, ru())).strong().color(ink));
                if button(tr("Принять все", "Accept all"), "reread-accept-all", "", ui) {
                    act = Some("review.acceptAll");
                }
                if button(tr("Отклонить все", "Reject all"), "reread-reject-all", "", ui) {
                    act = Some("review.rejectAll");
                }
            }
            if n > 0 || read_only {
                ui.separator();
                let mode = wordcraft_layout::review_mode();
                let (mut above, mut beside) = (mode == 1, mode == 2);
                toggle(tr("Столбиком", "Stacked"), "reread-above", tr("Как было — сверху, как стало — снизу", "How it was above, how it is now below"), &mut above, ui);
                toggle(tr("Рядом", "Side by side"), "reread-beside", tr("Как было — слева, как стало — справа", "How it was on the left, how it is now on the right"), &mut beside, ui);
                // a press on the mode already shown leaves it on
                if above && mode != 1 {
                    wordcraft_layout::set_review_mode(1);
                } else if beside && mode != 2 {
                    wordcraft_layout::set_review_mode(2);
                }
            }
            if !st.list.is_empty() {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let name = format!("{} ({})", tr("Версии", "Versions"), st.list.len());
                    toggle(&name, "reread-versions", "", &mut st.open, ui);
                });
            }
        });
    });
    if st.open && !st.list.is_empty() {
        let frame = egui::Frame::side_top_panel(ui.style()).fill(fill);
        egui::Panel::right("reread_version_list").frame(frame).resizable(false).exact_size(300.0).show(ui, |ui| {
            themed(ui, ink, line);
            ui.add_space(6.0);
            ui.heading(tr("Версии", "Versions"));
            ui.label(RichText::new(tr("Каждая версия — текст после правки. Сравнение открывается в отдельном окне, с оформлением.", "Each version is the text after an edit. A comparison opens in a window of its own, with the formatting.")).color(muted));
            if let Some(e) = &st.error {
                ui.colored_label(Color32::from_rgb(200, 40, 40), e);
            }
            ui.add_space(6.0);
            egui::ScrollArea::vertical().show(ui, |ui| {
                for (k, v) in st.list.iter().enumerate().rev() {
                    egui::Frame::NONE.stroke(egui::Stroke::new(1.0, line)).corner_radius(6).inner_margin(8).show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&v.stem).strong().color(ink));
                            ui.label(RichText::new(when(&v.time, ru())).color(muted));
                        });
                        ui.label(why(&v.why, ru()));
                        ui.horizontal(|ui| {
                            if k > 0 && button(tr("Что изменилось", "What changed"), ("reread-changed", k), tr("Эта версия против предыдущей", "This version against the one before"), ui) {
                                cmp = Some((st.list[k - 1].stem.clone(), Some(v.stem.clone())));
                            }
                            if button(tr("Сравнить с текущим", "Compare with now"), ("reread-vs-now", k), tr("Эта версия против текста сейчас", "This version against the text now"), ui) {
                                cmp = Some((v.stem.clone(), None));
                            }
                        });
                    });
                    ui.add_space(6.0);
                }
            });
        });
    }
    if let Some(cmd) = act {
        let _ = app.run(cmd, json!({}));
    }
    if let (Some((old, new)), Some(d)) = (cmp, dir.as_deref()) {
        st.error = compare(app, d, &old, new.as_deref()).err().map(|e| format!("{} {e}", tr("Не получилось сравнить:", "Couldn't compare:")));
    }
    ui.ctx().data_mut(|d| d.insert_temp(id, st));
}

/// ReRead's own words follow the interface language: Russian, or English for every other.
fn ru() -> bool {
    crate::i18n::current().code().starts_with("ru")
}

fn tr(ru_text: &'static str, en_text: &'static str) -> &'static str {
    tr_in(ru(), ru_text, en_text)
}

fn tr_in(ru: bool, ru_text: &'static str, en_text: &'static str) -> &'static str {
    if ru { ru_text } else { en_text }
}

/// egui's own text and lines in the theme's colours (strong text keeps egui's: give it `ink`).
fn themed(ui: &mut egui::Ui, ink: Color32, line: Color32) {
    let v = ui.visuals_mut();
    v.override_text_color = Some(ink);
    v.widgets.noninteractive.bg_stroke.color = line;
}

/// A small button of WordCraft's own kind: since 0.20 WordCraft's widgets lie over a plain egui
/// button in the window and take its presses.
fn button(name: &str, salt: impl egui::AsIdSalt, tip: &str, ui: &mut egui::Ui) -> bool {
    let b = Button::new(name.to_string()).id_salt(salt).size(ControlSize::Sm);
    let b = if tip.is_empty() { b } else { b.tooltip(TooltipSpec::new(tip.to_string())) };
    b.show(ui).clicked()
}

/// The same for a button that stays on or off.
fn toggle(name: &str, salt: &str, tip: &str, on: &mut bool, ui: &mut egui::Ui) {
    let b = ToggleButton::new(name.to_string(), Bind::bound(on)).id_salt(salt).size(ControlSize::Sm);
    let b = if tip.is_empty() { b } else { b.tooltip(TooltipSpec::new(tip.to_string())) };
    let _ = b.show(ui);
}

/// Under each changed paragraph's new version, in the room the layout left there: Accept, Reject
/// and Comment for every changed sentence. The canvas calls it once the pages are drawn; `screen`
/// turns a place on page `pi` (points) into the window's, with that page's scale.
pub fn on_page(
    app: &mut WordApp,
    ui: &mut egui::Ui,
    layout: &wordcraft_layout::DocLayout,
    screen: &dyn Fn(usize, f32, f32, f32, f32) -> Option<(egui::Rect, f32)>,
) {
    if wordcraft_layout::review_mode() == 0 || !app.session.view.show_markup || compared(app) {
        return;
    }
    let (view, hover, hint) = (ui.clip_rect(), ui.input(|i| i.pointer.hover_pos()), app.session.page_hint);
    let doc = &app.session.doc;
    // (sentence start, end, row on screen, label, scale)
    let mut rows: Vec<(Value, Value, egui::Rect, String, f32)> = Vec::new();
    let mut lit: Vec<egui::Rect> = Vec::new();
    for (i, b) in doc.body.iter().enumerate() {
        let Block::Para(p) = &**b else { continue };
        let changed = changed_sentences(p);
        if changed.is_empty() {
            continue;
        }
        let path = wordcraft_doc::Path(vec![i as u32]);
        let at = |off| Pos { story: StoryRef::Body, path: path.clone(), off };
        let rects = layout.selection_rects(doc, &at(0), &at(p.text.len()), hint);
        // The new version's last page and its bottom there; nothing of it shown: its caret.
        let spot = match rects.iter().map(|r| r.0).max() {
            Some(pi) => {
                let on: Vec<_> = rects.iter().filter(|r| r.0 == pi).map(|r| r.1).collect();
                let left = on.iter().map(|r| r.x).fold(f32::MAX, f32::min);
                let right = on.iter().map(|r| r.x + r.w).fold(f32::MIN, f32::max);
                Some((pi, left, on.iter().map(|r| r.y + r.h).fold(f32::MIN, f32::max), right))
            }
            None => layout.caret_on(&at(0), hint).map(|c| (c.page, c.x, c.top + c.height, c.x)),
        };
        let Some((pi, mut left, bottom, right)) = spot else { continue };
        // The rows start at the text's left edge, not at a first line's indent.
        if let Some(&(pg, k)) = layout.index.get(&(StoryRef::Body, path.clone())).and_then(|v| v.last())
            && pg == pi
            && let Some(wordcraft_layout::Placed::Lines { x, para, .. }) = layout.pages.get(pg).and_then(|page| page.items.get(k))
        {
            left = x + para.rp.indent_left;
        }
        // A tracked paragraph mark goes with a changed sentence: the last one takes this
        // paragraph's (a paragraph removed or joined), the first one the mark before it when that
        // paragraph has no change of its own (a paragraph added after it).
        let mark = (p.mark.ins.is_some() || p.mark.del.is_some()) && matches!(doc.body.get(i + 1).map(|b| &**b), Some(Block::Para(_)));
        let lead = i.checked_sub(1).and_then(|h| match doc.body.get(h).map(|b| &**b) {
            Some(Block::Para(q)) if (q.mark.ins.is_some() || q.mark.del.is_some()) && changed_sentences(q).is_empty() => Some(place(h, q.text.len())),
            _ => None,
        });
        for (k, &(a, z)) in changed.iter().enumerate() {
            let Some((r, scale)) = screen(pi, left, bottom + ROWS_TOP + k as f32 * ROW, (right - left).max(230.0), ROW) else { continue };
            if !view.contains_rect(r) {
                continue;
            }
            if hover.is_some_and(|h| r.contains(h)) {
                lit.extend(layout.selection_rects(doc, &at(a), &at(z), hint).iter().filter_map(|(pj, q)| screen(*pj, q.x, q.y, q.w, q.h)).map(|s| s.0));
            }
            let start = match (&lead, k) {
                (Some(s), 0) => s.clone(),
                _ => place(i, a),
            };
            let end = if z == p.text.len() && mark { place(i + 1, 0) } else { place(i, z) };
            rows.push((start, end, r, label(p, a, z, changed.len()), scale));
        }
    }
    let t = ui.visuals().clone();
    for r in lit {
        ui.painter().rect_filled(r, 2.0, t.selection.bg_fill.gamma_multiply(0.22));
    }
    let mut act: Option<(&str, Value, Value)> = None;
    let ctx = ui.ctx().clone();
    for (k, (a, z, r, text, scale)) in rows.into_iter().enumerate() {
        // Each row is a layer of its own over the page: egui gives a press to the topmost layer under the
        // pointer, and craft leaves a press on a widget it does not know to egui. On the page's own layer
        // WordCraft's widgets lie over plain egui buttons and take their presses (0.20).
        egui::Area::new(egui::Id::unique(("reread_row", k))).order(egui::Order::Middle).fixed_pos(r.min).constrain(false).sense(egui::Sense::hover()).show(&ctx, |ui| {
            ui.set_clip_rect(view);
            ui.allocate_ui_with_layout(r.size(), egui::Layout::left_to_right(egui::Align::Center), |ui| {
                ui.spacing_mut().item_spacing.x = 4.0 * scale;
                let size = 10.5 * scale;
                let button = |label: &str, fill: Color32, color: Color32| {
                    egui::Button::new(RichText::new(label).size(size).color(color)).fill(fill).min_size(egui::vec2(0.0, (ROW - 6.0) * scale))
                };
                if ui.add(button(tr("Принять", "Accept"), Color32::from_rgb(220, 245, 226), Color32::from_rgb(25, 105, 45))).on_hover_text(tr("Принять правку в этом предложении", "Accept the change in this sentence")).clicked() {
                    act = Some(("review.accept", a.clone(), z.clone()));
                }
                if ui.add(button(tr("Отклонить", "Reject"), Color32::from_rgb(253, 228, 225), Color32::from_rgb(165, 35, 25))).on_hover_text(tr("Вернуть это предложение как было", "Put this sentence back as it was")).clicked() {
                    act = Some(("review.reject", a.clone(), z.clone()));
                }
                if ui.add(button(tr("Комментарий", "Comment"), Color32::from_rgb(238, 238, 238), Color32::from_rgb(40, 40, 40))).on_hover_text(tr("Написать, что не так в этом предложении", "Say what is wrong with this sentence")).clicked() {
                    act = Some(("review.newComment", a.clone(), z.clone()));
                }
                // which sentence, when there is room for some of it
                if !text.is_empty() && ui.available_width() > 90.0 * scale {
                    ui.add(egui::Label::new(RichText::new(text.as_str()).size(size).color(Color32::from_rgb(110, 110, 110))).truncate());
                }
            });
        });
    }
    if let Some((cmd, a, z)) = act {
        let _ = app.run("select.range", json!({"anchor": a, "focus": z}));
        let _ = app.run(cmd, json!({}));
        // no selection left behind (its formatting bar would cover the rows above)
        let _ = app.run("caret.set", json!({"pos": a}));
    }
}

fn place(block: usize, off: usize) -> Value {
    json!({"story": "body", "path": [block], "off": off})
}

/// The sentence as it reads now, for its row when the paragraph has several changed ones.
fn label(p: &Paragraph, a: usize, z: usize, n: usize) -> String {
    if n < 2 {
        return String::new();
    }
    let (mut s, mut at) = (String::new(), 0);
    for r in &p.runs {
        let (x, y) = (at.max(a), (at + r.len).min(z));
        if x < y && r.props.del.is_none() {
            s.extend(p.text.get(x..y).unwrap_or("").chars().filter(|&c| c != '\u{FFFC}'));
        }
        at += r.len;
    }
    match (s.trim(), ru()) {
        ("", ru) => tr_in(ru, "(предложение удалено)", "(sentence removed)").into(),
        (s, true) => format!("«{s}»"),
        (s, false) => format!("“{s}”"),
    }
}

/// Changed sentences, and paragraphs with other changes only: formatting, or a paragraph mark
/// that no changed sentence takes with it (see `on_page`).
fn waiting<B: std::ops::Deref<Target = Block>>(blocks: &[B]) -> (usize, usize) {
    let (mut n, mut other) = (0, 0);
    for (i, b) in blocks.iter().enumerate() {
        match &**b {
            Block::Para(p) => {
                let k = changed_sentences(p).len();
                let next = matches!(blocks.get(i + 1).map(|b| &**b), Some(Block::Para(q)) if !changed_sentences(q).is_empty());
                let mark = (p.mark.ins.is_some() || p.mark.del.is_some()) && !next;
                let formatting = p.props.fmt_change.is_some() || p.mark.fmt_change.is_some() || p.runs.iter().any(|r| r.props.fmt_change.is_some());
                n += k;
                other += usize::from(k == 0 && (mark || formatting));
            }
            Block::Table(t) => {
                for c in t.rows.iter().flat_map(|r| &r.cells) {
                    let (a, b) = waiting(&c.blocks);
                    (n, other) = (n + a, other + b);
                }
            }
        }
    }
    (n, other)
}

fn waiting_label(n: usize, other: usize, ru: bool) -> String {
    let others = tr_in(ru, "другие правки (оформление, абзацы)", "other changes (formatting, paragraphs)");
    let what = match (n, other, ru) {
        (0, _, true) => "Другие правки (оформление, абзацы)".to_string(),
        (0, _, false) => "Other changes (formatting, paragraphs)".to_string(),
        (n, o, _) => {
            let rest = if o > 0 { format!(" {} {others}", tr_in(ru, "и", "and")) } else { String::new() };
            let sentences = match ru {
                true if n % 10 == 1 && n % 100 != 11 => "предложении",
                true => "предложениях",
                false if n == 1 => "sentence",
                false => "sentences",
            };
            format!("{} {n} {sentences}{rest}", tr_in(ru, "Правки в", "Changes in"))
        }
    };
    format!("{what}: {}", tr_in(ru, "примите или отклоните", "accept or reject them"))
}

/// Versions from `history.jsonl`, read again when it changes.
fn load(dir: &Path, st: &mut Versions) {
    let log = dir.join("history.jsonl");
    let stamp = std::fs::metadata(&log).and_then(|m| m.modified()).ok();
    if stamp.is_some() && stamp == st.stamp {
        return;
    }
    st.stamp = stamp;
    st.list = std::fs::read_to_string(&log)
        .unwrap_or_default()
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter_map(|v| {
            let s = |k: &str| v.get(k).and_then(Value::as_str).unwrap_or("").to_string();
            Some(Version { stem: v.get("version")?.as_str()?.to_string(), time: s("time"), why: s("why") })
        })
        .filter(|v| dir.join("versions").join(format!("{}.docx", v.stem)).is_file())
        .collect();
}

/// "2026-12-03 14:20:11" → "03.12 14:20", or "2026-12-03 14:20" in English.
fn when(time: &str, ru: bool) -> String {
    match (time.get(5..7), time.get(8..10), time.get(11..16)) {
        (Some(m), Some(d), Some(hm)) if ru => format!("{d}.{m} {hm}"),
        _ => time.get(..16).unwrap_or(time).to_string(),
    }
}

/// Why a version appeared, as reread.py wrote it.
fn why(w: &str, ru: bool) -> String {
    match w {
        "state before Claude's edit" | "read" | "compare" | "export" => tr_in(ru, "Ваши правки", "Your edits").into(),
        "adopted from the open window" => tr_in(ru, "Взят из открытого окна", "Taken from the open window").into(),
        _ if w.starts_with("opened ") => format!("{} {}", tr_in(ru, "Открыт файл", "Opened"), &w[7..]),
        _ if w.starts_with("new copy ") => format!("{} {}", tr_in(ru, "Новая копия файла:", "New copy of the file:"), &w[9..]),
        _ => format!("Claude: {w}"),
    }
}

/// Opens, in a tab of its own, version `old` against version `new` (None: the text now), the
/// changes of each accepted first, so only what differs between the two shows.
fn compare(app: &mut WordApp, dir: &Path, old: &str, new: Option<&str>) -> Result<(), String> {
    let version = |stem: &str| wordcraft_engine::io::open_path(&dir.join("versions").join(format!("{stem}.docx")));
    let (after, name) = match new {
        Some(v) => (version(v)?, format!("{} {v}", tr("Что изменилось в", "What changed in"))),
        None => (app.session.doc.clone(), format!("{old} {} {}", tr("против текущего", "against now"), chrono::Local::now().format("%H-%M-%S"))),
    };
    let to = dir.join(COMPARED);
    std::fs::create_dir_all(&to).map_err(|e| e.to_string())?;
    let revised = to.join(".revised.docx");
    wordcraft_engine::io::save_path(&revised, &accepted(after)?)?;
    let mut s = wordcraft_engine::Session::new(accepted(version(old)?)?);
    let done = s.run("review.compare", &json!({"path": revised, "author": "ReRead"})).map_err(|e| e.to_string());
    let _ = std::fs::remove_file(&revised);
    done?;
    let out = to.join(format!("{name}.docx"));
    wordcraft_engine::io::save_path(&out, &s.doc)?;
    app.run("file.open", json!({"path": out})).map(|_| ())
}

fn accepted(doc: Document) -> Result<Document, String> {
    let mut s = wordcraft_engine::Session::new(doc);
    s.run("review.acceptAll", &json!({})).map_err(|e| e.to_string())?;
    Ok(s.doc)
}

#[cfg(test)]
mod tests {
    #[test]
    fn labels_read_right() {
        assert_eq!(super::waiting_label(1, 0, true), "Правки в 1 предложении: примите или отклоните");
        assert_eq!(super::waiting_label(3, 1, true), "Правки в 3 предложениях и другие правки (оформление, абзацы): примите или отклоните");
        assert_eq!(super::waiting_label(0, 2, true), "Другие правки (оформление, абзацы): примите или отклоните");
        assert_eq!(super::waiting_label(1, 0, false), "Changes in 1 sentence: accept or reject them");
        assert_eq!(super::waiting_label(3, 1, false), "Changes in 3 sentences and other changes (formatting, paragraphs): accept or reject them");
        assert_eq!(super::when("2026-12-03 14:20:11", true), "03.12 14:20");
        assert_eq!(super::when("2026-12-03 14:20:11", false), "2026-12-03 14:20");
        assert_eq!(super::why("state before Claude's edit", true), "Ваши правки");
        assert_eq!(super::why("opened a.docx", false), "Opened a.docx");
    }
}
