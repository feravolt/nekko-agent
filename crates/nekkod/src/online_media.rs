//! Only explicit desktop media turns may use the owner's per-device routes.
//! No cloud credentials, agent tools, implicit transcript or phone requests.
use serde_json::{Value, json};
use std::{path::PathBuf, process::Stdio, time::Duration};
use tokio::io::AsyncWriteExt;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Route {
    Local,
    Fallback,
    Online,
    Blocked,
}

fn choice(settings: &Value, action: &str, private: bool) -> Route {
    if settings["enabled"] != true {
        return Route::Local;
    }
    let key = match action {
        "generate" => "image",
        "edit" | "combine" => "edit",
        "enhance" => "enhance",
        "film" | "animate" => "video",
        "sfx" | "music" => action,
        _ => return Route::Local,
    };
    match settings["routes"][key].as_str() {
        Some("online") if private => Route::Blocked,
        Some("online") => Route::Online,
        _ if private => Route::Local,
        Some("auto") => Route::Fallback,
        _ => Route::Local,
    }
}

pub fn route(session: &Value, action: &str) -> Route {
    if action.is_empty() {
        return Route::Local;
    }
    let file = std::env::var_os("NEKKO_FILMS_DIR")
        .map(PathBuf::from)
        .and_then(|p| p.parent().map(|d| d.join("media-routing.json")));
    let config = file.and_then(|p| std::fs::read(p).ok()).and_then(|v| serde_json::from_slice(&v).ok());
    let private = nekko_js::truthy(session.get("incognito"))
        || crate::connections::offline(session)
        || !nekko_net::allowed("models")
        || session["privacy"]["mode"].as_str().is_some_and(|m| m != "off");
    choice(&config.unwrap_or(Value::Null), action, private)
}

pub async fn generate(session: &Value, action: &str, request: &Value, source: Option<&str>) -> Result<Value, String> {
    if !matches!(route(session, action), Route::Online | Route::Fallback) {
        return Err("Отправка медиа в сеть отключена.".into());
    }
    let bin = std::env::current_exe().map_err(|e| e.to_string())?;
    let bin = bin.parent().ok_or("Не найден каталог приложения")?;
    let mut cmd = tokio::process::Command::new(bin.join("atomic/python/python.exe"));
    cmd.args(["-I", "-B", "-X", "utf8"]).arg(bin.join("online_media.py"));
    #[cfg(windows)]
    cmd.creation_flags(0x0800_0000);
    let mut worker = cmd
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .kill_on_drop(true)
        .spawn()
        .map_err(|_| "Не удалось запустить модуль онлайн-медиа.")?;
    let job = json!({
        "kind":action, "text":request["prompt"], "width":request["width"], "height":request["height"],
        "seed":request["seed"], "upscale":request["upscale4x"],
        "images":if let Some(photo) = source { json!([photo]) } else { request["refImages"].clone() }
    });
    let run = async move {
        let mut input = worker.stdin.take().ok_or("Нет входного канала")?;
        input.write_all(job.to_string().as_bytes()).await.map_err(|_| "Ошибка отправки задания")?;
        drop(input);
        let out = worker.wait_with_output().await.map_err(|_| "Ошибка онлайн-медиа")?;
        let result: Value = serde_json::from_slice(&out.stdout).map_err(|_| "Не удалось прочитать ответ сервиса.")?;
        if let Some(message) = result["error"].as_str() {
            return Err(message.to_string());
        }
        if !out.status.success() || !result["provider"].is_string() {
            return Err("Нет результата от сервиса.".into());
        }
        Ok(result)
    };
    tokio::time::timeout(Duration::from_secs(330), run).await.map_err(|_| "Сервис не ответил за 5 минут.")?
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn explicit_desktop_media_only() {
        let mut config =
            json!({"enabled":true,"routes":{"video":"auto","image":"online","edit":"auto","music":"other"}});
        for action in ["animate", "film", "combine", "edit"] {
            assert_eq!(choice(&config, action, false), Route::Fallback);
            assert_eq!(choice(&config, action, true), Route::Local);
        }
        for action in ["", "text", "music", "sfx", "tts"] {
            assert_eq!(choice(&config, action, false), Route::Local);
        }
        assert_eq!(choice(&config, "generate", false), Route::Online);
        assert_eq!(choice(&config, "generate", true), Route::Blocked);
        config["enabled"] = json!(false);
        assert_eq!(choice(&config, "generate", false), Route::Local);
    }
}
