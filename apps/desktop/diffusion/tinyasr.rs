//! Private pipe for the Windows desktop. No microphone, files from callers or network.
use std::fs::{metadata, read};
use std::io::{self, Read, Write};
use tinyasr::{Files, Models, Transcription, DEFAULT_BEAM};

fn weights(path: &str, size: u64) -> io::Result<Vec<u8>> {
    if metadata(path)?.len() != size {
        return Err(io::ErrorKind::InvalidData.into());
    }
    read(path)
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let vad = weights("silero_vad.onnx", 2_204_103)?;
    let mut models = Models::load(Files { asr: &weights("en-ru-uk.tzf", 38_257_705)?, vad: &vad })?;
    let mut lid = tinyasr::lid::Model::from_bytes(&weights("tinylid.bin", 4_443_098)?)?;
    lid.set_vad(&vad)?;
    let threads = std::thread::available_parallelism().map_or(4, usize::from).min(8);
    models.set_threads(threads);
    lid.set_threads(threads);

    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    writeln!(output, "{{\"ready\":true,\"gpu\":false}}")?;
    output.flush()?;
    let mut header = [0; 4];
    let mut bytes = Vec::new();
    let mut pcm = Vec::new();
    while input.read_exact(&mut header).is_ok() {
        let n = u32::from_le_bytes(header) as usize;
        if !(2..=4_000_000).contains(&n) || n % 2 != 0 {
            return Err("invalid PCM frame".into());
        }
        bytes.resize(n, 0);
        input.read_exact(&mut bytes)?;
        pcm.clear();
        pcm.extend(bytes.chunks_exact(2)
            .map(|p| i16::from_le_bytes([p[0], p[1]]) as f32 / 32768.0));
        let mut text = String::new();
        if let Some((lang, _)) = lid.detect(&pcm, &["ru", "en"]) {
            let mut tr = Transcription::new(&models, &lang, DEFAULT_BEAM)?;
            tr.push(&pcm);
            tr.finish();
            for word in tr.flatten() {
                if !word.join && !text.is_empty() {
                    text.push(' ');
                }
                text.push_str(&word.text);
            }
        }
        // The host consumes one JSON object per line. Audio and words stay off stderr.
        let line = text.replace(char::is_control, " ").replace('\\', "\\\\").replace('"', "\\\"");
        writeln!(output, "{{\"text\":\"{line}\"}}")?;
        output.flush()?;
    }
    Ok(())
}

fn main() {
    if run().is_err() {
        std::process::exit(1);
    }
}
