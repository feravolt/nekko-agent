// English fixtures should read the same on Windows and Linux. Locale-specific
// fixtures supply window.nekkoChrome.systemLanguages or an explicit setting.
if (typeof navigator !== 'undefined') {
  Object.defineProperties(navigator, {
    language: { configurable: true, value: 'en-US' },
    languages: { configurable: true, value: ['en-US'] },
  });
}

// ICU on Windows ignores LANG. Give English snapshot tests the same default
// date, number and currency formats as the Linux runner. Keep explicit locales.
if (new Intl.NumberFormat().resolvedOptions().locale !== 'en-US') {
  for (const name of ['DateTimeFormat', 'NumberFormat']) {
    const Native = Intl[name];
    Intl[name] = new Proxy(Native, {
      construct: (target, [lang = 'en-US', options], ctor) => Reflect.construct(target, [lang, options], ctor),
      apply: (target, receiver, [lang = 'en-US', options]) => Reflect.apply(target, receiver, [lang, options]),
    });
  }
  for (const [type, methods] of [[Number, ['toLocaleString']], [Date, ['toLocaleString', 'toLocaleDateString', 'toLocaleTimeString']]]) {
    for (const name of methods) {
      const native = type.prototype[name];
      type.prototype[name] = function (lang = 'en-US', options) { return native.call(this, lang, options); };
    }
  }
}
