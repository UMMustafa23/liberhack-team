# Contract: extension ↔ backend ↔ AI

Everyone builds against this file. To add or change an operation, comment on issue #1; Ulvie approves it, then this file is updated.

Sample data (made up, not a real page): [`samples/page.json`](samples/page.json) and [`samples/response.json`](samples/response.json).

## 1. Page description (extension → backend)

The content script gives every important element a `data-af-id="e12"` attribute. The AI sees only these ids. It never writes CSS selectors, HTML or JavaScript. Ids can change on every page load.

| field | type | notes |
|---|---|---|
| `url` | string | without query parameters and fragment |
| `title` | string | |
| `lang` | string | for example `"bg"` |
| `base_font_px` | number | |
| `page_colors` | `{ bg, text }` | hex colors |
| `elements` | array | up to 300 |

Each element:

| field | when | notes |
|---|---|---|
| `id` | always | `e1`, `e2`, … unique on the page |
| `tag`, `role` | always | |
| `text` | always | up to 120 characters, `""` if there is none |
| `region` | always | `header` / `nav` / `main` / `aside` / `footer` |
| `font_px` | text elements | |
| `fg`, `bg`, `contrast` | text elements | WCAG contrast ratio |
| `w`, `h` | buttons, links, fields, images | size in px |
| `src` | images | without query parameters and fragment |
| `full_text` | main paragraphs | up to 1500 characters, up to 10 paragraphs |

Never send what the user typed into fields, or other personal data (issue #27).

## 2. The request: `POST /api/adapt`

```json
{ "page": { "...": "section 1" }, "request_text": "Текстът е малък", "profile_id": null }
```

- `request_text`: up to 500 characters
- `profile_id`: optional
- Works **with or without an account**. Logged in: send `Authorization: Bearer <token>`. Without an account only preset profiles can be used

## 3. Operations (backend → extension)

The AI may return ONLY these operations. The backend throws away everything else.

### Global operations

| op | parameters (allowed range) | what it does |
|---|---|---|
| `font_scale` | `factor` (1.0–2.5) | enlarges all text |
| `spacing` | `line_height` (1.0–2.5), `letter_px` (0–5), `word_px` (0–10); at least one | loosens the text |
| `font_family` | `name`: `"readable"` / `"dyslexic"` | changes the font |
| `theme` | `name`: `"high_contrast"` / `"dark"` / `"soft"` / `"grayscale"` | color scheme |
| `enlarge_targets` | `min_px` (24–64, default 44) | bigger click targets |
| `reduce_motion` | none | stops animations and autoplay |
| `focus_highlight` | none | clear outline around keyboard focus |

### Per-element operations

| op | parameters (allowed range) | what it does |
|---|---|---|
| `emphasize` | `ids[]`, `style`: `"outline"` / `"enlarge"` / `"underline"` | makes buttons and links stand out |
| `hide` | `ids[]`, `reason` | hides ads, banners, side columns |
| `simplify` | `main_id` | reading mode: main content only |
| `rewrite_text` | `id`, `text` (plain text, up to 2000 characters) | the same content in plain language |
| `add_label` | `id`, `label` (up to 150 characters) | description for an image or a button without text |

Every id must exist in `page.elements`. `text` and `label` are plain text: the extension never inserts them as HTML.

## 4. The response

```json
{ "log_id": 17,
  "explanation": "Уголемих текста и направих бутоните по-контрастни.",
  "ops": [ { "op": "font_scale", "factor": 1.5 },
           { "op": "emphasize", "ids": ["e12", "e40"], "style": "outline" } ] }
```

- `log_id`: used by `POST /api/adapt/{log_id}/accept` when the user applies the changes
- `explanation`: in Bulgarian
- `ops`: may be empty (for example for an unclear request)

Errors: `401` invalid token, `413` request too large, `429` too many requests, `502` AI unavailable. The body is `{ "detail": "message" }`.

## 5. Saved profiles and site rules

- **Profiles** contain only **global** operations, so they work on every site
- **Site rules** (one domain) may also contain per-element operations. Because ids change, the **extension** (never the AI) adds `selectors`, a CSS selector for every id in the operation, and uses it to find the element again:

```json
{ "op": "hide", "ids": ["e9"], "reason": "реклама", "selectors": { "e9": "aside .banner" } }
```

When a site rule is saved there is no page description, so the backend checks that every id has a selector. The backend ignores `selectors` coming from the AI.
