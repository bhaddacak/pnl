import html
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent
site_dir = root / "site"
build_dir = root / "build"
site_dir.mkdir(exist_ok=True)
build_dir.mkdir(exist_ok=True)

SKIP_STEMS = {
    "keys", "preamble", "pnl", "pnl-base", "title",
    "copyright", "license", "colophon", "bibliography",
}

UNWRAP_MACROS = {
    "pali", "palibf", "headhl", "texthl", "textbf", "textit",
    "emph", "textsc", "mbox", "fbox", "uline", "sout", "xout",
}

DROP_MACROS = {
    "label", "phantomsection", "tocsection", "index", "glossary",
    "citealp", "citep", "citet", "autocite", "parencite", "textcite", "footcite",
    "hspace", "vspace", "stepcounter", "refstepcounter", "setcounter",
}

# Order matters: longer/more specific LaTeX accent sequences first.
ACCENT_PATTERNS = [
    (re.compile(r"\\=\s*\{?A\}?"), "Ā"),
    (re.compile(r"\\=\s*\{?I\}?"), "Ī"),
    (re.compile(r"\\=\s*\{?U\}?"), "Ū"),
    (re.compile(r"\\=\s*\{?E\}?"), "Ē"),
    (re.compile(r"\\=\s*\{?O\}?"), "Ō"),
    (re.compile(r"\\=\s*\{?a\}?"), "ā"),
    (re.compile(r"\\=\s*\{?i\}?"), "ī"),
    (re.compile(r"\\=\s*\{?u\}?"), "ū"),
    (re.compile(r"\\=\s*\{?e\}?"), "ē"),
    (re.compile(r"\\=\s*\{?o\}?"), "ō"),
    (re.compile(r"\\\.\s*\{?N\}?"), "Ṅ"),
    (re.compile(r"\\\.\s*\{?M\}?"), "Ṁ"),
    (re.compile(r"\\\.\s*\{?n\}?"), "ṅ"),
    (re.compile(r"\\\.\s*\{?m\}?"), "ṁ"),
    (re.compile(r"\\~\s*\{?N\}?"), "Ñ"),
    (re.compile(r"\\~\s*\{?n\}?"), "ñ"),
    (re.compile(r"\\d\s*\{?T\}?"), "Ṭ"),
    (re.compile(r"\\d\s*\{?D\}?"), "Ḍ"),
    (re.compile(r"\\d\s*\{?N\}?"), "Ṇ"),
    (re.compile(r"\\d\s*\{?L\}?"), "Ḷ"),
    (re.compile(r"\\d\s*\{?S\}?"), "Ṣ"),
    (re.compile(r"\\d\s*\{?M\}?"), "Ṁ"),
    (re.compile(r"\\d\s*\{?H\}?"), "Ḥ"),
    (re.compile(r"\\d\s*\{?t\}?"), "ṭ"),
    (re.compile(r"\\d\s*\{?d\}?"), "ḍ"),
    (re.compile(r"\\d\s*\{?n\}?"), "ṇ"),
    (re.compile(r"\\d\s*\{?l\}?"), "ḷ"),
    (re.compile(r"\\d\s*\{?s\}?"), "ṣ"),
    (re.compile(r"\\d\s*\{?m\}?"), "ṁ"),
    (re.compile(r"\\d\s*\{?h\}?"), "ḥ"),
    (re.compile(r"\b([dDtTnN])\\\s+([nN])\b"), r"\1ñ\2"),
]

MATH_SYMBOLS = [
    (r"\rightarrow", "→"),
    (r"\leftarrow", "←"),
    (r"\leftrightarrow", "↔"),
    (r"\Rightarrow", "⇒"),
    (r"\times", "×"),
    (r"\cdot", "·"),
]


def decode_pali_accents(s: str) -> str:
    for pat, ch in ACCENT_PATTERNS:
        s = pat.sub(ch, s)
    return s


def strip_tex_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def extract_balanced_braces(text: str, start_idx: int) -> tuple[str, int] | None:
    if start_idx >= len(text) or text[start_idx] != "{":
        return None
    depth = 0
    i = start_idx
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start_idx + 1 : i], i + 1
        i += 1
    return None


