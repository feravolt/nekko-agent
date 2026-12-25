import { MOSS_DEFAULTS, MOSS_ID } from './mossProfile.js';

const enhance = /^(?:(?:улучши(?:те)?|повысь(?:те)?|подними(?:те)?|восстанови(?:те)?)\s+(?:качество|чёткость|четкость|детали|разрешение|фото|снимок|фотографию|изображение|картинку|это фото|этот снимок)|(?:сделай\s+)?(?:апскейл|апскейль|увеличь(?:те)?\s+(?:фото|снимок|изображение|картинку|в\s*4))|(?:enhance|restore|upscale)\s+(?:(?:this|the|my)\s+)?(?:image|photo|picture))(?=$|[\s.,!?:])/iu;
const create = /^(?:нарисуй(?:те)?|изобрази(?:те)?|(?:создай(?:те)?|сделай(?:те)?|сгенерируй(?:те)?)\s+(?:мне\s+)?(?:(?:фотореалистичн|реалистичн)(?:ое|ую)\s+)?(?:фото(?:графию)?|изображение|картинку|портрет|иллюстрацию|рисунок)|(?:generate|create|draw|make)\s+(?:(?:an?|the)\s+)?(?:picture|photo|image|portrait))(?=$|[\s.,!?:])/iu;
const noEnlarge = /(?:без\s+(?:увеличения|апскейла)|(?:исходн|оригинальн)(?:ый|ом)\s+размер|не\s+увеличивай|без изменения размера|[1][xх×]|[xх×]1|original size|no upscale)/iu;
const enlarge = /(?:апскейл|upscale|4\s*[xх×]|[xх×]\s*4|в\s*4\s*раза)/iu;

const imageNoun = /(?:фото|сним[ок]|изображени|картинк|портрет|\b(?:photos?|pictures?|images?|portraits?)\b)/iu;
const edit = /^(?:(?:подправь|измени|отредактируй|перерисуй|перекрась|замени|смени|убери|удали|добавь|поменяй|перенеси|стилизуй|преврати)(?:те)?|edit|redraw|repaint|recolor|replace|remove|change|add|restyle|turn)(?=$|[\s:,.!])/iu;
const combine = /^(?:(?:объедини|совмести|соедини|смешай|скомбинируй|склей|сделай коллаж)(?:те)?|combine|merge|blend|mix)(?=$|[\s:,.!])/iu;

/** Only explicit creative requests take the local shortcut. */
export function localPicture(text: string, attached: boolean, photoMode: boolean, selected4x = false) {
  const prompt = text.trim().replace(/^(?:пожалуйста|please)[, ]+\s*/iu, '');
  if (/^(?:улучши(?:те)?|повысь(?:те)?)\s+качество\s+(?:кода|текста|перевода|звука|аудио|видео|связи|ответа|работы)/iu.test(prompt)) return null;
  const restore = enhance.test(prompt) || (attached && /^(?:улучши(?:те)?|увеличь(?:те)?|enhance|upscale|[xх×]4|4[xх×])[\s.!]*$/iu.test(prompt));
  const reference = attached || imageNoun.test(prompt);
  const mix = !photoMode && reference && combine.test(prompt);
  const modify = !photoMode && ((reference && edit.test(prompt)) || /^(?:img2img|image[- ]to[- ]image|image edit)\s*:/iu.test(prompt)
    || (attached && (/^(?:сделай(?:те)?|make)\s+(?:фон|его|её|ее|это|the background|it)\s/iu.test(prompt) || create.test(prompt))));
  if (!restore && !mix && !modify && (photoMode || attached || !create.test(prompt))) return null;
  if (!restore && /^(?:нарисуй|изобрази)\s+(?:график|диаграмму|схему|таблицу|в\s+коде|в\s+svg)(?:\s|$)/iu.test(prompt)) return null;
  const upscale4x = !noEnlarge.test(prompt) && (restore || selected4x || (!mix && !modify && !attached) || enlarge.test(prompt));
  const localAction = restore ? 'enhance' as const : mix ? 'combine' as const : modify ? 'edit' as const : 'generate' as const;
  return { localAction, params: { modelId: MOSS_ID, ...MOSS_DEFAULTS, upscale4x } };
}
