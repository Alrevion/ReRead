//! ReRead: on screen, a body paragraph with tracked insertions or deletions shows its old version
//! too, the way code review tools show a change ([`LayoutOptions::review`]): 1 the old version
//! above the new one, 2 beside it. The old copy is only drawn (lines in [`DECOR_STORY`], which hit
//! testing and the caret skip); the new one is the paragraph itself with its deletions left out,
//! so the caret, selection and typing work as usual. The changed words are shaded in both.
//! Output (PDF, print, page images) leaves `review` at 0. Not WordCraft's: patch.py copies it in.

use std::sync::atomic::{AtomicU64, AtomicU8, Ordering};

use wordcraft_doc::para::{OBJ, Run};
use wordcraft_doc::{Paragraph, Path, Rgb, StoryRef};

use super::ctx::Ctx;
use super::flow::place_para_in_flow;
use super::page::PageBuilder;
use super::placed::Placed;
use super::{DECOR_STORY, HideDeleted, ViewMode};

static MODE: AtomicU8 = AtomicU8::new(1);
static GENERATION: AtomicU64 = AtomicU64::new(0);

/// The review the editor's layout shows: 0 none, 1 the old version above the new, 2 beside it.
pub fn review_mode() -> u8 {
    MODE.load(Ordering::Relaxed)
}

/// Every open document lays itself out again when the mode changes (the session compares this).
pub fn set_review_mode(mode: u8) {
    if MODE.swap(mode.min(2), Ordering::Relaxed) != mode.min(2) {
        GENERATION.fetch_add(1, Ordering::Relaxed);
    }
}

/// Goes up each time the mode changes.
pub fn review_generation() -> u64 {
    GENERATION.load(Ordering::Relaxed)
}

pub const OLD_BG: Rgb = Rgb(0xFF, 0xEE, 0xEC);
pub const OLD_MARK: Rgb = Rgb(0xFF, 0xC1, 0xBA);
pub const NEW_BG: Rgb = Rgb(0xE9, 0xFA, 0xED);
pub const NEW_MARK: Rgb = Rgb(0xA9, 0xEC, 0xB8);
/// The copies' cache revisions, apart from every paragraph's own (a counter from 1), so the
/// paragraph cache never gives one of them for another.
const OLD_REV: u64 = 1 << 63;
const NEW_REV: u64 = 1 << 62;
/// Between the old and the new version side by side, points.
const GAP: f32 = 14.0;
/// Under the new version ReRead's window draws a row of Accept / Reject / Comment for each changed
/// sentence: the layout leaves this much room, points (`ROWS_TOP` above the first row).
pub const ROW: f32 = 22.0;
pub const ROWS_TOP: f32 = 4.0;

/// Places body paragraph `p` (block `block`) as its old and new version when the review is on and
/// it has tracked text changes; false when the caller places it as usual.
pub(crate) fn place(ctx: &mut Ctx, pb: &mut PageBuilder, p: &Paragraph, block: usize, body_top: f32) -> bool {
    if ctx.opts.review == 0 || ctx.boxes.inside() || ctx.opts.view == ViewMode::Outline {
        return false;
    }
    let Some((old, mut new)) = copies(p) else { return false };
    let rp = ctx.doc.styles.resolve_para(&p.props);
    new.props.space_after = Some(rp.space_after + ROWS_TOP + ROW * changed_sentences(p).len() as f32);
    new.props.space_after_auto = Some(false);
    let Some(mut old) = old else {
        place_new(ctx, pb, &new, block, body_top);
        return true;
    };
    let side = ctx.opts.review == 2 && !pb.web;
    let half = (pb.col_w() - rp.indent_left - rp.indent_right - GAP) / 2.0;
    // One page break, before the old version.
    new.props.page_break_before = Some(false);
    new.props.space_before = Some(if side { rp.space_before } else { 3.0 });
    new.props.space_before_auto = Some(false);
    if side {
        if rp.page_break_before && !pb.at_page_top() && !pb.web {
            pb.new_page(block, body_top);
        }
        old.props.page_break_before = Some(false);
        old.props.indent_right = Some(rp.indent_right + half + GAP);
    } else {
        // The two read as one: no gap between them, and they start on the same page.
        old.props.space_after = Some(0.0);
        old.props.space_after_auto = Some(false);
        old.props.keep_next = Some(true);
    }
    let (counters, eq) = (ctx.counters.clone(), ctx.eq_count);
    let from = pb.pages.len().saturating_sub(1);
    let (y0, prev, bottom0, col) = (pb.y, pb.prev.clone(), pb.content_bottom, pb.col);
    place_para_in_flow(ctx, pb, &old, block, body_top);
    // The new version counts the list number and equations once.
    (ctx.counters, ctx.eq_count) = (counters, eq);
    retag(pb, from, block);
    if side && pb.pages.len().saturating_sub(1) == from && pb.col == col {
        let (y1, bottom1) = (pb.y, pb.content_bottom);
        (pb.y, pb.prev, pb.content_bottom) = (y0, prev, bottom0);
        let mut beside = new.clone();
        beside.props.indent_left = Some(rp.indent_left + half + GAP);
        place_new(ctx, pb, &beside, block, body_top);
        if pb.pages.len().saturating_sub(1) == from && pb.col == col {
            pb.y = pb.y.max(y1);
            pb.content_bottom = pb.content_bottom.max(bottom1);
            if let Some(end) = pb.para_end.as_mut() {
                end.2 = end.2.max(y1);
            }
        }
        return true;
    }
    // Side by side, an old version that ran onto the next page: the new one goes under it.
    place_new(ctx, pb, &new, block, body_top);
    true
}

