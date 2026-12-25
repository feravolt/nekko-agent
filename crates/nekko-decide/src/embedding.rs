//! Local multilingual E5. The ONNX export returns token states, not sentence vectors.
use ort::{session::Session, value::Tensor};
use std::path::Path;
use tokenizers::{Tokenizer, TruncationParams};

pub const MODEL: &str = "multilingual-e5-small";
const WIDTH: usize = 384;

pub struct Embedder {
    tokenizer: Tokenizer,
    session: Session,
}

impl Embedder {
    pub fn open(dir: &Path) -> Result<Self, String> {
        let mut tokenizer = Tokenizer::from_file(dir.join("tokenizer.json")).map_err(|e| e.to_string())?;
        tokenizer.with_padding(None);
        tokenizer
            .with_truncation(Some(TruncationParams { max_length: 512, ..Default::default() }))
            .map_err(|e| e.to_string())?;
        let session = Session::builder()
            .map_err(|e| e.to_string())?
            .with_intra_threads(4)
            .map_err(|e| e.to_string())?
            .with_intra_op_spinning(false)
            .map_err(|e| e.to_string())?
            .commit_from_file(dir.join("model_int8.onnx"))
            .map_err(|e| e.to_string())?;
        let mut this = Self { tokenizer, session };
        this.embed(&["query: привет hello"])?;
        Ok(this)
    }

    /// E5 expects a query: or passage: prefix supplied by the caller.
    pub fn embed(&mut self, texts: &[&str]) -> Result<(Vec<Vec<f32>>, usize), String> {
        let mut result = Vec::with_capacity(texts.len());
        let mut tokens = 0;
        for batch in texts.chunks(8) {
            let rows = batch
                .iter()
                .map(|&s| self.tokenizer.encode(s, true))
                .collect::<Result<Vec<_>, _>>()
                .map_err(|e| e.to_string())?;
            let width = rows.iter().map(|r| r.len()).max().unwrap_or_default();
            let shape = [rows.len(), width];
            let mut ids = vec![1i64; rows.len() * width];
            let mut mask = vec![0i64; ids.len()];
            for (i, row) in rows.iter().enumerate() {
                tokens += row.len();
                for (j, &id) in row.get_ids().iter().enumerate() {
                    ids[i * width + j] = id.into();
                    mask[i * width + j] = 1;
                }
            }
            let tensor = |v: Vec<i64>| Tensor::from_array((shape, v)).map_err(|e| e.to_string());
            let outputs = self
                .session
                .run(ort::inputs! {
                    "input_ids" => tensor(ids)?,
                    "attention_mask" => tensor(mask)?,
                    "token_type_ids" => tensor(vec![0; rows.len() * width])?,
                })
                .map_err(|e| e.to_string())?;
            let (dims, data) = outputs
                .get("last_hidden_state")
                .ok_or("Missing E5 output")?
                .try_extract_tensor::<f32>()
                .map_err(|e| e.to_string())?;
            if &dims[..] != [rows.len() as i64, width as i64, WIDTH as i64] {
                return Err("Unexpected E5 output shape".into());
            }
            for (i, row) in rows.iter().enumerate() {
                let start = i * width * WIDTH;
                result.push(pool(&data[start..start + row.len() * WIDTH])?);
            }
        }
        Ok((result, tokens))
    }
}

// Mean pooling followed by L2 normalization. The common divisor cancels.
fn pool(tokens: &[f32]) -> Result<Vec<f32>, String> {
    let mut sum = vec![0f32; WIDTH];
    for row in tokens.chunks_exact(WIDTH) {
        for (cell, x) in sum.iter_mut().zip(row) {
            *cell += x;
        }
    }
    let norm = sum.iter().map(|x| x * x).sum::<f32>().sqrt();
    if !norm.is_finite() || norm == 0.0 {
        return Err("Invalid E5 embedding".into());
    }
    for cell in &mut sum {
        *cell /= norm;
    }
    Ok(sum)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalized_pool_ignores_empty_and_non_finite_outputs() {
        let mut rows = vec![0.; WIDTH * 2];
        rows[0] = 3.;
        rows[WIDTH + 1] = 4.;
        assert_eq!(pool(&rows).unwrap()[..2], [0.6, 0.8]);
        assert!(pool(&[]).is_err());
        rows[0] = f32::NAN;
        assert!(pool(&rows).is_err());
    }
}
