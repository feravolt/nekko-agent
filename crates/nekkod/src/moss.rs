//! Isolated, local image finishing. The model server holds the media lock until
//! this child exits. No paths, scripts or command arguments come from prompts.
use serde_json::Value;
use std::process::Stdio;
use tokio::io::AsyncWriteExt;

/// Use only images already in this chat. Never read a model-supplied path or URL.
pub fn photo<'a>(session: &'a Value, attached: Option<&'a Value>) -> Result<&'a str, String> {
    let pictures = attached.or_else(|| {
        session.get("messages")?.as_array()?.iter().rev().find_map(|m| {
            let images = match m.get("role")?.as_str()? {
                "user" | "assistant" => m.get("images"),
                "tool" => m.pointer("/toolResult/images"),
                _ => None,
            }?;
            images.as_array().filter(|a| !a.is_empty()).map(|_| images)
        })
    });
    let list =
        pictures.and_then(Value::as_array).ok_or("Прикрепите фото или сначала создайте изображение в этом чате.")?;
    if list.len() != 1 {
        return Err("Для улучшения прикрепите одно фото.".into());
    }
    let url = list[0].as_str().unwrap_or_default();
    if url.len() > 64 * 1024 * 1024 || !nekko_remote::phone_image::edit_photo(&list[0]) {
        return Err("Нужно фото PNG, JPEG или WebP размером до 48 МБ.".into());
    }
    Ok(url)
}

pub async fn finish(result: &mut Value, upscale: bool) -> Result<(), String> {
    let app = std::env::current_exe().map_err(|e| e.to_string())?;
    let root = app.parent().ok_or("Нет каталога движков Неко")?;
    let python = root.join("atomic/python/python.exe");
    let script = root.join("diffusion/moss.py");
    if !python.is_file() || !script.is_file() {
        return Err("Для обработки MOSS нужны оба комплектных движка Неко.".into());
    }
    let png = result["data"][0]["b64_json"].take();
    let input = png.as_str().ok_or("SD не вернул изображение MOSS")?;
    let mut cmd = tokio::process::Command::new(python);
    cmd.args(["-I", "-B", "-X", "utf8"]).arg(script);
    if upscale {
        cmd.arg("--upscale4x");
    }
    #[cfg(windows)]
    cmd.creation_flags(0x0800_0000);
    let mut worker = cmd
        .current_dir(root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .kill_on_drop(true)
        .spawn()
        .map_err(|e| format!("Не удалось запустить обработку MOSS. {e}"))?;
    let output = tokio::time::timeout(std::time::Duration::from_secs(600), async move {
        let mut pipe = worker.stdin.take().ok_or("Нет входного канала MOSS")?;
        let sent = pipe.write_all(input.as_bytes()).await;
        drop(pipe);
        let out = worker.wait_with_output().await.map_err(|e| e.to_string())?;
        if out.status.success() {
            sent.map_err(|e| e.to_string())?;
        }
        Ok::<_, String>(out)
    })
    .await
    .map_err(|_| "Превышено время обработки MOSS")??;
    let mut data: Value = serde_json::from_slice(&output.stdout)
        .map_err(|_| "Обработка MOSS прервана. Проверьте файлы моделей и свободную память.")?;
    if !output.status.success() || !data["b64_json"].is_string() {
        return Err(data["error"].as_str().unwrap_or("Ошибка обработки MOSS").into());
    }
    result["data"][0]["b64_json"] = data["b64_json"].take();
    result["moss"] = data["stats"].take();
    Ok(())
}
