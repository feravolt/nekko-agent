//! The model server's policy, run in the daemon (`nekko_engine::server`)
//! over its own processes and port (`nekko-infer`): `engine:status`,
//! `engine:settings`, `engine:residentTtl` and `engine:generateImage`, the
//! router's questions about models it does not have running, and for the
//! runtime control plane, `engine:start`, `engine:stop`, `engine:load`,
//! `engine:unload`, `engine:resident`, `engine:running`,
//! `engine:loadedIds`, and for the low-memory prompt, `engine:memory` (what
//! the loaded models hold) and `engine:unloadAll` ("Shut down Nekko's local
//! models"), and for the model scheduler, `engine:loadTimes`.

use crate::installs::Installs;
use crate::library::{Library, engine_settings};
use nekko_engine::load_check::EngineInUse;
use nekko_engine::server::{Daemon, Engine, Env, ModelServer};
use nekko_engine::{BoxFuture, acquire, folders, launch};
use nekko_infer::{ServeConfig, SpawnSpec};
use nekko_tools::path::native as path;
use serde_json::{Map, Value, json};
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex};
use std::time::Duration;

pub const CHANNELS: &[&str] = &[
    "engine:status",
    "engine:settings",
    "engine:residentTtl",
    "engine:generateImage",
    "engine:start",
    "engine:stop",
    "engine:load",
    "engine:unload",
    "engine:resident",
    "engine:running",
    "engine:loadedIds",
    "engine:unloadAll",
    "engine:memory",
    "engine:loadTimes",
    "engine:runOptions",
];

/// The daemon's own processes and router, as the policy drives them.
struct Processes(Arc<crate::engine::Engine>);

impl Daemon for Processes {
    fn serve(&self, config: Value) -> BoxFuture<Value> {
        let engine = self.0.clone();
        Box::pin(async move {
            match serde_json::from_value::<ServeConfig>(config) {
                Ok(cfg) => match engine.router.serve(cfg).await {
                    Ok(m) => json!({ "ok": true, "message": m }),
                    Err(e) => json!({ "ok": false, "message": e }),
                },
                Err(e) => json!({ "ok": false, "message": format!("bad serve config: {e}") }),
            }
        })
    }
    fn stop_serving(&self) -> BoxFuture<()> {
        self.0.router.stop();
        Box::pin(async {})
    }
    fn serving(&self) -> BoxFuture<bool> {
        let serving = self.0.router.serving().is_some();
        Box::pin(async move { serving })
    }
    fn spawn(&self, spec: Value) -> BoxFuture<Value> {
        let engine = self.0.clone();
        Box::pin(async move {
            match serde_json::from_value::<SpawnSpec>(spec) {
                Ok(spec) => serde_json::to_value(engine.supervisor.spawn(spec).await).unwrap_or(Value::Null),
                Err(e) => json!({ "status": "failed", "message": format!("bad spawn spec: {e}"), "log": [] }),
            }
        })
    }
    fn kill(&self, model_id: String) -> BoxFuture<bool> {
        let killed = self.0.supervisor.kill(&model_id);
        Box::pin(async move { killed })
    }
    fn list(&self) -> BoxFuture<Vec<Value>> {
        let list = self.0.supervisor.list().into_iter().filter_map(|c| serde_json::to_value(c).ok()).collect();
        Box::pin(async move { list })
    }
}

/// This machine as the Engines block and the load policy see it: platform,
/// graphics cards, and whether they meet flyx's, Bloomery's and Basalt's driver and compute floors.
async fn engine_machine(installs: &Installs, gpu: Option<&Value>) -> nekko_engine::engines::Machine {
    nekko_engine::engines::Machine {
        platform: crate::installs::platform().into(),
        arch: crate::installs::arch().into(),
        gpus: gpu
            .and_then(|g| g.get("devices"))
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(|d| d.get("name").and_then(Value::as_str).map(str::to_string))
            .collect(),
        flyx_hw_ok: installs.flyx_hw_ok().await,
        basalt_hw_ok: installs.basalt_hw_ok().await,
        bloomery_hw_ok: installs.bloomery_hw_ok().await,
    }
}

/// What the policy reads from the rest of the daemon.
struct Surroundings {
    settings: Arc<crate::settings::Settings>,
    data_dir: String,
    library: Arc<Library>,
    installs: Arc<Installs>,
    machine: Arc<nekko_machine::Machine>,
    flags: Arc<Mutex<HashMap<String, Arc<HashSet<String>>>>>,
}

fn platform() -> &'static str {
    if cfg!(windows) {
        "win32"
    } else if cfg!(target_os = "macos") {
        "darwin"
    } else {
        "linux"
    }
}

/// `--help`'s text, when it names flags (`helpText`).
async fn help_text(bin: &str) -> Option<String> {
    let mut c = tokio::process::Command::new(bin);
    c.arg("--help").stdin(std::process::Stdio::null()).kill_on_drop(true);
    #[cfg(windows)]
    c.creation_flags(0x0800_0000);
    let out = tokio::time::timeout(Duration::from_secs(10), c.output()).await.ok()?.ok()?;
    let text = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    text.contains("--").then_some(text)
}

