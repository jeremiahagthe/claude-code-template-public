# Fonts

Drop these two files here before running the pipeline:

- `Inter-Regular.ttf`
- `Inter-Bold.ttf`

Quick install:

```bash
curl -L -o Inter-Regular.ttf \
  https://github.com/rsms/inter/raw/master/docs/font-files/Inter-Regular.otf
curl -L -o Inter-Bold.ttf \
  https://github.com/rsms/inter/raw/master/docs/font-files/Inter-Bold.otf
```

(File extensions intentionally `.ttf` even though source is `.otf` — `@napi-rs/canvas` handles both. Rename if you prefer.)

Want a different font? Update `compositor.js` `style.font` defaults and register accordingly.
