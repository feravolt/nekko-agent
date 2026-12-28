//! Image-generation turns in the daemon (PF14): `chat:generateImage`, a port
//! of `generateImageTurn` (image-chat.ts) over the daemon's own model server
//! (`engine:generateImage`, model_server.rs).
//!
//! There is no agent loop: the prompt goes to a local image model and the
//! reply is the picture. It still lands in the transcript as a user message
//! and an assistant message (with the image and how it was made), and still
//! sends the turn events every surface listens for: `image_status` while the
//! model loads and generates, then `done` (or `error`), to the UI and through
//! `turn:notify` to the host. The transcript edits, the request and the
//! labels are `nekko_turn::variants`. Stop (`chat:abort`) stops waiting; the
//! model server may finish the image anyway and it is discarded.

use crate::online_media::{self, Route};
use crate::routes::Ctx;
use nekko_js as js;
use nekko_loop::Cancel;
use nekko_turn::variants as v;
use serde_json::{Value, json};
use std::collections::HashMap;
use std::sync::{Arc, Mutex};

fn lock<T>(m: &Mutex<T>) -> std::sync::MutexGuard<'_, T> {
    m.lock().unwrap_or_else(|e| e.into_inner())
}

/// `randomInt(0, 2 ** 31 - 1)`.
fn random_seed() -> u64 {
    let mut b = [0u8; 4];
    let _ = getrandom::fill(&mut b);
    (u32::from_le_bytes(b) % 0x7fff_ffff) as u64
}

/// The reply when photos reach a model that can neither edit nor animate them.
const CANNOT_EDIT: &str =
    "This model can't change photos. Choose a model that edits photos, or send the prompt without a photo.";

#[derive(Default)]
pub struct ImageTurns {
    running: Mutex<HashMap<String, Cancel>>,
}

/// Leaves the running list when the turn ends, however it ends.
pub struct Running<'a>(&'a ImageTurns, String);
impl Drop for Running<'_> {
    fn drop(&mut self) {
        lock(&self.0.running).remove(&self.1);
    }
}

impl ImageTurns {
    pub fn new() -> Arc<Self> {
        Arc::default()
    }

    /// `abortImageTurn`: stop waiting on this chat's image; true when there was one.
    pub fn abort(&self, session_id: &str) -> bool {
        match lock(&self.running).get(session_id) {
            Some(c) => {
                c.cancel();
                true
            }
            None => false,
        }
    }

    pub fn running_sessions(&self) -> Vec<String> {
        lock(&self.running).keys().cloned().collect()
    }

    /// Hold the chat for another media turn (a narration, voice_turns.rs), so
    /// Stop, the activity counts and Clear history treat it like an image turn.
    /// `None` when the chat is already making something.
    pub fn claim(&self, session_id: &str) -> Option<(Cancel, Running<'_>)> {
        let mut running = lock(&self.running);
        if running.contains_key(session_id) {
            return None;
        }
        let c = Cancel::default();
        running.insert(session_id.to_string(), c.clone());
        Some((c, Running(self, session_id.to_string())))
    }