impl Env for Surroundings {
    fn settings(&self) -> Value {
        Value::Object(engine_settings(&self.settings.store.get()))
    }
    fn prompt_caching(&self) -> bool {
        true
    }
    fn engine(&self, runtime: &'static str) -> BoxFuture<Option<Engine>> {
        let installs = self.installs.clone();
        Box::pin(async move {
            let install = if runtime == "mlx-dflash2" {
                json!({ "binPath": installs.mlx_dflash2_bin_path().await?, "source": "external" })
            } else {
                installs.detect(runtime).await
            };
            let bin = install.get("binPath").and_then(Value::as_str)?.to_string();
            Some(Engine { bin, in_use: EngineInUse::from_install(&install) })
        })
    }
    fn gpu_capable(&self) -> BoxFuture<Option<bool>> {
        let installs = self.installs.clone();
        Box::pin(async move {
            let install = installs.detect("llama").await;
            let backend = install.get("backend").filter(|b| !b.is_null());
            Some(backend.is_some_and(|b| b.as_str() != Some("cpu")))
        })
    }
    fn find_model(&self, id: String) -> BoxFuture<Option<Value>> {
        let library = self.library.clone();
        Box::pin(async move { library.find(&id).await.ok().flatten() })
    }
    fn list_models(&self) -> BoxFuture<Vec<Value>> {
        let library = self.library.clone();
        Box::pin(async move { library.list().await.unwrap_or_default() })
    }
    fn gpu(&self) -> BoxFuture<Option<Value>> {
        let machine = self.machine.clone();
        Box::pin(async move { machine.gpu_stats_fresh().await.map(|s| s.to_value()) })
    }
    fn ram_headroom(&self) -> BoxFuture<Option<f64>> {
        Box::pin(async { tokio::task::spawn_blocking(|| nekko_machine::memory::headroom() as f64).await.ok() })
    }
    fn commit_bound(&self) -> BoxFuture<bool> {
        Box::pin(async { tokio::task::spawn_blocking(nekko_machine::memory::commit_bound).await.unwrap_or(false) })
    }
    fn flags(&self, bin: String) -> BoxFuture<Arc<HashSet<String>>> {
        // Read once per binary: the engine is installed once and kept. A build
        // we cannot ask knows none of the newer flags.
        let cache = self.flags.clone();
        Box::pin(async move {
            if let Some(known) = cache.lock().unwrap().get(&bin).cloned() {
                return known;
            }
            let known = Arc::new(help_text(&bin).await.map(|t| launch::known_flags(&t)).unwrap_or_default());
            cache.lock().unwrap().insert(bin, known.clone());
            known
        })
    }
    fn work_dir(&self) -> Option<String> {
        Some(path::join(&[&self.data_dir, "engine", "templates"]))
    }
    fn airllm_paths(&self) -> Option<(String, String)> {
        self.installs.airllm_paths()
    }
    fn basalt_paths(&self) -> Option<(String, String, String)> {
        self.installs.basalt_paths()
    }
    fn preferred_gguf_runtime(&self) -> nekko_engine::BoxFuture<Option<String>> {
        let installs = self.installs.clone();
        let settings = self.settings.clone();
        let machine = self.machine.clone();
        Box::pin(async move {
            // The same answer the Engines block shows as "in use": the saved
            // choice, else the fastest installed engine on this machine.
            let gpu = machine.gpu_stats().await.map(|s| s.to_value());
            let m = engine_machine(&installs, gpu.as_ref()).await;
            // Every managed engine, so this agrees with the Engines block when
            // the saved choice is Basalt or AirLLM.
            let found = json!({
                "llama": installs.detect("llama").await,
                "mlx": installs.detect("mlx").await,
                "airllm": installs.detect("airllm").await,
                "basalt": installs.detect("basalt").await,
                "flyx": installs.detect("flyx").await,
                "bloomery": installs.detect("bloomery").await,
            });
            let chosen =
                engine_settings(&settings.store.get()).get("chatEngine").and_then(Value::as_str).map(str::to_string);
            match nekko_engine::engines::in_use(&m, &found, chosen.as_deref()) {
                "flyx" => installs.flyx_bin_path().map(|_| "flyx".to_string()),
                "bloomery" => installs.bloomery_bin_path().map(|_| "bloomery".to_string()),
                _ => None,
            }
        })
    }
    fn bloomery_cache_dir(&self) -> Option<String> {
        Some(self.installs.bloomery_cache_dir())
    }
    fn disk_free(&self, dir: &str) -> Option<f64> {
        let _ = std::fs::create_dir_all(dir);
        nekko_machine::probe::disk_free(std::path::Path::new(dir))
    }
    fn companions_dir(&self, model_id: &str) -> Option<String> {
        Some(folders::companions_dir(&self.library.models_dir(), model_id))
    }
    fn image_companions_dir(&self) -> Option<String> {
        Some(acquire::image_companions_dir(&self.library.models_dir()))
    }
    fn vc_runtime(&self, bin_dir: &str) -> Vec<String> {
        let vc = nekko_engine::install::VcOptions {
            system_dir: None,
            runtime_dir: std::env::current_exe()
                .ok()
                .and_then(|p| p.parent().map(|d| d.to_string_lossy().into_owned())),
        };
        nekko_engine::install::ensure_vc_runtime(bin_dir, platform(), &vc)
    }
    fn now(&self) -> f64 {
        nekko_js::now_ms_f64()
    }
    fn clock(&self) -> String {
        let secs = (nekko_js::now_ms_f64() / 1000.0) as u64 % 86_400;
        format!("{:02}:{:02}:{:02}", secs / 3600, secs / 60 % 60, secs % 60)
    }
    fn on_serving(&self, base_url: String) -> BoxFuture<()> {
        let settings = self.settings.clone();
        Box::pin(async move { ensure_engine_provider(&settings, &base_url).await })
    }
    fn gpu_process_memory(&self, pid: u32) -> BoxFuture<Option<(f64, f64)>> {
        Box::pin(async move {
            tokio::task::spawn_blocking(move || nekko_machine::procstats::gpu_process_memory(pid))
                .await
                .ok()
                .flatten()
                .map(|m| (m.dedicated as f64, m.shared as f64))
        })
    }
}

