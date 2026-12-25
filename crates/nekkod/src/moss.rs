//! Isolated, local image finishing. The model server holds the media lock until
//! this child exits. No paths, scripts or command arguments come from prompts.
use serde_json::Value;
use std::process::Stdio;
use tokio::io::AsyncWriteExt;

/// The bundled worker distinguishes uniform pixels from a broken model or missing file.
/// Only SD sampling can retry this particular error. Enhancement always runs just once.
pub fn blank_frame(error: &str) -> bool {
    error.starts_with("Не удалось обработать кадр MOSS. Однотонное изображение.")
}

/// Only modify the transient local provider request, never the persisted user turn.
/// An explicit attachment or a newer picture from another source takes precedence.
pub fn attach_requested_frame(messages: &mut [Value]) {
    let Some((question, history)) = messages.split_last_mut() else { return };
    if question["role"] != "user" || question["images"].as_array().is_some_and(|v| !v.is_empty()) {
        return;
    }
    let text = question["content"].as_str().unwrap_or_default().trim().to_lowercase();
    let subject = [
        "фото",
        "картинк",
        "снимк",
        "снимок",
        "кадр",
        "изображени",
        "рисунк",
        "рисунок",
        "photo",
        "picture",
        "image",
        "frame",
    ];
    let intent = [
        "что",
        "кто",
        "где",
        "како",
        "каки",
        "кака",
        "сколько",
        "опиши",
        "посмотри",
        "прочитай",
        "рассмотри",
        "видишь",
        "проанализируй",
        "распознай",
        "what",
        "how many",
        "which",
        "who",
        "describe",
        "look at",
        "read the",
    ];
    if !subject.iter().any(|w| text.contains(w)) || !intent.iter().any(|w| text.contains(w)) {
        return;
    }
    let Some(last) = history.iter().rev().find(|m| {
        [&m["images"], &m["toolResult"]["images"]].iter().any(|v| v.as_array().is_some_and(|a| !a.is_empty()))
    }) else {
        return;
    };
    let generated = last["role"] == "assistant" && last["generated"]["moss"].is_object();
    let produced = last["role"] == "tool"
        && matches!(last["toolResult"]["toolName"].as_str(), Some("generate_image" | "enhance_image"));
    let images = if generated {
        &last["images"]
    } else if produced {
        &last["toolResult"]["images"]
    } else {
        return;
    };
    if let Ok(uri) = photo(&Value::Null, Some(images)) {
        question["images"] = serde_json::json!([uri]);
    }
}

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
        return Err("Уточните, какой снимок использовать. Прикрепите одно фото.".into());
    }
    let url = list[0].as_str().unwrap_or_default();
    if url.len() > 64 * 1024 * 1024 || !nekko_remote::phone_image::edit_photo(&list[0]) {
        return Err("Нужно фото PNG, JPEG или WebP размером до 48 МБ.".into());
    }
    Ok(url)
}

pub async fn finish(result: &mut Value, upscale: bool, protect: Option<&Value>) -> Result<(), String> {
    let app = std::env::current_exe().map_err(|e| e.to_string())?;
    let root = app.parent().ok_or("Нет каталога движков Неко")?;
    let python = root.join("atomic/python/python.exe");
    let script = root.join("diffusion/moss.py");
    if !python.is_file() || !script.is_file() {
        return Err("Для обработки MOSS нужны оба комплектных движка Неко.".into());
    }
    let png = result["data"][0]["b64_json"].take();
    let input = png.as_str().ok_or("SD не вернул изображение MOSS")?;
    let envelope;
    let input = if let Some(options) = protect {
        envelope =
            serde_json::to_string(&serde_json::json!({"frame":input,"protect":options})).map_err(|e| e.to_string())?;
        envelope.as_str()
    } else {
        input
    };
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

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_local_follow_up_uses_the_latest_picture_but_not_a_path_or_an_older_frame() {
        let uri = "data:image/png;base64,iVBORw0KGgo=";
        let picture = json!({"role":"assistant","generated":{"moss":{}},"images":[uri]});
        let question = json!({"role":"user","content":"Что изображено на последней фотографии?"});
        let mut pair = [picture.clone(), question.clone()];
        attach_requested_frame(&mut pair);
        assert_eq!(pair[1]["images"], json!([uri]));
        let mut unrelated = [picture.clone(), json!({"role":"user","content":"Сколько будет 2 + 2?"})];
        attach_requested_frame(&mut unrelated);
        assert!(unrelated[1]["images"].is_null());
        let mut own = [picture.clone(), json!({"role":"user","content":"Опиши фото","images":["new"]})];
        attach_requested_frame(&mut own);
        assert_eq!(own[1]["images"], json!(["new"]));
        let mut newer =
            [picture, json!({"role":"assistant","generated":{"moss":{}},"images":["file:///photo"]}), question];
        attach_requested_frame(&mut newer);
        assert!(newer[2]["images"].is_null());
    }

    #[test]
    fn only_blank_generation_is_retryable() {
        assert!(blank_frame(
            "Не удалось обработать кадр MOSS. Однотонное изображение. Проверьте исходное фото или параметры генерации."
        ));
        assert!(!blank_frame("Не удалось обработать кадр MOSS. Нет файлов моделей."));
    }
}
