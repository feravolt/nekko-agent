//! The card, as SVG, in the design's own coordinates (640 by 440, logical
//! pixels; nekko-designs/one-click-installer-design-v2.html). The backdrop and
//! the brand (glow, mark, wordmark) are one static layer rendered once per
//! scale; the bar, the button and the words are drawn over it every frame.

use std::fmt::Write as _;
use std::sync::Arc;

use resvg::{tiny_skia, usvg};

pub const W: f32 = 640.0;
pub const H: f32 = 440.0;

const EDGE: &str = "#0e0c11";
const PLUM: &str = "#3a1438";
const PLUM_CORE: &str = "#4a1a47";
const PLUM_DEEP: &str = "#24102a";
const INK: &str = "#f6f1f5";
const SOFT: &str = "#c9b6c5";
/// The app's primary button in its dark theme (`--accent`, `.btn-primary`).
const PRIMARY: &str = "#c084b5";
const PRIMARY_HOVER: &str = "#cc97c2";
const ON_PRIMARY: &str = "#190019";
const DANGER: &str = "#ff8a7e";

/// FeraVolt mark and original lettering on a ten-unit cap height.
const MARK: &str = "M6 1.5H22L18.5 5.8H10L8.6 8.4H18L6 17.6L9.4 11.9H2Z";
const WORDMARK: &str = "M0 0H7V2H2V4H6V6H2V10H0Z M9 0H16V2H11V4H15V6H11V8H16V10H9Z M18 0H24L26 2V5L24 6.5L26.5 10H24L21.5 6H20V10H18Z M20 2V4H24V2Z M28 10L31 0H35L38 10H35.5L35 8H31L30.5 10Z M31.5 6H34.5L33 1Z M38 0H40.5L43 8L45.5 0H48L45 10H41Z M51 0H56L58 2V8L56 10H51L49 8V2Z M51 2V8H56V2Z M60 0H62V8H67V10H60Z M67 0H75V2H72V10H70V2H67Z M80 10L83 0H87L90 10H87.5L87 8H83L82.5 10Z M83.5 6H86.5L85 1Z M92 0H94V10H92Z M98 0H103L105 2V8L103 10H98L96 8V2Z M98 2V8H103V2Z";

static GEIST_REGULAR: &[u8] = include_bytes!("../assets/Geist-Regular.ttf");
static GEIST_SEMIBOLD: &[u8] = include_bytes!("../assets/Geist-SemiBold.ttf");

// Layout, from the design's CSS.
const MARK_W: f32 = 116.0;
const MARK_H: f32 = MARK_W * 16.1 / 20.0;
const MARK_X: f32 = (W - MARK_W) / 2.0;
const MARK_Y: f32 = 92.0;
const WORD_W: f32 = 210.0;
const WORD_Y: f32 = MARK_Y + MARK_H + 30.0;
const FOOT_Y: f32 = H - 50.0 - 90.0;
const BAR_X: f32 = W * 0.1;
const BAR_W: f32 = W * 0.8;
const BAR_Y: f32 = FOOT_Y + 14.0;
const BUTTON_H: f32 = 44.0;
const BUTTON_MIN_W: f32 = 184.0;

/// Window furniture we draw ourselves. macOS keeps its own traffic lights.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Chrome {
    Windows,
    Mac,
    Linux,
}