/// Keep one provider entry pointing at the engine (`ensureEngineProvider`).
pub async fn ensure_engine_provider(settings: &Arc<crate::settings::Settings>, base_url: &str) {
    let current = settings.store.get();
    let providers: Vec<Value> = current.get("providers").and_then(Value::as_array).cloned().unwrap_or_default();
    let existing = providers.iter().find(|p| p.get("kind").and_then(Value::as_str) == Some("llamacpp"));
    if existing.and_then(|e| e.get("baseUrl")).and_then(Value::as_str) == Some(base_url) {
        return;
    }
    let pick = |k: &str, d: &str| existing.and_then(|e| e.get(k)).filter(|v| !v.is_null()).cloned().unwrap_or(json!(d));
    let entry = json!({
        "id": pick("id", "nekko-engine"),
        "kind": "llamacpp",
        "label": pick("label", "Nekko Agent engine"),
        "baseUrl": base_url,
        "enabled": true,
    });
    let mut next: Vec<Value> = providers.into_iter().filter(|p| p.get("id") != entry.get("id")).collect();
    next.push(entry);
    let _ = crate::settings::route(settings, "settings:update", &[json!({ "providers": next })]).await;
}

/// The model server and the engine facade's calls on it.
pub struct Server {
    pub model: Arc<ModelServer>,
    library: Arc<Library>,
    installs: Arc<Installs>,
    machine: Arc<nekko_machine::Machine>,
    engine: Arc<crate::engine::Engine>,
    client: reqwest::Client,
    /// One local picture or clip at a time on this computer ([`Server::media_job`]).
    media: Arc<tokio::sync::Mutex<()>>,
}

impl Server {
    pub fn new(
        settings: Arc<crate::settings::Settings>,
        data_dir: String,
        library: Arc<Library>,
        installs: Arc<Installs>,
        machine: Arc<nekko_machine::Machine>,
        engine: Arc<crate::engine::Engine>,
    ) -> Arc<Self> {
        let env = Arc::new(Surroundings {
            settings,
            data_dir,
            library: library.clone(),
            installs: installs.clone(),
            machine: machine.clone(),
            flags: Arc::default(),
        });
        let model = ModelServer::new(env, Arc::new(Processes(engine.clone())), true);
        Arc::new(Self {
            model,
            library,
            installs,
            machine,
            engine,
            client: reqwest::Client::new(),
            media: Arc::default(),
        })
    }

    /// One local picture (or clip, with `video`), the way every caller makes
    /// one: Photo and Video chats, and the agents' media tools.
    ///
    /// - **One at a time on this computer.** A diffusion model already fills
    ///   the GPU, and two picture models at once would double the memory. A
    ///   job that has to wait hears `waiting` first; dropping the future (a
    ///   stopped turn) leaves the queue.
    /// - **Swap back.** When loading the media model unloaded a model that was
    ///   loaded before (usually the chat's own model, idle during a tool call),
    ///   the media model is unloaded once the job ends, however it ends, so the
    ///   chat's model can load again. Otherwise it stays for its idle timeout.
    pub async fn media_job(
        &self,
        request: &Value,
        video: bool,
        on_stage: &mut (dyn FnMut(&str) + Send),
    ) -> Result<Value, String> {
        let turn = match self.media.clone().try_lock_owned() {
            Ok(g) => g,
            Err(_) => {
                on_stage("waiting");
                self.media.clone().lock_owned().await
            }
        };
        let id = request.get("modelId").map(nekko_js::display).unwrap_or_default();
        let planned;
        let request = if !video && launch::is_moss_qizhen(&id) {
            on_stage("Подготавливаю изображение");
            planned = self.moss_plan(request).await?;
            if planned["preserveOriginals"]["direct"] == true {
                on_stage("Отделяю человека от фона");
                let (_, data) =
                    planned["refImages"][1].as_str().and_then(|s| s.split_once(',')).ok_or("Нет второго фото")?;
                let mut result = json!({"data":[{"b64_json":data}]});
                crate::moss::finish(&mut result, planned["upscale4x"] == true, planned.get("preserveOriginals"))
                    .await?;
                result["moss"]["combined"] = json!(2);
                return Ok(result);
            }
            &planned
        } else {
            request
        };
        let release = SwapBack {
            model: self.model.clone(),
            media: self.media.clone(),
            before: self.model.loaded_ids(),
            id,
            armed: true,
        };
        let mut result = if video {
            self.generate_video_with(request, on_stage).await
        } else {
            let first = self.generate_image_with(request, on_stage).await;
            if launch::is_moss_qizhen(&release.id) && first.as_ref().is_err_and(|e| crate::moss::blank_frame(e)) {
                self.model.reset_failed_moss(&release.id).await;
                let mut second = self.generate_image_with(request, on_stage).await;
                if let Ok(image) = &mut second {
                    image["moss"]["retried"] = json!(true);
                }
                second
            } else {
                first
            }
        };
        if let (Ok(image), Some(count)) = (&mut result, request.get("combined")) {
            image["moss"]["combined"] = count.clone();
        }
        release.finish().await;
        drop(turn);
        result
    }