def replace_macro_balanced(text: str, macro_names: set[str], repl_fn) -> str:
    macro_re = re.compile(
        r"\\(" + "|".join(re.escape(m) for m in macro_names) + r")\*?(?=\s*[\[{])"
    )
    out = []
    pos = 0
    while pos < len(text):
        m = macro_re.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos : m.start()])
        name = m.group(1)
        cur = m.end()
        opt_arg = None
        while cur < len(text) and text[cur].isspace():
            cur += 1
        if cur < len(text) and text[cur] == "[":
            end_br = text.find("]", cur + 1)
            if end_br != -1:
                opt_arg = text[cur + 1 : end_br]
                cur = end_br + 1
                while cur < len(text) and text[cur].isspace():
                    cur += 1
        extracted = extract_balanced_braces(text, cur)
        if extracted is None:
            out.append(m.group(0))
            pos = m.end()
            continue
        inner, next_pos = extracted
        out.append(repl_fn(name, inner, opt_arg))
        pos = next_pos
    return "".join(out)


def strip_table_environments(text: str) -> str:
    env_names = (
        r"(?:tabular\*?|longtable|table\*?|array|vocabNtable|vocabTCtable|"
        r"vocabVtable|decltable|conjtable|conjextable)"
    )
    text = re.sub(
        rf"\\begin\{{{env_names}\}}(?:\[[^\]]*\])?(?:\{{[^}}]*\}})*.*?\\end\{{{env_names}\}}",
        " ",
        text,
        flags=re.S,
    )
    text = re.sub(r"\\begin\{(?:tabular|longtable|array)[^}]*\}.*", " ", text, flags=re.S)
    return text


def clean_math_fragments(text: str) -> str:
    for sym, repl in MATH_SYMBOLS:
        text = text.replace(sym, repl)
    text = re.sub(r"\$\$(.*?)\$\$", lambda m: f" {m.group(1).strip()} ", text, flags=re.S)
    text = re.sub(r"(?<!\$)\$([^$\n]+)\$(?!\$)", lambda m: m.group(1).strip(), text)
    return text


def clean_counter_artifacts(text: str) -> str:
    # Remove LaTeX counter/spacing commands that leak as text after macro stripping
    text = re.sub(r"\\theconvnum\b", "", text)
    text = re.sub(r"\\convnum\b", "", text)
    text = re.sub(r"\b(?:the)?convnum\b(?:\s+\b(?:the)?convnum\b)*\.?", "", text)
    text = re.sub(r"(?<!\w)\d+(?:mm|cm|pt|em|ex)(?=[A-ZĀĪŪĒŌ])", " ", text)
    return text


def extract_items_from_enum(text: str) -> list[str]:
    items = []
    pattern = r"\\begin\{(?:compactenum|enumerate|answerkey)\}(.*?)\\end\{(?:compactenum|enumerate|answerkey)\}"
    for block in re.findall(pattern, text, re.S):
        parts = re.split(r"\\item\s+", block)[1:]
        for part in parts:
            items.append(part.strip())
    return items


def resolve_tex_target(base_dir: Path, target: str) -> Path | None:
    target = target.strip().strip('"')
    candidates = [
        base_dir / target,
        base_dir / f"{target}.tex",
        root / target,
        root / f"{target}.tex",
    ]
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand.resolve()
    return None


def get_book_order(tex_root: Path) -> list[tuple[Path, str]]:
    visited = set()
    ordered: list[tuple[Path, str]] = []
    current_section = "Frontmatter"

    def walk(tex_path: Path):
        nonlocal current_section
        tex_path = tex_path.resolve()
        if tex_path in visited or not tex_path.exists():
            return
        visited.add(tex_path)

        active = strip_tex_comments(tex_path.read_text(encoding="utf-8"))
        tokens = re.finditer(
            r"(\\frontmatter|\\mainmatter|\\appendix|\\backmatter|\\(?:include|input|subfile)\{[^}]+\})",
            active,
        )
        for m in tokens:
            tok = m.group(0)
            if tok == r"\frontmatter":
                current_section = "Frontmatter"
            elif tok == r"\mainmatter":
                current_section = "Lessons"
            elif tok == r"\appendix":
                current_section = "Appendices"
            elif tok == r"\backmatter":
                current_section = "Backmatter"
            else:
                target = re.search(r"\{([^}]+)\}", tok).group(1)
                resolved = resolve_tex_target(tex_path.parent, target)
                if not resolved:
                    continue
                if resolved.stem not in SKIP_STEMS:
                    raw_target = resolved.read_text(encoding="utf-8")
                    if re.search(r"\\chapter\*?\{", raw_target):
                        ordered.append((resolved, current_section))
                walk(resolved)

    entry = tex_root / "pnl.tex"
    if not entry.exists():
        entry = tex_root / "pnl-base.tex"
    if entry.exists():
        walk(entry)

    seen_stems = {p.stem for p, _ in ordered}
    for p in sorted(tex_root.glob("*.tex")):
        if p.stem in seen_stems or p.stem in SKIP_STEMS:
            continue
        raw = p.read_text(encoding="utf-8")
        if re.search(r"\\chapter\*?\{", raw):
            ordered.append((p.resolve(), "Other"))
            seen_stems.add(p.stem)

    return ordered