    /// `generateImageTurn(opts)`.
    pub async fn generate(&self, ctx: &Ctx, opts: &Value) -> Result<Value, String> {
        if let Some(problem) = nekko_remote::phone_image::host_request_problem(opts) {
            return Err(format!("Invalid image request: {problem}"));
        }
        let session_id = opts.get("sessionId").and_then(Value::as_str).unwrap_or_default().to_string();
        let say = |event: Value| ctx.hub.publish("agent:event", event, false);
        let fail = |message: &str| say(json!({ "type": "error", "sessionId": session_id, "message": message }));
        let (store, server) = (ctx.sessions_of(&session_id), ctx.server.clone());
        let (st, id) = (store.clone(), session_id.clone());
        let session = tokio::task::spawn_blocking(move || st.get(&id)).await.map_err(|e| e.to_string())?;
        let Some(mut session) = session else {
            fail("That chat no longer exists.");
            return Ok(Value::Null);
        };
        let inline = opts.get("localAction").and_then(Value::as_str);
        let enhance = inline == Some("enhance");
        let edit = matches!(inline, Some("edit" | "combine"));
        let animate = inline == Some("animate");
        let studio = if animate { Some("film") } else { inline.filter(|a| matches!(*a, "film" | "music" | "sfx")) };
        if inline == Some("combine") && opts["images"].as_array().is_none_or(|a| a.len() < 2) {
            return Err("Для объединения прикрепите от двух до четырёх снимков.".into());
        }
        let photo_chat = session.get("chatType").and_then(Value::as_str) == Some("image");
        if inline.is_none() && !photo_chat {
            return Err("Choose an image chat before generating an image.".into());
        }
        let model_id = opts["params"]["modelId"].as_str().unwrap_or_default();
        if inline.is_some() {
            let tool = match studio {
                Some("film") => "generate_video",
                Some("music") => "generate_music",
                Some(_) => "generate_sfx",
                None if enhance => "enhance_image",
                None if edit => "edit_image",
                None => "generate_image",
            };
            if session["disabledTools"].as_array().is_some_and(|tools| tools.iter().any(|t| t == tool)) {
                return Err("Этот инструмент отключён в чате.".into());
            }
            if !enhance && !edit && studio != Some("film") && opts.get("images").is_some() {
                return Err("Для обработки вложения выберите улучшение фото.".into());
            }
        }
        let source = if enhance || animate || (edit && opts.get("images").is_none()) {
            Some(crate::moss::photo(&session, opts.get("images"))?.to_owned())
        } else {
            None
        };
        let action = inline.unwrap_or_default();
        let route = online_media::route(&session, action);
        if route == Route::Blocked {
            return Err("Онлайн-обработка запрещена настройками приватности. Выберите локальную модель.".into());
        }
        if route == Route::Local
            && !enhance
            && studio.is_none()
            && !ctx.library.find(model_id).await?.as_ref().is_some_and(nekko_remote::phone_image::eligible)
        {
            return Err("Choose an installed local image-generation model.".into());
        }
        // `assertHostExecution(sessionId, 'Image generation')`.
        if crate::worktrees::execution_mode(&session) == "sandbox" {
            return Err("Image generation is unsupported in sandbox sessions. Use scoped container file and bash tools. No host fallback.".into());
        }
        let cancel = {
            let mut running = lock(&self.running);
            if running.contains_key(&session_id) {
                drop(running);
                fail("This chat is already generating an image.");
                return Ok(Value::Null);
            }
            let c = Cancel::default();
            running.insert(session_id.clone(), c.clone());
            c
        };
        let _running = Running(self, session_id.clone());
        let saved_options = ["chatType", "modelId", "imageParams"].map(|k| (k, session.get(k).cloned()));
        let mut started = match v::start_image_turn(&mut session, opts, nekko_js::now_ms(), random_seed()) {
            Ok(s) => s,
            Err(e) => {
                fail(&e);
                return Ok(Value::Null);
            }
        };
        if edit && let Some(photo) = &source {
            started.request["refImages"] = json!([photo]);
        }
        if inline.is_some()
            && let Some(s) = session.as_object_mut()
        {
            for (key, value) in saved_options {
                match value {
                    Some(v) => {
                        s.insert(key.into(), v);
                    }
                    None => {
                        s.shift_remove(key);
                    }
                }
            }
        }
        let incognito = js::truthy(session.get("incognito"));
        // The chat's settings are the turn's now, which a merging save would undo.
        if !incognito {
            let (st, mut s) = (store.clone(), session.clone());
            let saved = tokio::task::spawn_blocking(move || st.save_whole(&mut s).map(|()| s))
                .await
                .map_err(|e| e.to_string())?;
            session = saved?;
        } else {
            // Never written: held in memory, where reads of the chat find it (#4767).
            store.hold_incognito(&Arc::new(Mutex::new(session.clone())));
        }
        // What the reply says it was made at: an edit's own size, else the chat's.
        let mut params = opts.get("params").cloned().unwrap_or(json!({}));
        for k in ["width", "height"] {
            if let (Some(v), Some(p)) = (started.request.get(k), params.as_object_mut()) {
                p.insert(k.into(), v.clone());
            }
        }
        // A video model makes a clip at its own size (the chat's shape at about 832x480).
        let model_id = started.request.get("modelId").map(nekko_js::display).unwrap_or_default();
        let can = if enhance || studio.is_some() { vec![] } else { server.capabilities(&model_id).await };
        let video = can.iter().any(|c| c == "video");
        // Photos go only to a model that edits them or animates the first (decisions 0067
        // and 0069): the desktop asks first, but a phone reaches this turn directly.
        if route == Route::Local
            && !enhance
            && studio.is_none()
            && started.request.get("refImages").is_some()
            && !can.iter().any(|c| c == "edit" || c == "video")
        {
            let message = CANNOT_EDIT;
            if let Some(Value::Array(list)) = session.get_mut("messages") {
                list.push(v::image_failure(false, message, nekko_js::now_ms()));
            }
            if incognito {
                store.hold_incognito(&Arc::new(Mutex::new(session)));
            } else {
                let (st, mut s) = (store.clone(), session);
                if let Ok(Err(e)) = tokio::task::spawn_blocking(move || st.save_turn(&mut s, None)).await {
                    eprintln!("nekkod: could not save an image turn: {e}");
                }
            }
            fail(message);
            return Ok(Value::Null);
        }
        if video {
            let num = |k: &str| params.get(k).and_then(Value::as_f64).unwrap_or(0.0);
            let (w, h) = nekko_engine::launch::clip_size(num("width"), num("height"));
            if let Some(p) = params.as_object_mut() {
                p.insert("width".into(), json!(w));
                p.insert("height".into(), json!(h));
            }
        }
        let size = v::image_size(&params);
        let label =
            |stage: &str| if video { v::clip_stage_label(stage, &size) } else { v::image_stage_label(stage, &size) };
        say(
            json!({ "type": "image_status", "sessionId": session_id, "stage": "generating", "label": if route == Route::Online { "Подключаюсь к Hugging Face".to_string() } else if studio.is_some() { "Подготавливаю локальные модели".to_string() } else if enhance { "Улучшаю фото на этом компьютере".to_string() } else { label("generating") } }),
        );
        let clock = std::time::Instant::now();
        let generated = {
            let mut on_stage = |stage: &str| {
                let kind = if !stage.is_ascii() || stage.starts_with("step:") { "generating" } else { stage };
                say(
                    json!({ "type": "image_status", "sessionId": session_id, "stage": kind, "label": if route == Route::Online { "Подключаюсь к Hugging Face".to_string() } else if studio.is_some() || !stage.is_ascii() { stage.to_owned() } else { label(stage) } }),
                );
            };
            tokio::select! {
                biased;
                _ = cancel.cancelled() => None,
                r = async {
                    let local = async {
                    if let Some(kind) = studio {
                        let photo = if animate { source.as_deref() } else if opts.get("images").is_some() {
                            Some(crate::moss::photo(&Value::Null, opts.get("images"))?)
                        } else { None };
                        server.studio_media(kind, opts["prompt"].as_str().unwrap_or_default(), photo, incognito, &mut on_stage).await
                    } else if enhance && let Some(photo) = source.as_deref() {
                        server.enhance_image(photo, params["upscale4x"] == true).await
                    } else {
                        server.media_job(&started.request, video, &mut on_stage).await
                    }
                    };
                    let failure = if route != Route::Online {
                        match local.await {
                            Err(message) if route == Route::Fallback && !cancel.is_cancelled() => Some(message),
                            result => return result,
                        }
                    } else {
                        drop(local);
                        None
                    };
                    if cancel.is_cancelled() {
                        return Err("Остановлено.".to_string());
                    }
                    if source.is_some() && opts.get("images").is_none() {
                        return Err("Чтобы отправить фото в онлайн-сервис, прикрепите его к запросу.".to_string());
                    }
                    on_stage(if failure.is_some() { "Локальная модель недоступна. Пробую Hugging Face" } else { "Обработка в Hugging Face" });
                    online_media::generate(&session, action, &started.request, source.as_deref()).await.map_err(|e| {
                        if let Some(reason) = failure { format!("На компьютере: {reason} Онлайн: {e}") } else { e }
                    })
                } => Some(r),
            }
        };
        let stopped = generated.is_none() || cancel.is_cancelled();
        let (reply, ending) = match generated {
            Some(Ok(result)) if !stopped && studio.is_some() => {
                let now = nekko_js::now_ms();
                let id = format!("msg_media_{now}");
                let reply = json!({"id": id, "role":"assistant", "createdAt":now,
                    "content":result["caption"], "localMedia":result});
                (reply, json!({ "type":"done", "sessionId":session_id, "messageId":id }))
            }
            Some(Ok(result)) if !stopped => {
                let make = if video { v::video_reply } else { v::image_reply };
                let mut reply =
                    make(&result, &params, &started.seed, clock.elapsed().as_millis() as u64, nekko_js::now_ms());
                if let Some(provider) = result["provider"].as_str() {
                    reply["content"] = result["caption"].clone();
                    reply["generated"]["modelId"] = json!(provider);
                    for key in ["width", "height"] {
                        reply["generated"][key] = result[key].clone();
                    }
                    if let Some(meta) = reply["generated"].as_object_mut() {
                        for key in ["steps", "cfgScale", "seed"] {
                            meta.shift_remove(key);
                        }
                    }
                }
                if let Some(count) = result["moss"]["combined"].as_u64() {
                    reply["content"] = if result["moss"]["matte"] == true {
                        json!("Сохранила человека с первого снимка и использовала второй снимок как фон.")
                    } else {
                        json!(format!(
                            "Локальный анализ · {count} фото. Основа — первый снимок. Проверьте сходство и мелкие детали."
                        ))
                    };
                }
                let id = reply["id"].clone();
                (reply, json!({ "type": "done", "sessionId": session_id, "messageId": id }))
            }
            Some(Err(e)) if !stopped => (
                v::image_failure(false, &e, nekko_js::now_ms()),
                json!({ "type": "error", "sessionId": session_id, "message": e }),
            ),
            _ => {
                let reply = v::image_failure(true, "Stopped.", nekko_js::now_ms());
                let id = reply["id"].clone();
                (reply, json!({ "type": "done", "sessionId": session_id, "messageId": id }))
            }
        };
        if let Some(Value::Array(list)) = session.get_mut("messages") {
            list.push(reply);
        }
        // As sendChat does: prompts queued meanwhile (written straight to disk) survive this save.
        if incognito {
            store.hold_incognito(&Arc::new(Mutex::new(session)));
        } else {
            let (st, mut s) = (store.clone(), session);
            let saved = tokio::task::spawn_blocking(move || st.save_turn(&mut s, None)).await;
            if let Ok(Err(e)) = saved {
                eprintln!("nekkod: could not save an image turn: {e}");
            }
        }
        say(ending);
        Ok(Value::Null)
    }
}