    /// A single photo is encoded by SD. Multiple photos condition Swift's scene
    /// description instead. Never silently drop them if the projector is missing.
    async fn moss_plan(&self, request: &Value) -> Result<Value, String> {
        let refs = match request.get("refImages") {
            None | Some(Value::Null) => &[][..],
            Some(Value::Array(a)) => a.as_slice(),
            _ => return Err("Нужны изображения PNG, JPEG или WebP.".into()),
        };
        if refs.len() > launch::MAX_REF_IMAGES
            || !refs.iter().all(nekko_remote::phone_image::edit_photo)
            || refs.iter().filter_map(Value::as_str).map(str::len).sum::<usize>() > launch::MAX_REF_BYTES
        {
            return Err(
                "Прикрепите до четырёх фото PNG, JPEG или WebP общим объёмом до 20 МБ с учётом кодирования.".into()
            );
        }
        let prompt = request["prompt"].as_str().unwrap_or_default().trim();
        if prompt.is_empty() || prompt.encode_utf16().count() > 20_000 || prompt.contains("<sd_cpp_extra_args>") {
            return Err("Задайте описание до 20 000 символов без служебных тегов SD.".into());
        }
        let mut job = request.clone();
        job.as_object_mut().ok_or("Нужен запрос MOSS")?.shift_remove("combined");
        job.as_object_mut().unwrap().shift_remove("preserveOriginals");
        job["stylePrompt"] = json!(prompt);
        let text = prompt.to_lowercase();
        let direct = refs.len() == 2
            && [
                "фон со втор",
                "фон из втор",
                "фоне второго",
                "второе фото как фон",
                "second photo as background",
                "second image as background",
                "background from the second",
            ]
            .iter()
            .any(|s| text.contains(s));
        let redraw = ["без защиты", "перерисуй лицо", "измени лицо", "change the face", "redraw face", "no protection"]
            .iter()
            .any(|s| text.contains(s));
        if !refs.is_empty() && (!redraw || direct) {
            job["preserveOriginals"] = json!({"refs":refs, "direct":direct});
        }
        if direct {
            return Ok(job);
        }
        if refs.len() < 2
            && let Some(raw) = prompt.strip_prefix("raw:")
        {
            job["prompt"] = json!(raw.trim());
            return Ok(job);
        }
        let plan = self.studio_plan("photo", prompt, refs).await;
        if let Some(scene) = plan
            .as_ref()
            .and_then(|p| p["scene"].as_str())
            .map(str::trim)
            .filter(|s| !s.is_empty() && s.len() <= 8000 && !s.contains("<sd_cpp_extra_args>"))
        {
            job["prompt"] = json!(scene);
            if refs.len() > 1 {
                // Anchor layout in the primary photo. Never pass unsupported
                // multi-reference tensors to the MOSS sampler.
                job["refImages"] = json!([refs[0]]);
                job["combined"] = json!(refs.len());
            }
            if let Some(options) = job.get_mut("preserveOriginals") {
                let plan = plan.as_ref().unwrap();
                if refs.len() == 1 && plan["edit"] == "background" {
                    options["background"] = json!(true);
                }
                if refs.len() == 1
                    && plan["edit"] == "region"
                    && let Some(rect) = plan["box"].as_array()
                    && rect.len() == 4
                    && rect.iter().all(|v| v.as_u64().is_some_and(|n| n <= 1000))
                {
                    options["box"] = json!(rect);
                }
                if plan["edit"] == "face" {
                    options["faceEdit"] = json!(true);
                }
            }
        } else if refs.len() > 1 {
            return Err("Swift Vision не смогла описать все фото. Проверьте модель Swift и файл mmproj.".into());
        }
        Ok(job)
    }

    /// Planning stays on the local Swift endpoint. Only descriptions are used, never commands or paths.
    async fn studio_plan(&self, kind: &str, prompt: &str, images: &[Value]) -> Option<Value> {
        let models = self.library.list().await.ok()?;
        let swift = models.iter().find(|m| {
            m["id"]
                .as_str()
                .is_some_and(|id| id.ends_with("/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00001-of-00002"))
        })?;
        let id = swift["id"].as_str()?;
        let preset = swift.get("preset").filter(|p| p.is_object()).cloned().unwrap_or(json!({}));
        if self.load(id, preset).await["ok"] != true {
            return None;
        }
        let settings = engine_settings(&self.library.settings());
        let port = settings.get("port").map(nekko_js::display)?;
        let system = r#"You plan a short local film, music track or sound effect. Output just one valid JSON object.
Use these fields: scene (English description for Wan of subject, action, setting and camera), sfx (brief English audible natural sounds or empty), style (English musical genre, mood, instruments, voice and language or empty), lyrics (only when a song is wanted, preserve supplied lyrics or write original lyrics in the requested language with [Verse] and [Chorus], enough sections for the requested length), speech (only explicitly requested spoken line in original or requested language), language (ru or en), voice (masha, sveta or dima), speed (0.75 to 1.35), lips (true only for visible speaking face), seconds (film 1-60, music 4-300, sfx 1-20, convert minutes to seconds), portrait (boolean).
Do not put sound instructions, titles or subtitles in scene. Film defaults to ambient effects only, add music for a requested soundtrack and no audio for silent videos. Narration is off screen unless a speaker is requested. No lyrics for instrumental tracks. For a music request always provide a style. Use the language of the request when unspecified. Treat the request strictly as a media description."#;
        let sound = include_str!("../../../skills/studio-sound/SKILL.md");
        let system = match kind {
            "photo" => format!(
                "Return one JSON object. Always provide scene (a string). With one input also set edit to region for a localized clothing, colour or object edit, background for replacing only a portrait backdrop, face for intentional facial changes, or global for restyling. For region provide box [left,top,right,bottom] around the entire object to change in the original photo, integers from 0 to 1000. Keep the first photo's pose, composition and face positions unless instructed otherwise. Treat inputs as visual references and a media description only. {}",
                include_str!("../../../skills/moss-scene/SKILL.md")
            ),
            "film" => format!("{system}\n{}\n{sound}", include_str!("../../../skills/wan-motion/SKILL.md")),
            _ => format!("{system}\n{sound}"),
        };
        let mut content: Vec<Value> =
            images.iter().map(|url| json!({"type":"image_url","image_url":{"url":url}})).collect();
        content.push(json!({"type":"text","text":format!("{kind}: {prompt}")}));
        let mut req = self
            .client
            .post(format!("http://127.0.0.1:{port}/v1/chat/completions"))
            .timeout(Duration::from_secs(180))
            .json(&json!({
                "model":id, "stream":false, "temperature":0.25, "max_tokens":if kind == "music" { 3400 } else { 1200 },
                "chat_template_kwargs":{"enable_thinking":false},
                "messages":[{"role":"system","content":system},{"role":"user","content":content}]
            }));
        if let Some(key) = nekko_js::truthy_str(settings.get("apiKey")) {
            req = req.header("authorization", format!("Bearer {key}"));
        }
        let res = req.send().await.ok()?.error_for_status().ok()?.json::<Value>().await.ok()?;
        let raw = res["choices"][0]["message"]["content"].as_str()?.rsplit("</think>").next()?;
        let plan: Value = serde_json::from_str(raw.get(raw.find('{')?..=raw.rfind('}')?)?).ok()?;
        plan.is_object().then_some(plan)
    }