impl Chrome {
    pub fn current() -> Self {
        if cfg!(windows) {
            Chrome::Windows
        } else if cfg!(target_os = "macos") {
            Chrome::Mac
        } else {
            Chrome::Linux
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Hit {
    Minimize,
    Close,
    Button,
    Link,
    Tailscale,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Rect {
    pub x: f32,
    pub y: f32,
    pub w: f32,
    pub h: f32,
}

impl Rect {
    pub fn contains(&self, x: f32, y: f32) -> bool {
        x >= self.x && x < self.x + self.w && y >= self.y && y < self.y + self.h
    }
}

/// The words under the button: plain, or a failure with its fix and a link.
#[derive(Clone, Debug, PartialEq)]
pub enum Sub {
    Plain(String),
    Guide(String),
    Error { summary: String, hint: String, link: String },
}

#[derive(Clone, Debug, PartialEq)]
pub struct Action {
    pub button: String,
    pub sub: Sub,
}

/// Everything that changes between frames.
#[derive(Clone, Debug)]
pub struct Frame {
    pub hover: Option<Hit>,
    pub pressed: Option<Hit>,
    /// The bar and its phrase, while there is one to show.
    pub progress: Option<(f32, String)>,
    /// The button and the words under it.
    pub action: Option<Action>,
    /// 0 shows the progress, 1 the action; in between they cross-fade.
    pub reveal: f32,
    /// The check on the mark, 0 (hidden) to 1, with a little overshoot.
    pub check: f32,
    /// The failure card dims the mark.
    pub dimmed: bool,
}

pub struct Scene {
    chrome: Chrome,
    options: usvg::Options<'static>,
    cyrillic: bool,
}

impl Scene {
    pub fn new(chrome: Chrome) -> Self {
        let mut db = usvg::fontdb::Database::new();
        db.load_font_data(GEIST_REGULAR.to_vec());
        db.load_font_data(GEIST_SEMIBOLD.to_vec());
        // The bundled Geist subset is Latin only. Use the system face for
        // Russian setup text without redistributing Windows fonts.
        let cyrillic = chrome == Chrome::Windows
            && std::env::var_os("SystemRoot").is_some_and(|root| {
                let fonts = std::path::Path::new(&root).join("Fonts");
                let Ok(regular) = std::fs::read(fonts.join("segoeui.ttf")) else { return false };
                let Ok(semibold) = std::fs::read(fonts.join("seguisb.ttf")) else { return false };
                db.load_font_data(regular);
                db.load_font_data(semibold);
                true
            });
        let family = if cyrillic { "Segoe UI" } else { "Geist" };
        let options = usvg::Options { font_family: family.into(), fontdb: Arc::new(db), ..usvg::Options::default() };
        Self { chrome, options, cyrillic }
    }

    pub fn ready_action(&self) -> Action {
        if self.cyrillic {
            Action {
                button: "Открыть".into(), sub: Sub::Guide("AIO GPT · Скачать модели и настроить папки".into())
            }
        } else {
            Action { button: "Open".into(), sub: Sub::Guide("AIO GPT · Download models and set up folders".into()) }
        }
    }

    /// The backdrop and the brand, at `scale` device pixels per logical pixel.
    pub fn render_static(&self, scale: f32, dimmed: bool) -> tiny_skia::Pixmap {
        let mut pixmap = new_pixmap(scale);
        paint_backdrop(&mut pixmap, scale);
        self.draw(&static_svg(dimmed), scale, &mut pixmap);
        pixmap
    }

    /// Draws one frame's moving parts over `pixmap` (a copy of the static layer).
    pub fn render_frame(&self, frame: &Frame, scale: f32, pixmap: &mut tiny_skia::Pixmap) {
        let svg = self.frame_svg(frame);
        self.draw(&svg, scale, pixmap);
    }

    fn draw(&self, svg: &str, scale: f32, pixmap: &mut tiny_skia::Pixmap) {
        match usvg::Tree::from_str(svg, &self.options) {
            Ok(tree) => resvg::render(&tree, tiny_skia::Transform::from_scale(scale, scale), &mut pixmap.as_mut()),
            Err(err) => crate::log::write(&format!("scene did not parse: {err}")),
        }
    }

    /// The width of `text` set in Geist at `size`, in logical pixels.
    pub fn measure(&self, text: &str, size: f32, weight: u16) -> f32 {
        let svg = format!(
            r#"<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="100"><text x="0" y="50" font-size="{size}" font-weight="{weight}">{}</text></svg>"#,
            escape(text)
        );
        usvg::Tree::from_str(&svg, &self.options)
            .ok()
            .and_then(|tree| tree.root().abs_bounding_box().map(|r| r.width()))
            .unwrap_or(text.chars().count() as f32 * size * 0.55)
    }

    fn tailscale_text(&self) -> &'static str {
        if self.cyrillic {
            "Доступ с телефона · Настроить Tailscale"
        } else {
            "Phone access · Set up Tailscale"
        }
    }

    fn tailscale_rect(&self) -> Rect {
        let w = self.measure(self.tailscale_text(), 13.0, 400);
        Rect { x: (W - w) / 2.0, y: SUB_BASELINE + 12.0, w, h: 20.0 }
    }

    pub fn button_rect(&self, label: &str) -> Rect {
        let w = (self.measure(label, 15.0, 600) + 56.0).max(BUTTON_MIN_W);
        Rect { x: (W - w) / 2.0, y: FOOT_Y, w, h: BUTTON_H }
    }

    /// Where the guide or failure card's link sits, so a click on it can be found.
    pub fn link_rect(&self, sub: &Sub) -> Option<Rect> {
        if let Sub::Guide(text) = sub {
            let w = self.measure(text, 13.0, 400);
            return Some(Rect { x: (W - w) / 2.0, y: SUB_BASELINE - 13.0, w, h: 18.0 });
        }
        let Sub::Error { summary, hint, link } = sub else { return None };
        let lead = self.measure(&format!("{summary} {hint} "), 13.0, 400);
        let link_w = self.measure(link, 13.0, 400);
        let total = lead + link_w;
        Some(Rect { x: (W - total) / 2.0 + lead, y: SUB_BASELINE - 13.0, w: link_w, h: 18.0 })
    }

    /// The window buttons we draw, with where they are.
    pub fn controls(&self) -> Vec<(Hit, Rect)> {
        match self.chrome {
            Chrome::Windows => vec![
                (Hit::Minimize, Rect { x: W - 6.0 - 92.0, y: 6.0, w: 46.0, h: 32.0 }),
                (Hit::Close, Rect { x: W - 6.0 - 46.0, y: 6.0, w: 46.0, h: 32.0 }),
            ],
            Chrome::Linux => vec![(Hit::Close, Rect { x: W - 10.0 - 24.0, y: 10.0, w: 24.0, h: 24.0 })],
            Chrome::Mac => Vec::new(),
        }
    }

    /// What is under the pointer, in logical pixels.
    pub fn hit(&self, frame: &Frame, x: f32, y: f32) -> Option<Hit> {
        for (hit, rect) in self.controls() {
            if rect.contains(x, y) {
                return Some(hit);
            }
        }
        if let Some(action) = &frame.action
            && frame.reveal > 0.5
        {
            if self.button_rect(&action.button).contains(x, y) {
                return Some(Hit::Button);
            }
            if cfg!(windows) && matches!(&action.sub, Sub::Guide(_)) && self.tailscale_rect().contains(x, y) {
                return Some(Hit::Tailscale);
            }
            if self.link_rect(&action.sub).is_some_and(|r| r.contains(x, y)) {
                return Some(Hit::Link);
            }
        }
        None
    }

    fn frame_svg(&self, f: &Frame) -> String {
        let mut s = String::with_capacity(2048);
        let _ = write!(
            s,
            r#"<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs><filter id="bs" x="-40%" y="-80%" width="180%" height="300%"><feDropShadow dx="0" dy="8" stdDeviation="13" flood-color="{PRIMARY}" flood-opacity="0.32"/></filter></defs>"#
        );
        self.controls_svg(f, &mut s);
        check_svg(f.check, &mut s);
        let reveal = ease(f.reveal.clamp(0.0, 1.0));
        if let Some((fraction, label)) = &f.progress
            && reveal < 1.0
        {
            let _ = write!(s, r#"<g opacity="{:.3}" transform="translate(0 {:.2})">"#, 1.0 - reveal, -6.0 * reveal);
            let fill = BAR_W * fraction.clamp(0.0, 1.0);
            let _ = write!(
                s,
                r##"<rect x="{BAR_X}" y="{BAR_Y}" width="{BAR_W}" height="5" rx="2.5" fill="#ffffff" fill-opacity="0.16"/><rect x="{BAR_X}" y="{BAR_Y}" width="{fill:.2}" height="5" rx="2.5" fill="#ffffff"/>"##
            );
            let _ = write!(
                s,
                r#"<text x="{}" y="{}" font-size="15" text-anchor="middle" fill="{INK}">{}</text>"#,
                W / 2.0,
                LABEL_BASELINE,
                escape(label)
            );
            s.push_str("</g>");
        }
        if let Some(action) = &f.action
            && reveal > 0.0
        {
            let _ = write!(s, r#"<g opacity="{:.3}" transform="translate(0 {:.2})">"#, reveal, 8.0 * (1.0 - reveal));
            let r = self.button_rect(&action.button);
            let fill = if f.hover == Some(Hit::Button) { PRIMARY_HOVER } else { PRIMARY };
            let press = if f.pressed == Some(Hit::Button) { 1.0 } else { 0.0 };
            let _ = write!(
                s,
                r#"<rect x="{:.2}" y="{:.2}" width="{:.2}" height="{BUTTON_H}" rx="22" fill="{fill}" filter="url(#bs)"/>"#,
                r.x,
                r.y + press,
                r.w
            );
            let _ = write!(
                s,
                r#"<text x="{}" y="{:.2}" font-size="15" font-weight="600" text-anchor="middle" fill="{ON_PRIMARY}">{}</text>"#,
                W / 2.0,
                r.y + 27.5 + press,
                escape(&action.button)
            );
            match &action.sub {
                Sub::Guide(text) => {
                    if cfg!(windows) {
                        let fill = if f.hover == Some(Hit::Tailscale) { INK } else { SOFT };
                        let _ = write!(
                            s,
                            r#"<text x="{}" y="{}" font-size="13" text-anchor="middle" fill="{fill}" text-decoration="underline">{}</text>"#,
                            W / 2.0,
                            self.tailscale_rect().y + 14.0,
                            self.tailscale_text()
                        );
                    }
                    let fill = if f.hover == Some(Hit::Link) { INK } else { SOFT };
                    let _ = write!(
                        s,
                        r#"<text x="{}" y="{SUB_BASELINE}" font-size="13" text-anchor="middle" fill="{fill}" text-decoration="underline">{}</text>"#,
                        W / 2.0,
                        escape(text)
                    );
                }
                Sub::Plain(text) => {
                    let _ = write!(
                        s,
                        r#"<text x="{}" y="{SUB_BASELINE}" font-size="13" text-anchor="middle" fill="{SOFT}">{}</text>"#,
                        W / 2.0,
                        escape(text)
                    );
                }
                Sub::Error { summary, hint, link } => {
                    let link_fill = if f.hover == Some(Hit::Link) { INK } else { SOFT };
                    let _ = write!(
                        s,
                        r#"<text x="{}" y="{SUB_BASELINE}" font-size="13" text-anchor="middle" fill="{SOFT}"><tspan fill="{DANGER}">{}</tspan> {} <tspan fill="{link_fill}" text-decoration="underline">{}</tspan></text>"#,
                        W / 2.0,
                        escape(summary),
                        escape(hint),
                        escape(link)
                    );
                }
            }
            s.push_str("</g>");
        }
        s.push_str("</svg>");
        s
    }

    fn controls_svg(&self, f: &Frame, s: &mut String) {
        for (hit, r) in self.controls() {
            let hovered = f.hover == Some(hit);
            match self.chrome {
                Chrome::Windows => {
                    let (bg, ink) = match (hit, hovered) {
                        (Hit::Close, true) => ("#c42b1c", "#ffffff"),
                        (_, true) => ("rgba(255,255,255,0.07)", SOFT),
                        _ => ("none", SOFT),
                    };
                    let _ = write!(
                        s,
                        r#"<rect x="{}" y="{}" width="{}" height="{}" rx="6" fill="{bg}"/>"#,
                        r.x, r.y, r.w, r.h
                    );
                    let (cx, cy) = (r.x + r.w / 2.0, r.y + r.h / 2.0);
                    if hit == Hit::Close {
                        let _ = write!(
                            s,
                            r#"<path d="M{} {}l10 10M{} {}l-10 10" stroke="{ink}" stroke-width="1" fill="none"/>"#,
                            cx - 5.0,
                            cy - 5.0,
                            cx + 5.0,
                            cy - 5.0
                        );
                    } else {
                        let _ = write!(
                            s,
                            r#"<path d="M{} {}h10" stroke="{ink}" stroke-width="1" fill="none"/>"#,
                            cx - 5.0,
                            cy + 0.5
                        );
                    }
                }
                Chrome::Linux => {
                    let (cx, cy) = (r.x + r.w / 2.0, r.y + r.h / 2.0);
                    let alpha = if hovered { 0.16 } else { 0.09 };
                    let _ = write!(
                        s,
                        r##"<circle cx="{cx}" cy="{cy}" r="12" fill="#ffffff" fill-opacity="{alpha}"/><path d="M{} {}l9 9M{} {}l-9 9" stroke="{SOFT}" stroke-width="1.2" fill="none"/>"##,
                        cx - 4.5,
                        cy - 4.5,
                        cx + 4.5,
                        cy - 4.5
                    );
                }
                Chrome::Mac => {}
            }
        }
    }
}

const LABEL_BASELINE: f32 = BAR_Y + 5.0 + 22.0 + 15.0;
const SUB_BASELINE: f32 = FOOT_Y + BUTTON_H + 14.0 + 13.0;

fn new_pixmap(scale: f32) -> tiny_skia::Pixmap {
    let (w, h) = device_size(scale);
    tiny_skia::Pixmap::new(w, h).expect("a non-empty card")
}

/// The card's size in device pixels.
pub fn device_size(scale: f32) -> (u32, u32) {
    ((W * scale).round().max(1.0) as u32, (H * scale).round().max(1.0) as u32)
}

/// The badge that lands on the mark when the install is done (design 02).
fn check_svg(t: f32, s: &mut String) {
    if t <= 0.0 {
        return;
    }
    // The CSS curve cubic-bezier(.3,1.6,.5,1) overshoots to about 1.1.
    let k = back_out(t.clamp(0.0, 1.0));
    let (cx, cy) = (MARK_X + MARK_W + 14.0 - 15.0, MARK_Y + MARK_H + 8.0 - 15.0);
    let _ = write!(
        s,
        r##"<g transform="translate({cx} {cy}) scale({k:.3})"><circle r="19" fill="{PLUM_DEEP}"/><circle r="15" fill="#ffffff"/><path d="M-4.5 0.5l3 3 6-7" fill="none" stroke="{ON_PRIMARY}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></g>"##
    );
}

/// The brand over the backdrop: the mark (with its glow) and the wordmark.
fn static_svg(dimmed: bool) -> String {
    let mark_scale = MARK_W / 20.0;
    let word_scale = WORD_W / 105.0;
    let (mark_filter, mark_opacity) = if dimmed { ("", 0.55) } else { (r#" filter="url(#ms)""#, 1.0) };
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs><filter id="ms" x="-40%" y="-40%" width="180%" height="200%"><feDropShadow dx="0" dy="6" stdDeviation="13" flood-color="{PRIMARY}" flood-opacity="0.45"/></filter></defs>
<g opacity="{mark_opacity}"{mark_filter}><path transform="translate({:.3} {:.3}) scale({mark_scale:.5})" fill="#ffffff" fill-rule="evenodd" d="{MARK}"/></g>
<path transform="translate({:.3} {:.3}) scale({word_scale:.7})" fill="#ffffff" fill-rule="evenodd" d="{WORDMARK}"/>
<rect x="0.5" y="0.5" width="{}" height="{}" fill="none" stroke="#ffffff" stroke-opacity="0.07"/>
</svg>"##,
        MARK_X - 2.0 * mark_scale,
        MARK_Y - 1.5 * mark_scale,
        (W - WORD_W) / 2.0,
        WORD_Y,
        W - 1.0,
        H - 1.0,
    )
}

/// Ink edges into a diffused, rectangular plum centre: the design's two
/// blurred rounded rectangles, computed per pixel. (A large SVG blur is
/// approximated with box blurs, which shows bands this smooth glow does not.)
fn paint_backdrop(pixmap: &mut tiny_skia::Pixmap, scale: f32) {
    let edge = rgb(EDGE);
    let plum = rgb(PLUM);
    let core = rgb(PLUM_CORE);
    // inset 22% 16%, radius 48, blur 64; inset 34% 30%, radius 40, blur 56, at 55%.
    let outer = Glow { x0: W * 0.16, y0: H * 0.22, x1: W * 0.84, y1: H * 0.78, r: 48.0, sigma: 64.0 };
    let inner = Glow { x0: W * 0.30, y0: H * 0.34, x1: W * 0.70, y1: H * 0.66, r: 40.0, sigma: 56.0 };
    let width = pixmap.width();
    for (i, px) in pixmap.pixels_mut().iter_mut().enumerate() {
        let (dx, dy) = ((i as u32 % width) as f32 + 0.5, (i as u32 / width) as f32 + 0.5);
        let (x, y) = (dx / scale, dy / scale);
        let a = outer.coverage(x, y);
        let b = inner.coverage(x, y) * 0.55;
        // Ordered dither, so 8-bit steps never show as rings.
        let noise = (((dx as u32 * 7 + dy as u32 * 13) % 16) as f32 / 16.0 - 0.5) / 255.0;
        let mut c = [0f32; 3];
        for k in 0..3 {
            let v = edge[k] + (plum[k] - edge[k]) * a;
            c[k] = (v + (core[k] - v) * b + noise).clamp(0.0, 1.0);
        }
        *px = tiny_skia::ColorU8::from_rgba(
            (c[0] * 255.0).round() as u8,
            (c[1] * 255.0).round() as u8,
            (c[2] * 255.0).round() as u8,
            255,
        )
        .premultiply();
    }
}

struct Glow {
    x0: f32,
    y0: f32,
    x1: f32,
    y1: f32,
    r: f32,
    sigma: f32,
}

impl Glow {
    /// How much of a Gaussian-blurred rounded rectangle covers (x, y), 0 to 1.
    fn coverage(&self, x: f32, y: f32) -> f32 {
        let (cx, cy) = ((self.x0 + self.x1) / 2.0, (self.y0 + self.y1) / 2.0);
        let (hx, hy) = ((self.x1 - self.x0) / 2.0 - self.r, (self.y1 - self.y0) / 2.0 - self.r);
        let qx = (x - cx).abs() - hx;
        let qy = (y - cy).abs() - hy;
        let outside = (qx.max(0.0).powi(2) + qy.max(0.0).powi(2)).sqrt();
        let distance = outside + qx.max(qy).min(0.0) - self.r;
        // A blurred edge is the normal CDF of the distance to it.
        0.5 * erfc(distance / (self.sigma * std::f32::consts::SQRT_2))
    }
}

fn erfc(x: f32) -> f32 {
    // Abramowitz and Stegun 7.1.26, good to about 1e-7.
    let z = x.abs();
    let t = 1.0 / (1.0 + 0.327_591_1 * z);
    let poly = t * (0.254_829_6 + t * (-0.284_496_7 + t * (1.421_413_7 + t * (-1.453_152 + t * 1.061_405_4))));
    let r = poly * (-z * z).exp();
    if x >= 0.0 { r } else { 2.0 - r }
}

fn rgb(hex: &str) -> [f32; 3] {
    let v = u32::from_str_radix(hex.trim_start_matches('#'), 16).unwrap_or(0);
    [((v >> 16) & 255) as f32 / 255.0, ((v >> 8) & 255) as f32 / 255.0, (v & 255) as f32 / 255.0]
}

fn escape(text: &str) -> String {
    text.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

pub fn ease(t: f32) -> f32 {
    // ease-out cubic
    1.0 - (1.0 - t).powi(3)
}

fn back_out(t: f32) -> f32 {
    let c1 = 1.70158;
    let c3 = c1 + 1.0;
    1.0 + c3 * (t - 1.0).powi(3) + c1 * (t - 1.0).powi(2)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn frame() -> Frame {
        Frame {
            hover: None,
            pressed: None,
            progress: Some((0.4, "Copying files… 40%".into())),
            action: None,
            reveal: 0.0,
            check: 0.0,
            dimmed: false,
        }
    }

    #[test]
    fn static_layer_renders_with_a_plum_centre_and_ink_edges() {
        let scene = Scene::new(Chrome::Windows);
        let pixmap = scene.render_static(1.0, false);
        let px = |x: u32, y: u32| pixmap.pixel(x, y).unwrap();
        let corner = px(4, 436);
        let centre = px(320, 300);
        assert!(corner.red() < 30 && corner.blue() < 30, "edges stay ink: {corner:?}");
        assert!(centre.red() > corner.red() + 15 && centre.blue() > corner.blue() + 15, "centre is plum: {centre:?}");
        // Sample the top bar and the lower stroke of the FeraVolt bolt.
        for mark in [px(320, 100), px(305, 140)] {
            assert!(mark.red() > 200 && mark.green() > 200, "bolt is white: {mark:?}");
        }
        assert!(px(270, 100).green() < 100);
    }

    #[test]
    fn every_stage_parses() {
        let scene = Scene::new(Chrome::Linux);
        let mut pixmap = scene.render_static(2.0, false);
        let mut f = frame();
        scene.render_frame(&f, 2.0, &mut pixmap);
        f.action = Some(Action {
            button: "Open".into(),
            sub: Sub::Plain("Nekko is ready. Let's make something great!".into()),
        });
        f.reveal = 0.5;
        f.check = 0.7;
        assert!(usvg::Tree::from_str(&scene.frame_svg(&f), &scene.options).is_ok());
        f.action = Some(Action {
            button: "Try again".into(),
            sub: Sub::Error {
                summary: "Not enough space on C:.".into(),
                hint: "Free up 600 MB & try again.".into(),
                link: "Open log".into(),
            },
        });
        f.reveal = 1.0;
        assert!(usvg::Tree::from_str(&scene.frame_svg(&f), &scene.options).is_ok());
    }

    #[test]
    fn text_is_measured_in_geist() {
        let scene = Scene::new(Chrome::Windows);
        let open = scene.measure("Open", 15.0, 600);
        let long = scene.measure("Close and update", 15.0, 600);
        assert!(open > 25.0 && open < 50.0, "Open is {open}px");
        assert!(long > open * 3.0, "longer text is wider: {long}");
        assert_eq!(scene.button_rect("Open").w, BUTTON_MIN_W);
        assert!(scene.button_rect("Close and update").w >= BUTTON_MIN_W);
    }

    #[test]
    fn hits_find_the_button_only_once_it_shows() {
        let scene = Scene::new(Chrome::Windows);
        let mut f = frame();
        f.action = Some(Action { button: "Open".into(), sub: Sub::Plain(String::new()) });
        let r = scene.button_rect("Open");
        assert_eq!(scene.hit(&f, r.x + 10.0, r.y + 10.0), None);
        f.reveal = 1.0;
        assert_eq!(scene.hit(&f, r.x + 10.0, r.y + 10.0), Some(Hit::Button));
        assert_eq!(scene.hit(&f, W - 20.0, 20.0), Some(Hit::Close));
        assert_eq!(scene.hit(&f, W - 70.0, 20.0), Some(Hit::Minimize));
    }
}
