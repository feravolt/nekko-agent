const models = { film: 'studio/wan22', music: 'studio/ace-step', sfx: 'studio/sa3' };
const want = /^(?:(?:создай|сгенерируй|сделай|сними|запиши|сочини|спой|напиши|синтезируй)(?:те)?(?:\s+мне)?|хочу|(?:create|make|generate|compose|sing|render|produce)(?:\s+me)?)\s+/iu;

/** Only an explicit media command leaves the normal text path. */
export function localMedia(raw: string, attached: boolean) {
  const prompt = raw.trim().replace(/^(?:пожалуйста|please)[, ]+\s*/iu, '');
  const command = prompt.replace(want, '');
  const rest = command.replace(/^(?:(?:an?|the)\s+)?(?:(?:\d+|one|two|three|four|five)[ -](?:second|minute|секунд|минут)\S*|(?:одно|двух|тр[её]х|четыр[её]х|пяти)?минутн\S*)\s+/iu, '');
  let kind: keyof typeof models;
  const frame = /(?:фото|картинк|сним[ок]|изображени|\b(?:photo|picture|image|frame)\b)/iu.test(prompt);
  const animate = (attached || frame) && /^(?:оживи(?:те)?|анимируй(?:те)?|animate)(?=$|[\s,.!:])/iu.test(prompt);
  if (animate || /^(?:видео (?:из|по) (?:этого |этому )?фото|video from (?:this |the )?(?:image|photo))/iu.test(prompt)) kind = 'film';
  else if (command === prompt && !/^(?:видео|музыка|песня|звук|video|music|song|sfx)\s*[:—]/iu.test(prompt)) return null;
  else if (/^(?:(?:an?|the|коротк\S+|вертикальн\S+|горизонтальн\S+|музыкальн\S+|коротеньк\S+|short|portrait|vertical|music|\d+[- ](?:second|секунд)\S*)\s+){0,3}(?:видео(?:ролик)?|ролик|клип|анимацию|фильм|video|clip|movie|animation|film)(?=$|[\s:,.!—])/iu.test(rest)) kind = 'film';
  else if (/^(?:(?:an?|the|коротк\S+|звуков\S+|sound|short)\s+){0,2}(?:звук[и]?|шум|эффект[ы]?|sound(?:\s+effects?)?|sfx|audio effect)(?=$|[\s:,.!—])/iu.test(rest)) kind = 'sfx';
  else if (/^(?:(?:an?|the|short|new|original|instrumental|коротк\S+|русск\S+|английск\S+|инструментальн\S+|фонов\S+|нов\S+|весёл\S+|грустн\S+|рок|поп|рэп|rock|rap|pop|jazz)[ -]+){0,3}(?:музык[ау]|песн[юя]|трек|бит|мелодию|саундтрек|композицию|инструментал|song|music|track|melody|beat|soundtrack|instrumental)(?=$|[\s:,.!—])/iu.test(rest)
    && !/^(?:напиши|сочини)\s+(?:песню|трек)\s+(?:текстом|в виде текста)/iu.test(prompt)) kind = 'music';
  else return null;
  const localAction = kind === 'film' && (attached || animate || (frame && /(?:из|по|from|using|based on)\s+/iu.test(prompt))) ? 'animate' as const : kind;
  return { localAction, params: { modelId: models[kind], width: 832, height: 512, steps: 4, cfgScale: 1, seed: -1 } };
}

export function wanTurn(attached: boolean) {
  return { localAction: attached ? 'animate' as const : 'film' as const,
    params: { modelId: models.film, width: 832, height: 512, steps: 4, cfgScale: 1, seed: -1 } };
}