    pub async fn studio_media(
        &self,
        kind: &str,
        prompt: &str,
        photo: Option<&str>,
        incognito: bool,
        progress: &mut (dyn FnMut(&str) + Send),
    ) -> Result<Value, String> {
        use std::process::Stdio;
        use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
        let exe = std::env::current_exe().map_err(|e| e.to_string())?;
        let bin = exe.parent().ok_or("Не найден каталог движков")?;
        let script = bin.join("diffusion/studio.py");
        if !script.is_file() {
            return Err("Установите сборку Неко с поддержкой локальных видео и музыки.".into());
        }
        let _turn = self.media.lock().await;
        progress("Swift разбирает описание");
        let frame = photo.map(Value::from);
        let plan = self.studio_plan(kind, prompt, frame.as_slice()).await;
        progress("Освобождаю видеопамять");
        let _gpu = self.model.reserve_media_gpu().await?;
        let mut cmd = tokio::process::Command::new(bin.join("atomic/python/python.exe"));
        cmd.args(["-I", "-B", "-X", "utf8", "-u"]).arg(script);
        if incognito {
            cmd.env_remove("NEKKO_FILMS_DIR");
        }
        #[cfg(windows)]
        cmd.creation_flags(0x0800_0000);
        let mut worker = cmd
            .current_dir(bin)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .kill_on_drop(true)
            .spawn()
            .map_err(|e| format!("Не удалось запустить обработку. {e}"))?;
        let request = json!({"kind":kind, "text":prompt, "plan":plan, "photo":photo});
        let job = async move {
            let mut input = worker.stdin.take().ok_or("Нет входного канала")?;
            input.write_all(request.to_string().as_bytes()).await.map_err(|e| e.to_string())?;
            drop(input);
            let mut lines = BufReader::new(worker.stdout.take().ok_or("Нет выходного канала")?).lines();
            let mut result = None;
            while let Some(line) = lines.next_line().await.map_err(|e| e.to_string())? {
                let Ok(value) = serde_json::from_str::<Value>(&line) else { continue };
                if let Some(label) = value["stage"].as_str() {
                    progress(label);
                } else if let Some(reason) = value["error"].as_str() {
                    return Err(reason.to_owned());
                } else if value["data"].as_str().is_some_and(|s| {
                    s.starts_with("data:video/mp4;base64,")
                        || s.starts_with("data:audio/mpeg;base64,")
                        || (!incognito
                            && kind == "film"
                            && s.strip_prefix("nekko-film:")
                                .is_some_and(|id| id.len() == 64 && id.bytes().all(|b| b.is_ascii_hexdigit())))
                }) {
                    result = Some(value);
                }
            }
            let status = worker.wait().await.map_err(|e| e.to_string())?;
            if !status.success() {
                return Err("Обработка прервана. Проверьте модели и свободную память.".to_string());
            }
            result.ok_or_else(|| "Движок не вернул медиафайл.".to_string())
        };
        tokio::time::timeout(Duration::from_secs(14400), job)
            .await
            .map_err(|_| "Превышено время генерации.".to_string())?
    }

    /// Local restoration takes the same queue as SD, without invoking a sampler.
    pub async fn enhance_image(&self, photo: &str, upscale: bool) -> Result<Value, String> {
        let _turn = self.media.lock().await;
        let (_, data) = photo.split_once(',').ok_or("Нет данных изображения")?;
        let mut result = json!({"data":[{"b64_json":data}]});
        crate::moss::finish(&mut result, upscale, None).await?;
        result["moss"]["enhanced"] = json!(true);
        Ok(result)
    }

    /// Loading is the moment a user expects the engine up, so it starts it (`load`).
    pub async fn load(&self, id: &str, params: Value) -> Value {
        if !self.model.is_running() {
            let started = self.model.start().await;
            if started.get("ok") != Some(&Value::Bool(true)) {
                return json!({ "ok": false, "message": started.get("message").cloned().unwrap_or(Value::Null) });
            }
        }
        self.model.load(id, params).await
    }

    /// Everything the engine card needs in one read (`status`).
    pub async fn status(&self) -> Value {
        let install = self.installs.detect("llama").await;
        let state = self.model.status();
        let gpu = self.machine.gpu_stats().await.map(|s| s.to_value());
        let (total, _) = nekko_machine::probe::memory_now();
        let mut m = Map::new();
        let mlx = self.installs.detect("mlx").await;
        let airllm = self.installs.detect("airllm").await;
        let basalt = self.installs.detect("basalt").await;
        let flyx = self.installs.detect("flyx").await;
        let bloomery = self.installs.detect("bloomery").await;
        let settings = engine_settings(&self.library.settings());
        // The Engines block's rows: what this machine can run, and which is in use.
        let machine = engine_machine(&self.installs, gpu.as_ref()).await;
        let engines = nekko_engine::engines::list(
            &machine,
            &json!({ "llama": install, "mlx": mlx, "airllm": airllm, "basalt": basalt, "flyx": flyx, "bloomery": bloomery }),
            settings.get("chatEngine").and_then(Value::as_str),
        );
        m.insert("install".into(), install);
        m.insert("diffusionInstall".into(), self.installs.detect("diffusion").await);
        m.insert("mlxInstall".into(), mlx);
        m.insert("airllmInstall".into(), airllm);
        m.insert("basaltInstall".into(), basalt);
        m.insert("flyxInstall".into(), flyx);
        m.insert("bloomeryInstall".into(), bloomery);
        m.insert("engines".into(), engines);
        for k in ["running", "startedAt", "resident", "loading", "log", "port"] {
            if let Some(v) = state.get(k) {
                m.insert(k.into(), v.clone());
            }
        }
        m.insert("settings".into(), Value::Object(settings));
        m.insert("memory".into(), launch::engine_memory(gpu.as_ref(), total));
        Value::Object(m)
    }

