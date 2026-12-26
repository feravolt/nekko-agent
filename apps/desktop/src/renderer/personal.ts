// Set by the isolated desktop preload before the first paint, including splash.
export const localArt = typeof window === 'undefined' ? undefined : window.nekkoArt;
export const productName = localArt ? 'Nekko Agent' : 'FeraVolt AIO';
export const mascotHead = localArt?.face ?? 'M5 12L9 8H15V5H14V3H18V5H17V8H23L27 12V14H29V20H27V22L24 25H8L5 22V20H3V14H5Z';