/// The new version, its deletions left out.
fn place_new(ctx: &mut Ctx, pb: &mut PageBuilder, new: &Paragraph, block: usize, body_top: f32) {
    let kept = std::mem::replace(&mut ctx.hide_deleted, HideDeleted::ALL);
    place_para_in_flow(ctx, pb, new, block, body_top);
    ctx.hide_deleted = kept;
}

/// The old version's lines, placed from page `from` on, become drawing only.
fn retag(pb: &mut PageBuilder, from: usize, block: usize) {
    let own = Path::top(block);
    for page in pb.pages.iter_mut().skip(from) {
        for it in &mut page.items {
            if let Placed::Lines { story, path, .. } = it
                && *story == StoryRef::Body
                && *path == own
            {
                *story = DECOR_STORY;
                *path = Path(Vec::new());
            }
        }
    }
}

/// The old version of `p` (its unchanged and deleted text, the deleted shaded; none when all of it
/// is new) and the new one to lay out in its place (the inserted text shaded; the deletions are
/// left for the caller to hide), when `p` has tracked insertions or deletions.
pub(crate) fn copies(p: &Paragraph) -> Option<(Option<Paragraph>, Paragraph)> {
    if !p.runs.iter().any(|r| r.props.ins.is_some() || r.props.del.is_some()) {
        return None;
    }
    let mut old = Paragraph { text: String::new(), runs: Vec::new(), objects: Vec::new(), section: None, ..p.clone() };
    old.rev = p.rev | OLD_REV;
    let mut new = p.clone();
    new.rev = p.rev | NEW_REV;
    let (mut was, mut now) = (false, false);
    let mut at = 0;
    for (i, r) in p.runs.iter().enumerate() {
        let end = (at + r.len).min(p.text.len());
        let piece = p.text.get(at..end).unwrap_or("");
        at = end;
        let (ins, del) = (r.props.ins.is_some(), r.props.del.is_some());
        if !ins {
            // Pictures, notes and fields stay with the paragraph itself.
            let text: String = piece.chars().filter(|&c| c != OBJ).collect();
            if !text.is_empty() {
                let mut props = r.props.clone();
                (props.ins, props.del, props.fmt_change) = (None, None, None);
                if del {
                    props.shading = Some(OLD_MARK);
                }
                was |= !text.trim().is_empty();
                old.runs.push(Run { len: text.len(), props });
                old.text.push_str(&text);
            }
        }
        if !del {
            now |= piece.chars().any(|c| !c.is_whitespace());
        }
        if ins && let Some(run) = new.runs.get_mut(i) {
            run.props.ins = None;
            run.props.shading = Some(NEW_MARK);
        }
    }
    (old.mark.ins, old.mark.del, old.mark.fmt_change, old.props.fmt_change) = (None, None, None, None);
    (new.mark.ins, new.mark.del) = (None, None);
    if was {
        old.props.shading = Some(OLD_BG);
    }
    if now {
        new.props.shading = Some(NEW_BG);
    }
    Some((was.then_some(old), new))
}