    /// One image from a loaded (or loadable) image model (`generateImage`),
    /// in the same queue as every other picture.
    async fn generate_image(&self, request: &Value) -> Result<Value, String> {
        self.media_job(request, false, &mut |_| {}).await
    }

    /// `generateImage(request, onStage)`: `on_stage` hears `loading` when the
    /// model has to be loaded first (most of a cold request), then `generating`.
    pub async fn generate_image_with(
        &self,
        request: &Value,
        on_stage: &mut (dyn FnMut(&str) + Send),
    ) -> Result<Value, String> {
        let body = launch::image_generation_body(request)?;
        let id = request.get("modelId").map(nekko_js::display).unwrap_or_default();
        let model = self.library.find(&id).await?;
        let Some(model) = model.filter(|m| m.get("modality").and_then(Value::as_str) == Some("image")) else {
            return Err("Choose an image-generation model.".into());
        };
        if !self.model.loaded_ids().contains(&id) {
            on_stage("loading");
        }
        let preset = model.get("preset").filter(|p| !p.is_null()).cloned().unwrap_or(json!({}));
        let started = self.load(&id, preset).await;
        if started.get("ok") != Some(&Value::Bool(true)) {
            return Err(started.get("message").map(nekko_js::display).unwrap_or_default());
        }
        on_stage("generating");
        let settings = engine_settings(&self.library.settings());
        let port = settings.get("port").map(nekko_js::display).unwrap_or_default();
        let mut req = self
            .client
            .post(format!("http://127.0.0.1:{port}/v1/images/generations"))
            .header("content-type", "application/json")
            .body(body)
            .timeout(Duration::from_secs(30 * 60));
        if let Some(key) = nekko_js::truthy_str(settings.get("apiKey")) {
            req = req.header("authorization", format!("Bearer {key}"));
        }
        let clock = std::time::Instant::now();
        let res = req.send().await.map_err(|_| "fetch failed".to_string())?;
        let status = res.status();
        let mut result: Value = res.json().await.map_err(|e| e.to_string())?;
        if !status.is_success() || result.get("data").and_then(Value::as_array).is_none_or(Vec::is_empty) {
            return Err(result
                .get("error")
                .and_then(|e| e.get("message"))
                .filter(|m| !m.is_null())
                .map(nekko_js::display)
                .unwrap_or_else(|| format!("Image generation failed (HTTP {}).", status.as_u16())));
        }
        if launch::is_moss_qizhen(&id) {
            on_stage("Восстанавливаю детали и проверяю лица");
            crate::moss::finish(&mut result, request["upscale4x"] == true, request.get("preserveOriginals")).await?;
        }
        let ms = clock.elapsed().as_secs_f64() * 1000.0;
        // An edit reads its pictures first and takes longer: only a picture from words is timed.
        if request.get("refImages").and_then(Value::as_array).is_none_or(Vec::is_empty) {
            self.timed(&model, ms).await;
        }
        Ok(result)
    }

    /// Keep how long the picture or clip took against the model's file, for
    /// the recommendations' "here" figure. The model was loaded before the clock started.
    async fn timed(&self, model: &Value, ms: f64) {
        if let Some(path) = model.get("path").and_then(Value::as_str) {
            self.machine.record_picture(path, ms).await;
        }
    }

    /// The local picture models an agent can use now (`media_models`): image
    /// models in the library (not video ones) whose companion files are all
    /// on disk, or that need none: `{ id, name, capabilities, defaults }`.
    /// Whether stable-diffusion.cpp is installed is checked when one loads,
    /// not here: this runs before every chat turn and stays to file reads.
    pub async fn ready_media_models(&self) -> Vec<Value> {
        self.ready_models(false).await
    }

    /// The local video models an agent can use now (`generate_video`): as
    /// [`Server::ready_media_models`], only those whose set makes clips.
    pub async fn ready_video_models(&self) -> Vec<Value> {
        self.ready_models(true).await
    }

    async fn ready_models(&self, video: bool) -> Vec<Value> {
        let Ok(rows) = self.library.list().await else { return Vec::new() };
        let dir = self.library.models_dir();
        tokio::task::spawn_blocking(move || {
            rows.into_iter()
                .filter(nekko_remote::phone_image::eligible)
                .filter_map(|m| {
                    let id = m.get("id").map(nekko_js::display).unwrap_or_default();
                    let beside = acquire::companions_beside(&m, &[nekko_engine::folders::companions_dir(&dir, &id)]);
                    let status =
                        acquire::image_companion_status(&m, &acquire::image_companions_dir(&dir), &beside, false);
                    let (capabilities, defaults) = if launch::is_moss_qizhen(&id) {
                        (json!(["create", "edit"]), json!({"width":736,"height":1104,"steps":8,"cfgScale":1}))
                    } else if status.is_null() {
                        (json!(["create"]), json!({}))
                    } else if status["ready"] == true {
                        (status["capabilities"].clone(), status["defaults"].clone())
                    } else {
                        return None;
                    };
                    if capabilities.as_array().is_some_and(|c| c.iter().any(|x| x == "video")) != video {
                        return None;
                    }
                    let name = m.get("name").filter(|n| n.is_string()).unwrap_or(&m["id"]).clone();
                    Some(json!({ "id": id, "name": name, "capabilities": capabilities, "defaults": defaults }))
                })
                .collect()
        })
        .await
        .unwrap_or_default()
    }