raw_chapters: dict[str, str] = {}
label_to_slug: dict[str, str] = {}
slug_to_title_plain: dict[str, str] = {}


def _strip_common_tex_noise(s: str, label_map: dict[str, str] | None = None) -> str:
    s = strip_tex_comments(s)
    s = strip_table_environments(s)
    s = clean_math_fragments(s)
    s = re.sub(r"\\begin\{center\}(.*?)\\end\{center\}", r" \1 ", s, flags=re.S)
    s = re.sub(r"\b(m|f|nt|sg|pl|cf|e\.g|i\.e)\.\\(?=\s|$|[),;:])", r"\1.", s)
    s = re.sub(r"\\\\\s*(\[[^\]]*\])?", " <BR/> ", s)
    s = replace_macro_balanced(s, {"footnote"}, lambda _n, _inner, _opt: "")
    s = replace_macro_balanced(s, DROP_MACROS, lambda _n, _inner, _opt: "")
    s = replace_macro_balanced(s, UNWRAP_MACROS, lambda _n, inner, _opt: inner)
    s = replace_macro_balanced(
        s,
        {"ref", "pageref", "hyperref"},
        lambda _n, inner, _opt: (label_map or {}).get(inner.strip(), inner.strip().split(":")[-1]),
    )
    s = decode_pali_accents(s)
    s = s.replace("~", " ").replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "")
    s = re.sub(r"``|''", '"', s)
    s = s.replace("---", "—").replace("--", "–")
    s = re.sub(r"\\(?:addcontentsline|markboth|markright)\{[^}]*\}\{[^}]*\}(?:\{[^}]*\})?", "", s)
    s = re.sub(r"\\\s+", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?", "", s)
    s = s.replace("{", "").replace("}", "")
    s = clean_counter_artifacts(s)
    return s


def tex_to_plain_short(s: str, label_map: dict[str, str] | None = None) -> str:
    s = _strip_common_tex_noise(s, label_map)
    s = s.replace("<BR/>", " ")
    return re.sub(r"\s+", " ", s).strip()


for p in sorted(root.glob("*.tex")):
    txt = p.read_text(encoding="utf-8")
    raw_chapters[p.stem] = txt
    chap_m = re.search(r"\\chapter\*?\{", txt)
    if chap_m:
        extracted = extract_balanced_braces(txt, chap_m.end() - 1)
        if extracted:
            slug_to_title_plain[p.stem] = tex_to_plain_short(extracted[0])
    for lbl in re.findall(r"\\label\{([^}]+)\}", txt):
        label_to_slug[lbl] = p.stem

label_to_human: dict[str, str] = {}
for lbl, slug in label_to_slug.items():
    label_to_human[lbl] = slug_to_title_plain.get(slug) or lbl.split(":")[-1].replace("-", " ")


def tex_to_html(s: str, *, allow_footnotes: bool = True, format_slashes: bool = False) -> str:
    s = strip_tex_comments(s)
    s = strip_table_environments(s)
    s = clean_math_fragments(s)
    s = re.sub(r"\\begin\{center\}(.*?)\\end\{center\}", r" @@BR@@ \1 @@BR@@ ", s, flags=re.S)
    s = re.sub(r"\b(m|f|nt|sg|pl|cf|e\.g|i\.e)\.\\(?=\s|$|[),;:])", r"\1.", s)

    footnotes: list[str] = []

    def handle_fn(_name, inner, _opt):
        if not allow_footnotes:
            return ""
        idx = len(footnotes) + 1
        footnotes.append(inner)
        return f" @@FN{idx}@@ "

    s = replace_macro_balanced(s, {"footnote"}, handle_fn)
    s = replace_macro_balanced(s, DROP_MACROS, lambda _n, _inner, _opt: "")

    refs: list[tuple[str, str | None]] = []

    def handle_ref(_name, inner, _opt):
        key = inner.strip()
        slug = label_to_slug.get(key)
        text_lbl = label_to_human.get(key, key.split(":")[-1])
        idx = len(refs)
        refs.append((text_lbl, slug if (slug and slug not in SKIP_STEMS) else None))
        return f" @@REF{idx}@@ "

    s = replace_macro_balanced(s, {"ref", "pageref", "hyperref"}, handle_ref)

    urls: list[str] = []

    def handle_url(_name, inner, _opt):
        u = inner.strip()
        idx = len(urls)
        urls.append(u)
        return f" @@URL{idx}@@ "

    s = replace_macro_balanced(s, {"url"}, handle_url)

    spans: list[tuple[str, str]] = []

    def handle_unwrap(name, inner, _opt):
        idx = len(spans)
        if name == "texthl":
            spans.append(("hl-pali", inner))
        elif name == "headhl":
            spans.append(("hl-head", inner))
        elif name in {"pali", "palibf"}:
            spans.append(("pali-term", inner))
        else:
            return inner
        return f" @@SP{idx}@@ "

    for _ in range(4):
        s = replace_macro_balanced(s, UNWRAP_MACROS, handle_unwrap)

    s = re.sub(r"\\\\\s*(\[[^\]]*\])?", " @@BR@@ ", s)
    s = decode_pali_accents(s)
    s = s.replace("~", " ").replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "")
    s = re.sub(r"``|''", '"', s)
    s = s.replace("---", "—").replace("--", "–")
    s = re.sub(r"\\(?:addcontentsline|markboth|markright)\{[^}]*\}\{[^}]*\}(?:\{[^}]*\})?", "", s)
    s = re.sub(r"\\\s+", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?", "", s)
    s = s.replace("{", "").replace("}", "")
    s = clean_counter_artifacts(s)
    s = re.sub(r"\s+", " ", s).strip()

    out = html.escape(s)
    if format_slashes:
        out = re.sub(r"\s*/\s*", ' <span class="slash">/</span> ', out)

    out = re.sub(r"(?:\s*@@BR@@\s*)+", "<br>", out)
    out = re.sub(r"^(?:<br>)+|(?:<br>)+$", "", out)
    for idx, (text_lbl, slug) in enumerate(refs):
        esc_lbl = html.escape(text_lbl)
        tag = (
            f'<a class="ref-link" href="{html.escape(slug)}.html">{esc_lbl}</a>'
            if slug
            else f'<span class="ref-tag">{esc_lbl}</span>'
        )
        out = out.replace(f"@@REF{idx}@@", tag)
    for idx, u in enumerate(urls):
        esc_u = html.escape(u)
        out = out.replace(f"@@URL{idx}@@", f'<a href="{esc_u}" target="_blank" rel="noopener">{esc_u}</a>')
    for idx, (cls, inner) in enumerate(spans):
        inner_html = tex_to_html(inner, allow_footnotes=False, format_slashes=format_slashes)
        out = out.replace(f"@@SP{idx}@@", f'<span class="{cls}">{inner_html}</span>')
    for idx in range(1, len(footnotes) + 1):
        out = out.replace(f"@@FN{idx}@@", f' <a class="fn-mark" href="#fn-note" data-fn="{idx}">[{idx}]</a> ')

    if allow_footnotes and footnotes:
        fn_items = [
            f"<li>{tex_to_html(fn_raw, allow_footnotes=False, format_slashes=False)}</li>"
            for fn_raw in footnotes
        ]
        out += f'<ol class="fn-list">{"".join(fn_items)}</ol>'

    return out


keys_by_slug: dict[str, list[str]] = {}
keys_txt = raw_chapters.get("keys", "")
sec_splits = re.split(r"\\section\*\{Exercise\s+\\ref\{([^}]+)\}\}", keys_txt)
for i in range(1, len(sec_splits) - 1, 2):
    lbl = sec_splits[i].strip()
    block = sec_splits[i + 1]
    slug = label_to_slug.get(lbl, lbl.replace("chap:", ""))
    keys_by_slug[slug] = extract_items_from_enum(block)

vocab_entries = []
vocab_txt = raw_chapters.get("vocab", "")
env_pattern = r"\\begin\{(vocabNtable|vocabTCtable|vocabVtable)\}\{([^}]*)\}(.*?)\\end\{\1\}"
for env_match in re.finditer(env_pattern, vocab_txt, re.S):
    env, grp, body = env_match.groups()
    pos = "noun" if env == "vocabNtable" else ("adj" if env == "vocabTCtable" else "verb")
    body = strip_tex_comments(body)
    body = replace_macro_balanced(body, {"footnote"}, lambda _n, _inner, _opt: "")
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(("\\hline", "\\bfseries", "\\smallindent")):
            continue
        cols = [c.strip() for c in re.split(r"(?<!\\)&", re.sub(r"\\\\\s*$", "", line))]
        if len(cols) < 2:
            continue
        en = tex_to_plain_short(cols[0], label_to_human)
        pali = tex_to_plain_short(cols[1], label_to_human)
        extra = tex_to_plain_short(cols[2], label_to_human) if len(cols) > 2 else ""
        if en and pali:
            vocab_entries.append({
                "en": en,
                "pali": pali,
                "pos": pos,
                "grp": tex_to_plain_short(grp, label_to_human),
                "extra": extra,
            })

(build_dir / "vocab_bank.json").write_text(
    json.dumps(vocab_entries, indent=2, ensure_ascii=False), encoding="utf-8"
)

chapters = []
matched_keys_count = 0
seen_chapter_slugs = set()
lesson_num = 0

for p, section_label in get_book_order(root):
    if p.stem in seen_chapter_slugs:
        continue
    seen_chapter_slugs.add(p.stem)

    raw = raw_chapters.get(p.stem) or p.read_text(encoding="utf-8")
    chap_m = re.search(r"\\chapter\*?\{", raw)
    if not chap_m:
        continue
    extracted_title = extract_balanced_braces(raw, chap_m.end() - 1)
    if not extracted_title:
        continue
    title_raw, after_title = extracted_title
    title_html = tex_to_html(title_raw, allow_footnotes=False, format_slashes=False)
    title_plain = tex_to_plain_short(title_raw, label_to_human)

    num: int | None = None
    if section_label == "Lessons":
        lesson_num += 1
        num = lesson_num

    ex_raw_items = []
    for sec in re.split(r"(?=\\section\*\{Exercise)", raw)[1:]:
        ex_raw_items.extend(extract_items_from_enum(sec))

    slug_keys = keys_by_slug.get(p.stem, [])
    matched_keys_count += min(len(ex_raw_items), len(slug_keys))

    body = re.split(r"\\section\*\{Exercise", raw[after_title:], maxsplit=1)[0]
    body = strip_tex_comments(body)
    body = strip_table_environments(body)
    body = replace_macro_balanced(body, {"label", "phantomsection", "tocsection"}, lambda _n, _inner, _opt: "")
    paras = [p_txt.strip() for p_txt in re.split(r"\n\s*\n", body) if p_txt.strip()]
    rendered_paras = []
    for para in paras[:140]:
        h = tex_to_html(para, allow_footnotes=True, format_slashes=False)
        plain_check = re.sub(r"<[^>]+>", "", h).strip()
        if not plain_check or len(plain_check) <= 2:
            continue
        if re.fullmatch(r"[a-z]+:[a-z0-9_-]+", plain_check):
            continue
        if "tabular" in plain_check and "&" in plain_check:
            continue
        rendered_paras.append(f"<p>{h}</p>")

    ex_objs = []
    for i, ex in enumerate(ex_raw_items):
        key_raw = slug_keys[i] if i < len(slug_keys) else ""
        key_html = tex_to_html(key_raw, allow_footnotes=True, format_slashes=True) if key_raw else ""
        key_plain = tex_to_plain_short(key_raw, label_to_human) if key_raw else ""
        ex_objs.append({
            "num": i + 1,
            "prompt_html": tex_to_html(ex, allow_footnotes=True, format_slashes=False),
            "key_html": key_html,
            "key_plain": key_plain,
        })

    chapters.append({
        "slug": p.stem,
        "file": p.name,
        "section": section_label,
        "num": num,
        "title_html": title_html,
        "title_plain": title_plain,
        "body_html": "\n".join(rendered_paras),
        "exercises": ex_objs,
    })

(build_dir / "chapters_ordered.json").write_text(
    json.dumps(chapters, indent=2, ensure_ascii=False), encoding="utf-8"
)

CSS = """
:root { --bg:#0f172a; --panel:#1e293b; --card:#ffffff; --ink:#0f172a; --muted:#475569; --accent:#2563eb; --border:#cbd5e1; }
* { box-sizing:border-box; }
body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:#f8fafc; color:var(--ink); display:flex; min-height:100vh; }
aside.nav { width:225px; background:var(--bg); color:#e2e8f0; padding:12px; position:sticky; top:0; height:100vh; overflow:auto; flex-shrink:0; }
aside.nav input { width:100%; padding:7px 9px; border-radius:6px; border:none; margin-bottom:8px; font-size:13px; }
.nav-sec { font-size:10px; text-transform:uppercase; letter-spacing:0.08em; color:#94a3b8; margin:12px 4px 4px; font-weight:700; }
aside.nav a { display:flex; justify-content:space-between; gap:6px; color:#cbd5e1; text-decoration:none; padding:5px 7px; border-radius:6px; font-size:12.5px; line-height:1.3; }
aside.nav a:hover, aside.nav a.active { background:var(--panel); color:#fff; }
.chap-num { color:#94a3b8; margin-right:5px; font-variant-numeric:tabular-nums; }
main { flex:1; max-width:980px; margin:0 auto; padding:22px 24px 80px; min-width:0; }
aside.vocab { width:265px; background:#fff; border-left:1px solid var(--border); padding:12px; position:sticky; top:0; height:100vh; overflow:auto; flex-shrink:0; }
aside.vocab.collapsed { display:none; }
.vocab-item { border-bottom:1px solid #e2e8f0; padding:6px 2px; font-size:12.5px; display:flex; justify-content:space-between; gap:6px; align-items:flex-start; }
.vocab-pali { font-weight:600; color:var(--accent); cursor:pointer; text-align:right; word-break:break-word; }
.vocab-pali:hover { text-decoration:underline; }
.bar { position:sticky; top:0; background:#f8fafc; padding:10px 0; border-bottom:1px solid var(--border); z-index:10; display:flex; gap:6px; flex-wrap:wrap; align-items:center; }
.pali-btn { padding:4px 8px; border:1px solid var(--border); background:#fff; border-radius:5px; cursor:pointer; font-size:15px; }
.pali-btn:hover { background:#e2e8f0; }
.ex-card { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; margin:14px 0; }
.ex-card textarea { width:100%; min-height:68px; margin-top:8px; padding:10px; font-size:16px; border:1px solid var(--border); border-radius:6px; }
.actions { display:flex; gap:8px; margin-top:8px; flex-wrap:wrap; align-items:center; }
button.btn { padding:6px 12px; border:1px solid var(--border); border-radius:6px; background:#fff; cursor:pointer; font-size:13px; }
button.btn.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
.key-box { margin-top:10px; padding:10px 12px; background:#f1f5f9; border-left:4px solid var(--accent); border-radius:4px; display:none; line-height:1.55; }
.key-box.show { display:block; }
.slash { color:#64748b; font-weight:600; padding:0 2px; }
.fn-list { font-size:12px; color:var(--muted); margin:8px 0 0; padding-left:18px; }
.fn-mark { font-size:11px; text-decoration:none; color:var(--accent); }
.ref-link { color:var(--accent); text-decoration:none; border-bottom:1px dashed var(--accent); }
.ref-tag { font-family:ui-monospace,monospace; font-size:12px; color:var(--muted); }
.hl-pali { color:#1d4ed8; font-style:italic; }
"""

VOCAB_JSON = json.dumps(vocab_entries, ensure_ascii=False)

JS = f"""
const VOCAB = {VOCAB_JSON};
const NAV_SCROLL_KEY = "pnl3:navScrollTop";
let activeInput = null;
document.addEventListener("focusin", (e) => {{
  if (e.target.tagName === "TEXTAREA") activeInput = e.target;
}});
function insertText(txt) {{
  if (!activeInput) return;
  const s = activeInput.selectionStart ?? activeInput.value.length;
  const e = activeInput.selectionEnd ?? activeInput.value.length;
  activeInput.value = activeInput.value.slice(0, s) + txt + activeInput.value.slice(e);
  activeInput.focus();
  activeInput.setSelectionRange(s + txt.length, s + txt.length);
  activeInput.dispatchEvent(new Event("input"));
}}
function toggleVocab() {{
  document.getElementById("vocabDrawer").classList.toggle("collapsed");
}}
function initNavScroll() {{
  const nav = document.querySelector("aside.nav");
  if (!nav) return;
  const saved = sessionStorage.getItem(NAV_SCROLL_KEY);
  if (saved !== null) {{
    nav.scrollTop = Number(saved) || 0;
  }} else {{
    const active = nav.querySelector("a.active");
    if (active) active.scrollIntoView({{ block: "nearest" }});
  }}
  const saveScroll = () => sessionStorage.setItem(NAV_SCROLL_KEY, String(nav.scrollTop));
  nav.addEventListener("scroll", saveScroll, {{ passive: true }});
  nav.addEventListener("click", (e) => {{
    if (e.target.closest("a")) saveScroll();
  }});
  window.addEventListener("pagehide", saveScroll);
}}
function renderVocab() {{
  const q = (document.getElementById("vocabSearch").value || "").toLowerCase().trim();
  const pos = document.getElementById("vocabPos").value;
  const list = document.getElementById("vocabList");
  const filtered = VOCAB.filter(v =>
    (!pos || v.pos === pos) &&
    (!q || v.en.toLowerCase().includes(q) || v.pali.toLowerCase().includes(q) || v.grp.toLowerCase().includes(q))
  ).slice(0, 150);
  list.innerHTML = "";
  if (!filtered.length) {{
    list.innerHTML = "<p style='font-size:12px;color:#64748b'>No matches.</p>";
    return;
  }}
  for (const v of filtered) {{
    const first = v.pali.split(",")[0].split("/")[0].trim();
    const div = document.createElement("div");
    div.className = "vocab-item";
    div.title = `${{v.grp}} (${{v.pos}})`;
    const left = document.createElement("span");
    left.innerHTML = `<b>${{v.en}}</b> <small style="color:#64748b">${{v.pos}}</small>`;
    const right = document.createElement("span");
    right.className = "vocab-pali";
    right.textContent = v.pali;
    right.addEventListener("click", () => insertText(first));
    div.append(left, right);
    list.appendChild(div);
  }}
}}
function normPali(str) {{
  return str.toLowerCase().normalize("NFC").replace(/[.,!?;:"'()\\[\\]\\/\\-–—]/g, " ").replace(/\\s+/g, " ").trim();
}}
function initChapter(slug) {{
  initNavScroll();
  document.querySelectorAll(".ex-card").forEach((card) => {{
    const idx = card.dataset.idx;
    const key = `pnl3:${{slug}}:${{idx}}`;
    const ta = card.querySelector("textarea");
    const chk = card.querySelector(".done-chk");
    const keyBox = card.querySelector(".key-box");
    const scoreEl = card.querySelector(".score");
    const saved = JSON.parse(localStorage.getItem(key) || "{{}}");
    if (saved.ans) ta.value = saved.ans;
    if (saved.done) chk.checked = true;
    const save = () => localStorage.setItem(key, JSON.stringify({{ ans: ta.value, done: chk.checked }}));
    ta.addEventListener("input", save);
    chk.addEventListener("change", save);
    card.querySelector(".toggle-key").addEventListener("click", () => keyBox.classList.toggle("show"));
    card.querySelector(".check-btn").addEventListener("click", () => {{
      const u = new Set(normPali(ta.value).split(" ").filter(Boolean));
      const k = new Set(normPali(card.dataset.key || "").split(" ").filter(Boolean));
      if (!k.size) {{ scoreEl.textContent = "No key section for this chapter in keys.tex."; return; }}
      const hits = [...u].filter(w => k.has(w)).length;
      const pct = Math.round((hits / k.size) * 100);
      scoreEl.innerHTML = `Token overlap: <b>${{pct}}%</b> (Pāli sandhi/order variants may still be valid)`;
      keyBox.classList.add("show");
    }});
  }});
  updateProgress();
  renderVocab();
}}
function updateProgress() {{
  const cards = [...document.querySelectorAll(".ex-card")];
  const done = cards.filter(c => c.querySelector(".done-chk").checked).length;
  const el = document.getElementById("prog");
  if (el && cards.length) el.textContent = `Completed: ${{done}}/${{cards.length}}`;
}}
document.addEventListener("change", (e) => {{
  if (e.target.classList.contains("done-chk")) updateProgress();
}});
document.getElementById("navFilter").addEventListener("input", (e) => {{
  const q = e.target.value.toLowerCase();
  document.querySelectorAll("aside.nav a").forEach(a => {{
    a.style.display = a.textContent.toLowerCase().includes(q) ? "" : "none";
  }});
}});
document.getElementById("vocabSearch").addEventListener("input", renderVocab);
document.getElementById("vocabPos").addEventListener("change", renderVocab);
"""


def format_chap_label(c: dict) -> str:
    if c["num"] is not None:
        return f'<span class="chap-num">{c["num"]}.</span> {c["title_html"]}'
    return c["title_html"]


def nav_html(active_slug: str) -> str:
    parts = ['<aside class="nav"><input id="navFilter" placeholder="Filter chapters...">']
    last_sec = None
    for c in chapters:
        if c["section"] != last_sec:
            last_sec = c["section"]
            parts.append(f'<div class="nav-sec">{html.escape(last_sec)}</div>')
        cls = "active" if c["slug"] == active_slug else ""
        badge = f"({len(c['exercises'])})" if c["exercises"] else ""
        parts.append(
            f'<a class="{cls}" href="{c["slug"]}.html"><span>{format_chap_label(c)}</span><span>{badge}</span></a>'
        )
    parts.append("</aside>")
    return "\n".join(parts)


for c in chapters:
    ex_cards = []
    for ex in c["exercises"]:
        ex_cards.append(f"""
        <div class="ex-card" data-idx="{ex['num']}" data-key="{html.escape(ex['key_plain'])}">
          <div><b>{ex['num']}.</b> {ex['prompt_html']}</div>
          <textarea placeholder="Type your Pāli translation (click vocab words on the right to insert)..."></textarea>
          <div class="actions">
            <button class="btn primary check-btn" type="button">Check &amp; Reveal</button>
            <button class="btn toggle-key" type="button">Show/Hide Key</button>
            <label><input class="done-chk" type="checkbox"> Done</label>
            <span class="score" style="font-size:12px;color:#475569;"></span>
          </div>
          <div class="key-box">{ex['key_html'] or '<em>No key section for this chapter in keys.tex</em>'}</div>
        </div>
        """)

    toolbar = "".join(
        f'<button class="pali-btn" type="button" onclick="insertText(\'{ch}\')">{ch}</button>'
        for ch in ["ā", "ī", "ū", "ṅ", "ñ", "ṁ", "ṭ", "ḍ", "ṇ", "ḷ"]
    )

    page_title_plain = (
        f"{c['num']}. {c['title_plain']}" if c["num"] is not None else c["title_plain"]
    )

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{html.escape(page_title_plain)} — PNL 3.0</title>
  <style>{CSS}</style>
</head>
<body data-slug="{c['slug']}">
  {nav_html(c['slug'])}
  <main>
    <div class="bar">
      <strong id="prog"></strong>
      <span style="font-size:12px;color:#475569;">Insert:</span>
      {toolbar}
      <button class="btn" type="button" onclick="toggleVocab()" style="margin-left:auto;">Vocab Bank</button>
    </div>
    <div style="font-size:12px;color:#64748b;margin-top:12px;">{html.escape(c['section'])}</div>
    <h1 style="margin-top:4px;">{format_chap_label(c)}</h1>
    <details class="notes-summary" {"" if c["exercises"] else "open"}>
      <summary><b>Lesson Notes</b></summary>
      {c['body_html']}
    </details>
    <h2>Exercises ({len(c['exercises'])})</h2>
    {''.join(ex_cards) or '<p>No exercises in this chapter.</p>'}
  </main>
  <aside class="vocab" id="vocabDrawer">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong>Vocab Bank ({len(vocab_entries)})</strong>
      <button class="btn" type="button" onclick="toggleVocab()">✕</button>
    </div>
    <input id="vocabSearch" placeholder="Search English, Pāli, or group..." style="width:100%;padding:7px 9px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:6px;">
    <select id="vocabPos" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:8px;">
      <option value="">All parts of speech</option>
      <option value="noun">Nouns</option>
      <option value="adj">Adjectives</option>
      <option value="verb">Verbs</option>
    </select>
    <div id="vocabList"></div>
  </aside>
  <script>{JS}</script>
  <script>initChapter("{c['slug']}");</script>
</body>
</html>"""
    (site_dir / f"{c['slug']}.html").write_text(page, encoding="utf-8")

first_ex_chap = next((c for c in chapters if c["exercises"]), chapters[0] if chapters else None)
target_html = f"{first_ex_chap['slug']}.html" if first_ex_chap else "index.html"
(site_dir / "index.html").write_text(
    f'<meta http-equiv="refresh" content="0; url={target_html}">',
    encoding="utf-8",
)

print(
    f"Chapters ordered: {len(chapters)} | Lessons numbered: {lesson_num} "
    f"| Key sections matched: {len(keys_by_slug)} | Aligned items: {matched_keys_count} "
    f"| Vocab entries: {len(vocab_entries)}"
)
