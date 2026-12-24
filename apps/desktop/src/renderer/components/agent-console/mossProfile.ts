import { DEFAULT_IMAGE_CHAT_PARAMS, type ImageChatParams } from '@nekko-agent/shared';

export const MOSS_ID = 'moss/MOSS-Qizhen-V4-8steps-Q8_0-ACTCAL';
export const MOSS_DEFAULTS = { width: 736, height: 1104, steps: 8, cfgScale: 1, seed: -1, enable_hr: true, upscale4x: false };

export function isMoss(id?: string) {
  return id?.toLowerCase() === MOSS_ID.toLowerCase();
}

export function selectPictureModel(
  current: ImageChatParams, modelId: string, defaults?: Pick<ImageChatParams, 'steps' | 'cfgScale'>,
): ImageChatParams {
  if (isMoss(modelId)) return { modelId, ...MOSS_DEFAULTS };
  const next = { ...(isMoss(current.modelId) ? DEFAULT_IMAGE_CHAT_PARAMS : current), modelId };
  delete next.enable_hr;
  delete next.upscale4x;
  if (defaults) Object.assign(next, { steps: defaults.steps, cfgScale: defaults.cfgScale });
  return next;
}