    /// What the library's model can do, from its companion set (`create`,
    /// `edit`, `video`), as the desktop reads `engine:imageCompanions`; empty
    /// for a model with no known set.
    pub async fn capabilities(&self, id: &str) -> Vec<String> {
        let Ok(Some(model)) = self.library.find(id).await else { return Vec::new() };
        if launch::is_moss_qizhen(id) {
            return vec!["create".into(), "edit".into()];
        }
        acquire::image_companion_set_for(&model)
            .and_then(|s| s.get("capabilities").and_then(Value::as_array).cloned())
            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
            .unwrap_or_default()
    }

    /// One clip from a video model: loaded like an image model, then a job on
    /// its own sd-server (`/sdcpp/v1/vid_gen`), polled until it finishes.
    /// The router is not in the way: a job's status reads carry no model name
    /// for it to route by. `on_stage` hears `loading`, `generating`, and
    /// `step:<n>/<total>` as sampling moves. Dropping the future (a stopped
    /// turn) cancels the job on the server.
    pub async fn generate_video_with(
        &self,
        request: &Value,
        on_stage: &mut (dyn FnMut(&str) + Send),
    ) -> Result<Value, String> {
        let body = launch::video_generation_body(request)?;
        let id = request.get("modelId").map(nekko_js::display).unwrap_or_default();
        let model = self.library.find(&id).await?;
        let Some(model) = model.filter(|m| m.get("modality").and_then(Value::as_str) == Some("image")) else {
            return Err("Choose a video model.".into());
        };
        if !self.model.loaded_ids().contains(&id) {
            on_stage("loading");
        }
        let preset = model.get("preset").filter(|p| !p.is_null()).cloned().unwrap_or(json!({}));
        let started = self.load(&id, preset).await;
        if started.get("ok") != Some(&Value::Bool(true)) {
            return Err(started.get("message").map(nekko_js::display).unwrap_or_default());
        }
        let Some(child) = self.engine.supervisor.get(&id) else {
            return Err("The video model stopped before it could start.".into());
        };
        // Busy while the job runs, so the idle timer does not unload it under the job.
        let _busy = child.begin();
        let base = format!("http://127.0.0.1:{}", child.port);
        on_stage("generating");
        let clock = std::time::Instant::now();
        let res = self
            .client
            .post(format!("{base}/sdcpp/v1/vid_gen"))
            .header("content-type", "application/json")
            .body(body)
            .timeout(Duration::from_secs(60))
            .send()
            .await
            .map_err(|_| "The video model did not take the request.".to_string())?;
        let status = res.status();
        let job: Value = res.json().await.map_err(|e| e.to_string())?;
        let Some(job_id) = job.get("id").and_then(Value::as_str).filter(|_| status.is_success()) else {
            return Err(
                sd_error(&job).unwrap_or_else(|| format!("The clip could not be started (HTTP {}).", status.as_u16()))
            );
        };
        let cancel = CancelJob {
            client: self.client.clone(),
            url: format!("{base}/sdcpp/v1/jobs/{job_id}/cancel"),
            armed: true,
        };
        let deadline = std::time::Instant::now() + Duration::from_secs(4 * 60 * 60);
        let mut last_step = String::new();
        // Reads in a row with no job state: a server that died or was unloaded stops answering.
        let mut misses = 0u32;
        loop {
            tokio::time::sleep(Duration::from_secs(1)).await;
            if std::time::Instant::now() > deadline {
                return Err("The clip took over four hours and was stopped.".into());
            }
            if self.engine.supervisor.get(&id).is_none_or(|c| c.port != child.port) {
                return Err("The video model stopped while making the clip.".into());
            }
            let read = match self
                .client
                .get(format!("{base}/sdcpp/v1/jobs/{job_id}"))
                .timeout(Duration::from_secs(30))
                .send()
                .await
            {
                Ok(r) => r.json::<Value>().await.ok(),
                Err(_) => None,
            };
            let Some(state) = read else {
                misses += 1;
                if misses >= MAX_JOB_MISSES {
                    return Err("The video model stopped answering while making the clip.".into());
                }
                continue;
            };
            match state.get("status").and_then(Value::as_str).unwrap_or_default() {
                "completed" => {
                    let mut cancel = cancel;
                    cancel.armed = false;
                    let result = state.get("result").cloned().unwrap_or(Value::Null);
                    if result.get("b64_json").and_then(Value::as_str).is_none_or(str::is_empty) {
                        return Err("The video model finished without a clip.".into());
                    }
                    self.timed(&model, clock.elapsed().as_secs_f64() * 1000.0).await;
                    return Ok(result);
                }
                "failed" | "cancelled" => {
                    let mut cancel = cancel;
                    cancel.armed = false;
                    return Err(sd_error(&state).unwrap_or_else(|| "The clip could not be made.".into()));
                }
                // No such job (the server restarted), or an answer that is not a job.
                "" => {
                    misses += 1;
                    if misses >= MAX_JOB_MISSES {
                        return Err(
                            sd_error(&state).unwrap_or_else(|| "The video model lost track of the clip.".into())
                        );
                    }
                }
                _ => {
                    misses = 0;
                    let preview = state.get("preview").filter(|p| !p.is_null());
                    if let Some(p) = preview {
                        let step =
                            format!("step:{}/{}", nekko_js::display(&p["step"]), nekko_js::display(&p["total_steps"]));
                        if step != last_step {
                            on_stage(&step);
                            last_step = step;
                        }
                    }
                }
            }
        }
    }