/// The byte ranges of `p`'s sentences that have tracked insertions or deletions, in order.
pub fn changed_sentences(p: &Paragraph) -> Vec<(usize, usize)> {
    let mut changed = Vec::new();
    let mut at = 0;
    for r in &p.runs {
        if r.props.ins.is_some() || r.props.del.is_some() {
            changed.push((at, at + r.len));
        }
        at += r.len;
    }
    if changed.is_empty() {
        return changed;
    }
    sentences(&p.text).into_iter().filter(|&(a, b)| changed.iter().any(|&(s, e)| s < b && a < e)).collect()
}

/// The sentences of `text` as byte ranges that cover it, each with the spaces after it.
/// ponytail: a sentence ends at . ! ? … (closing quotes and brackets included) followed by a space
/// and a capital letter or an opening quote or dash; a full stop after a number or a lone letter
/// (4.4., т. е., г.) does not end one. Abbreviations like «им. Ленина» still split.
pub fn sentences(text: &str) -> Vec<(usize, usize)> {
    let cs: Vec<(usize, char)> = text.char_indices().collect();
    let (mut out, mut start, mut k) = (Vec::new(), 0, 0);
    while k < cs.len() {
        let c = cs[k].1;
        if !matches!(c, '.' | '!' | '?' | '…') {
            k += 1;
            continue;
        }
        let mut b = k;
        while b > 0 && cs[b - 1].1.is_alphanumeric() {
            b -= 1;
        }
        let word = &cs[b..k];
        let ends = c != '.' || (word.len() > 1 && !word.iter().any(|w| w.1.is_ascii_digit()));
        let mut e = k + 1;
        while e < cs.len() && matches!(cs[e].1, '.' | '!' | '?' | '…' | '»' | '"' | '”' | ')' | '\'') {
            e += 1;
        }
        let mut s = e;
        while s < cs.len() && cs[s].1.is_whitespace() {
            s += 1;
        }
        if ends && s > e && s < cs.len() && (cs[s].1.is_uppercase() || matches!(cs[s].1, '«' | '"' | '“' | '(' | '—' | '–')) {
            out.push((start, cs[s].0));
            start = cs[s].0;
        }
        k = e;
    }
    out.push((start, text.len()));
    out
}

#[cfg(test)]
mod review_tests {
    use super::*;
    use wordcraft_doc::CharProps;

    fn run(len: usize, ins: bool, del: bool) -> Run {
        Run { len, props: CharProps { ins: ins.then_some(0), del: del.then_some(1), ..Default::default() } }
    }

    #[test]
    fn old_and_new_versions_of_a_changed_paragraph() {
        let mut p = Paragraph::new();
        p.text = "требовать сведениясведений о ходе".into();
        p.runs = vec![run("требовать ".len(), false, false), run("сведения".len(), false, true), run("сведений".len(), true, false), run(" о ходе".len(), false, false)];
        let (old, new) = copies(&p).expect("changed");
        let old = old.expect("there was text before");
        assert_eq!(old.text, "требовать сведения о ходе");
        assert_eq!(old.runs[1].props.shading, Some(OLD_MARK));
        assert!(old.runs.iter().all(|r| r.props.ins.is_none() && r.props.del.is_none()));
        assert_eq!(new.text, p.text, "the new version keeps the paragraph's text, so positions stay the same");
        assert_eq!(new.runs[2].props.shading, Some(NEW_MARK));
        assert!(new.runs[1].props.del.is_some(), "its deletion is hidden by the layout, not removed");
        assert_ne!(old.rev, p.rev);
        assert_ne!(new.rev, p.rev);
        let mut same = Paragraph::new();
        same.text = "без правок".into();
        same.runs = vec![run(same.text.len(), false, false)];
        assert!(copies(&same).is_none());
    }

    #[test]
    fn a_sentence_at_a_time() {
        let t = "4.4. Исполнитель обязан, т. е. должен. Заказчик вправе требовать сведения! Всё.";
        let cut: Vec<&str> = sentences(t).iter().map(|&(a, b)| &t[a..b]).collect();
        assert_eq!(cut, ["4.4. Исполнитель обязан, т. е. должен. ", "Заказчик вправе требовать сведения! ", "Всё."]);
        let mut p = Paragraph::new();
        p.text = "Первое. Второе сведениясведений тут. Третье.".into();
        let a = "Первое. Второе ".len();
        p.runs = vec![run(a, false, false), run("сведения".len(), false, true), run("сведений".len(), true, false), run(" тут. Третье.".len(), false, false)];
        assert_eq!(changed_sentences(&p), vec![("Первое. ".len(), "Первое. Второе сведениясведений тут. ".len())]);
    }
}