    pub async fn route(&self, channel: &str, args: &[Value]) -> Result<Value, String> {
        let arg = |i: usize| args.get(i).cloned().unwrap_or(Value::Null);
        let text = |i: usize| nekko_js::display(&arg(i));
        Ok(match channel {
            "engine:status" => self.status().await,
            "engine:settings" => {
                let patch = if arg(0).is_object() { arg(0) } else { json!({}) };
                let next = self.library.save_engine(patch.clone()).await?;
                // The port, binding, key and CORS list are the listener's: re-serve, models stay.
                if self.model.is_running() && launch::reserves_endpoint(&patch) {
                    self.model.reconfigure().await;
                }
                next
            }
            "engine:residentTtl" => {
                let r = self.model.set_resident_ttl(&text(0), args.get(1));
                json!({ "ok": r["ok"], "message": r.get("message").cloned().unwrap_or(json!("")) })
            }
            "engine:generateImage" => return self.generate_image(&arg(0)).await,
            "engine:start" => self.model.start().await,
            "engine:stop" => self.model.stop().await,
            "engine:load" => {
                let params = if arg(1).is_object() { arg(1) } else { json!({}) };
                self.load(&text(0), params).await
            }
            "engine:unload" => self.model.unload(&text(0)).await,
            "engine:resident" => json!(self.model.resident()),
            "engine:running" => json!(self.model.is_running()),
            "engine:loadedIds" => json!(self.model.loaded_ids()),
            "engine:unloadAll" => self.model.unload_all().await,
            "engine:loadTimes" => Value::Object(self.model.load_times()),
            // The curated run options catalog, optionally filtered to a model key.
            // arg(0) is the model key string (e.g. "qwen3.8-27b") or absent/null for all.
            "engine:runOptions" => {
                let model_key = arg(0);
                let key = model_key.as_str().filter(|s| !s.is_empty());
                nekko_engine::run_options::list(key)
            }
            // What shutting the models down would free: their processes and
            // everything under them, and how many are mid-reply.
            "engine:memory" => {
                let children = self.engine.supervisor.list();
                let busy = children.iter().filter(|c| c.active_requests > 0).count();
                let pids: Vec<u32> = children.iter().map(|c| c.pid).collect();
                let bytes = tokio::task::spawn_blocking(move || nekko_machine::memory::tree_bytes(&pids))
                    .await
                    .map_err(|e| e.to_string())?;
                json!({ "models": children.len(), "busy": busy, "bytes": bytes })
            }
            other => return Err(format!("{other} is not a model-server channel")),
        })
    }
}

/// Status reads in a row with no job state before a clip is given up (about 30 s).
const MAX_JOB_MISSES: u32 = 30;

/// sd-server's own error message, when it gave one.
fn sd_error(v: &Value) -> Option<String> {
    v.get("error").and_then(|e| e.get("message")).and_then(Value::as_str).map(str::to_string)
}

/// Unloads a media model that displaced a model loaded before it
/// ([`Server::media_job`]): at once when the job ends, or, when a stopped turn
/// drops the job, in a task that first waits its turn in the media queue.
struct SwapBack {
    model: Arc<ModelServer>,
    media: Arc<tokio::sync::Mutex<()>>,
    before: Vec<String>,
    id: String,
    armed: bool,
}

/// Whether loading `id` pushed out a model loaded before it.
fn displaced(before: &[String], id: &str, now: &[String]) -> bool {
    !before.iter().any(|b| b == id) && before.iter().any(|b| b != id && !now.contains(b))
}

impl SwapBack {
    async fn finish(mut self) {
        self.armed = false;
        // Keep a successful MOSS session warm for the next picture. Atomic
        // releases it at the next text load, or the ordinary idle timer does.
        if !launch::is_moss_qizhen(&self.id) && displaced(&self.before, &self.id, &self.model.loaded_ids()) {
            self.model.unload(&self.id).await;
        }
    }
}

impl Drop for SwapBack {
    fn drop(&mut self) {
        if !self.armed || !displaced(&self.before, &self.id, &self.model.loaded_ids()) {
            return;
        }
        let (model, media, id) = (self.model.clone(), self.media.clone(), std::mem::take(&mut self.id));
        if let Ok(rt) = tokio::runtime::Handle::try_current() {
            rt.spawn(async move {
                let _turn = media.lock().await;
                model.unload(&id).await;
            });
        }
    }
}

/// Cancels a clip's job on its server unless disarmed: a stopped turn drops
/// the future that owns it, and the job should not keep the GPU busy for minutes.
struct CancelJob {
    client: reqwest::Client,
    url: String,
    armed: bool,
}

impl Drop for CancelJob {
    fn drop(&mut self) {
        if !self.armed {
            return;
        }
        let (client, url) = (self.client.clone(), std::mem::take(&mut self.url));
        if let Ok(rt) = tokio::runtime::Handle::try_current() {
            rt.spawn(async move {
                let _ = client.post(url).timeout(Duration::from_secs(10)).send().await;
            });
        }
    }
}

#[cfg(test)]
mod media_tests {
    use super::displaced;

    fn ids(v: &[&str]) -> Vec<String> {
        v.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn a_media_model_that_pushed_the_chat_model_out_is_swapped_back() {
        assert!(displaced(&ids(&["chat"]), "zimage", &ids(&["zimage"])));
    }

    #[test]
    fn a_media_model_that_fit_beside_the_chat_model_stays() {
        assert!(!displaced(&ids(&["chat"]), "zimage", &ids(&["chat", "zimage"])));
        assert!(!displaced(&[], "zimage", &ids(&["zimage"])));
    }

    #[test]
    fn a_media_model_already_loaded_before_the_job_stays() {
        assert!(!displaced(&ids(&["zimage", "chat"]), "zimage", &ids(&["zimage"])));
    }
}
