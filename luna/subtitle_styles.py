# Copyright (C) 2026 Miqdad
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of Luna. See LICENSE and NOTICE at the repository root.

"""Unified v3.4.0 subtitle preset registry, deterministic editorial planner,
and libass / FFmpeg filter-graph builders for Luna Studio.

All 8 new styles match the approved clean-room OFL specifications:
spotlight (sub1), stacked (sub2), punch (sub3), emerald (sub4),
editorial (sub5), headline (sub6), invert (sub7), marker (sub9),
alongside the original selene preset.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import re
import struct
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

STUDIO_FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")

STUDIO_SUB_LEGACY_ALIASES: Dict[str, str] = {
    "luna-karaoke": "spotlight",
    "luna-clean": "stacked",
    "luna-focus": "headline",
}

STUDIO_SUB_PRESETS: Dict[str, Dict[str, Any]] = {
    "selene": {
        "id": "selene",
        "label": "Selene",
        "font_family": "Montserrat",
        "color": "#FFFFFF",
        "highlight_color": "#FFFFFF",
        "outline_color": "#000000",
        "outline_px": 2,
        "box": False,
        "uppercase": False,
        "words_per_line": 4,
        "font_scale": 0.034,
        "default_y": 78.0,
    },
    "spotlight": {
        "id": "spotlight",
        "label": "Spotlight",
        "font_family": "Plus Jakarta Sans ExtraBold",
        "color": "#FFFFFF",
        "highlight_color": "#FFE800",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 5,
        "font_scale": 0.044,
        "default_y": 70.5,
    },
    "stacked": {
        "id": "stacked",
        "label": "Stacked",
        "font_family": "Inter Black",
        "color": "#FFFFFF",
        "highlight_color": "#D6D6D6",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 6,
        "font_scale": 0.051,
        "default_y": 69.8,
    },
    "punch": {
        "id": "punch",
        "label": "Punch",
        "font_family": "Inter Black",
        "color": "#FFFFFF",
        "highlight_color": "#FFB25C",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 5,
        "font_scale": 0.059,
        "default_y": 63.2,
    },
    "emerald": {
        "id": "emerald",
        "label": "Emerald",
        "font_family": "Playfair Display Black",
        "color": "#FFFFFF",
        "highlight_color": "#16EA14",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 4,
        "font_scale": 0.099,
        "default_y": 61.6,
    },
    "editorial": {
        "id": "editorial",
        "label": "Editorial",
        "font_family": "Playfair Display",
        "color": "#F5F4EB",
        "highlight_color": "#F7F3DA",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 6,
        "font_scale": 0.074,
        "default_y": 60.7,
    },
    "headline": {
        "id": "headline",
        "label": "Headline",
        "font_family": "Anton",
        "color": "#FFFFFF",
        "highlight_color": "#FFFFFF",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": True,
        "words_per_line": 5,
        "font_scale": 0.119,
        "default_y": 67.4,
    },
    "invert": {
        "id": "invert",
        "label": "Invert",
        "font_family": "Inter Black",
        "color": "#FFFFFF",
        "highlight_color": "#FA9870",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 3,
        "font_scale": 0.076,
        "default_y": 64.8,
    },
    "marker": {
        "id": "marker",
        "label": "Marker",
        "font_family": "Kalam",
        "color": "#FFFFFF",
        "highlight_color": "#FFE400",
        "outline_color": "#000000",
        "outline_px": 0,
        "box": False,
        "uppercase": False,
        "words_per_line": 5,
        "font_scale": 0.050,
        "default_y": 67.6,
    },
}

_CLAUSE_BREAK_WORDS = {
    "kalau", "kalo", "tapi", "tetapi", "karena", "karna", "ketika", "misalnya",
    "gimana", "bagaimana", "peduli", "bahkan", "atau", "mungkin", "padahal",
    "sementara", "and", "but", "because", "when", "if", "while", "however",
    "then", "so",
}

ANIMATED_SUB_STYLES = {
    "spotlight",
    "stacked",
    "punch",
    "emerald",
    "editorial",
    "headline",
    "invert",
    "marker",
}

_HERO_STOPWORDS = {
    "lu", "lo", "gue", "gua", "gw", "aku", "kamu", "dia", "nya", "nih", "tuh",
    "sih", "deh", "dong", "kok", "ya", "yang", "yg", "dan", "di", "ke", "dari",
    "ini", "itu", "gak", "ga", "gk", "nggak", "enggak", "tidak", "tak", "tdk",
    "bukan", "jangan", "apa", "aja", "saja", "ada", "jadi", "sama", "untuk",
    "buat", "kalau", "kalo", "tapi", "tetapi", "atau", "dengan", "pada", "dalam",
    "bahkan", "banyak", "kata", "orang", "misalnya", "gimana", "bagaimana",
    "cuma", "cuman", "emang", "memang", "banget", "paling", "udah", "sudah",
    "belum", "lagi", "terus", "trus", "lalu", "nanti", "tadi", "dulu",
    "sekarang", "semua", "bisa", "harus", "mau", "pengen", "ingin", "tau",
    "tahu", "lihat", "liat", "bilang", "tanya", "punya", "kasih", "ambil",
    "bikin", "pakai", "pake", "kayak", "kaya", "seperti", "gitu", "gini",
    "begitu", "begini", "disini", "sini", "situ", "sana", "mereka", "kalian",
    "kita", "kami", "saya", "tem", "ca", "lah", "kan", "pun", "mah", "kek",
    "mungkin", "selama", "pernah", "selalu", "juga", "hanya", "masih", "sangat",
    "terlalu", "teralu", "karena", "karna", "ketika", "saat", "waktu", "tentang",
    "antara", "supaya", "agar", "biar", "meski", "padahal", "sementara", "the",
    "a", "an", "to", "of", "in", "on", "at", "is", "are", "was", "were", "be",
    "and", "or", "but", "if", "it", "this", "that", "you", "your", "we", "they",
    "them", "their", "my", "i", "so", "do", "for", "with", "not", "no", "just",
    "very", "really", "actually", "literally", "like", "know", "think", "want",
    "make", "take", "give", "come", "have", "has", "had", "will", "would",
    "could", "should", "about", "into", "over", "after", "before", "from",
    "what", "when", "where", "which", "while", "how", "why", "who", "then",
    "than", "more", "most", "some", "many", "much", "even", "also", "only",
    "still", "never", "ever", "always", "here", "there",
}

_INVERT_COLORS = [
    ("#FA9870", "&H7098FA&"),
    ("#8E6EB4", "&HB46E8E&"),
    ("#FFFFFF", "&HFFFFFF&"),
]

_TTF_METRICS_CACHE: Dict[str, Tuple[int, int, int]] = {}
_PIL_FONT_CACHE: Dict[Tuple[str, float], Any] = {}


def resolve_sub_style(raw: Any, default: str = "none") -> str:
    """Resolve canonical style key or transparent legacy alias."""
    key = str(raw or "").strip().lower()
    if not key or key == "none":
        return "none"
    if key in STUDIO_SUB_PRESETS:
        return key
    if key in STUDIO_SUB_LEGACY_ALIASES:
        return STUDIO_SUB_LEGACY_ALIASES[key]
    return default


def get_studio_sub_presets() -> List[Dict[str, Any]]:
    """Return available subtitle preset descriptors for Studio UI."""
    return [
        {
            "id": p["id"],
            "label": p["label"],
            "fontFamily": p["font_family"],
            "color": p["color"],
            "highlightColor": p["highlight_color"],
            "box": p["box"],
            "uppercase": p["uppercase"],
            "wordsPerLine": p["words_per_line"],
            "defaultY": float(p.get("default_y", 78.0)),
        }
        for p in STUDIO_SUB_PRESETS.values()
    ]


def _escape_ffmpeg_filter_path(path: str) -> str:
    return path.replace("\\", "/").replace(":", r"\:").replace("'", r"'\\\''")


def _esc_ass(text: str) -> str:
    return str(text or "").replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _ts_ass(sec: float) -> str:
    sec = max(0.0, float(sec))
    cs = int(round(sec * 100.0))
    h = cs // 360000
    cs %= 360000
    m = cs // 6000
    cs %= 6000
    s = cs // 100
    cs %= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _alpha_tag(alpha_01: float) -> str:
    a = max(0, min(255, int(round((1.0 - float(alpha_01)) * 255.0))))
    return f"&H{a:02X}&"


def _snap_cs(sec: float) -> float:
    return round(max(0.0, float(sec)) * 100.0) / 100.0


def _dlg(layer: int, t0: float, t1: float, style: str, text: str) -> str:
    return f"Dialogue: {layer},{_ts_ass(t0)},{_ts_ass(t1)},{style},,0,0,0,,{text}"


def _read_ttf_metrics(ttf_path: str) -> Tuple[int, int, int]:
    if ttf_path in _TTF_METRICS_CACHE:
        return _TTF_METRICS_CACHE[ttf_path]
    with open(ttf_path, "rb") as fh:
        data = fh.read()
    nt = struct.unpack_from(">H", data, 4)[0]
    tabs: Dict[str, Tuple[int, int]] = {}
    for i in range(nt):
        off = 12 + i * 16
        tag = data[off : off + 4].decode("ascii", errors="replace")
        tabs[tag] = struct.unpack_from(">II", data, off + 8)
    upm = struct.unpack_from(">H", data, tabs["head"][0] + 18)[0]
    win_asc, win_desc = struct.unpack_from(">HH", data, tabs["OS/2"][0] + 74)
    res = (int(upm), int(win_asc), int(win_desc))
    _TTF_METRICS_CACHE[ttf_path] = res
    return res


def _load_pil_for_ass(ttf_file: str, ass_size: float):
    from PIL import ImageFont

    size_key = round(max(4.0, float(ass_size)), 2)
    cache_key = (ttf_file, size_key)
    if cache_key in _PIL_FONT_CACHE:
        return _PIL_FONT_CACHE[cache_key]
    path = os.path.join(STUDIO_FONTS_DIR, ttf_file)
    upm, wa, wd = _read_ttf_metrics(path)
    em_px = size_key * upm / max(1, wa + wd)
    font = ImageFont.truetype(path, em_px)
    _PIL_FONT_CACHE[cache_key] = font
    return font


def _adv(font: Any, text: str, tracking: float) -> float:
    if not text:
        return 0.0
    w = float(font.getlength(text))
    if len(text) > 1:
        w += float(tracking) * (len(text) - 1)
    return max(0.0, w)


def _clean_word(txt: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "", str(txt or "").lower())


def _word_score(word_text: str, dur: float) -> float:
    c = _clean_word(word_text)
    if not c:
        return 0.0
    score = len(c) * 1.2 + min(1.0, max(0.0, float(dur))) * 2.5
    if c in _HERO_STOPWORDS:
        score -= 6.0
    if any(ch.isdigit() for ch in c):
        score += 2.5
    if len(c) >= 6:
        score += 2.0
    return score


def _strip_edge_punct(txt: str) -> str:
    cleaned = re.sub(r"^[\"'(\[]+|[,.;:!?\"')\]\u2026]+$", "", str(txt or "").strip())
    return cleaned or str(txt or "").strip()


def _title_first(txt: str) -> str:
    s = str(txt or "").strip()
    if not s:
        return s
    return s[0].upper() + s[1:]


def _chunk_words(
    words: List[Dict[str, Any]],
    max_words: int,
    max_chars: int,
    pause_gap: float = 0.28,
    min_clause_words: int = 3,
    comma_min_words: int = 3,
) -> List[List[Dict[str, Any]]]:
    chunks: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for w in words:
        text = str(w.get("text") or "").strip()
        if not text:
            continue
        item = {
            "start": float(w["start"]),
            "end": max(float(w["start"]) + 0.04, float(w["end"])),
            "text": text,
        }
        if cur:
            cur_len = sum(len(x["text"]) for x in cur) + max(0, len(cur) - 1)
            gap = item["start"] - cur[-1]["end"]
            should_flush = (
                len(cur) >= max_words
                or (cur_len + 1 + len(text) > max_chars)
                or gap >= pause_gap
                or (len(cur) >= min_clause_words and _clean_word(text) in _CLAUSE_BREAK_WORDS)
            )
            if should_flush:
                chunks.append(cur)
                cur = []
        cur.append(item)
        if re.search(r"[.?!\u2026]$", text):
            chunks.append(cur)
            cur = []
        elif len(cur) >= comma_min_words and re.search(r"[,;:]$", text):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def _chunk_end_time(chunks: List[List[Dict[str, Any]]], idx: int, span: float) -> float:
    chunk = chunks[idx]
    nxt_start = chunks[idx + 1][0]["start"] if idx + 1 < len(chunks) else span
    raw_end = min(nxt_start, chunk[-1]["end"] + 0.35, span)
    return max(chunk[-1]["end"], raw_end)


def _balanced_split_index(chunk: List[Dict[str, Any]]) -> int:
    n = len(chunk)
    if n <= 1:
        return n
    total = sum(len(w["text"]) for w in chunk) + (n - 1)
    best_idx = max(1, min(n - 1, (n + 1) // 2))
    best_diff = 1e9
    acc = 0
    for i in range(1, n):
        acc += len(chunk[i - 1]["text"]) + (1 if i > 1 else 0)
        diff = abs(acc - total * 0.5)
        if diff < best_diff:
            best_diff = diff
            best_idx = i
    return best_idx


def _wrap_stacked_lines(
    chunk: List[Dict[str, Any]],
    max_line_chars: int = 16,
) -> List[List[Dict[str, Any]]]:
    if not chunk:
        return []
    total_chars = sum(len(w["text"]) for w in chunk) + max(0, len(chunk) - 1)
    if len(chunk) == 1 or (len(chunk) <= 2 and total_chars <= max_line_chars):
        return [chunk]
    sp = _balanced_split_index(chunk)
    return [chunk[:sp], chunk[sp:]]


def plan_preset_timeline(
    style_key: str,
    resolved_words: List[Dict[str, Any]],
    span: float,
) -> Dict[str, Any]:
    """Build deterministic editorial subtitle plan mirrored 1:1 by studio.js."""
    style = resolve_sub_style(style_key, default="selene")
    safe_span = max(0.2, float(span))
    words = [
        {
            "start": max(0.0, float(w["start"])),
            "end": max(float(w["start"]) + 0.04, float(w["end"])),
            "text": str(w["text"]).strip(),
        }
        for w in (resolved_words or [])
        if str(w.get("text") or "").strip()
    ]
    if not words:
        return {"style": style, "groups": [], "top_heroes": [], "lower_diffs": [], "lower_normals": []}

    if style == "spotlight":
        chunks = _chunk_words(words, max_words=5, max_chars=26, pause_gap=0.28, min_clause_words=3)
        groups = []
        for gi, chunk in enumerate(chunks):
            end_t = _chunk_end_time(chunks, gi, safe_span)
            if len(chunk) == 1:
                groups.append({
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "l1": chunk,
                    "l2": [],
                    "l2_start": None,
                })
            else:
                sp = _balanced_split_index(chunk)
                l1 = chunk[:sp]
                l2 = chunk[sp:]
                groups.append({
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "l1": l1,
                    "l2": l2,
                    "l2_start": l2[0]["start"],
                })
        return {"style": style, "groups": groups}

    if style == "stacked":
        chunks = _chunk_words(
            words,
            max_words=5,
            max_chars=26,
            pause_gap=0.28,
            min_clause_words=3,
            comma_min_words=2,
        )
        groups = []
        for gi, chunk in enumerate(chunks):
            end_t = _chunk_end_time(chunks, gi, safe_span)
            groups.append({
                "start": chunk[0]["start"],
                "end": end_t,
                "lines": _wrap_stacked_lines(chunk, max_line_chars=16),
            })
        return {"style": style, "groups": groups}

    if style == "punch":
        chunks = _chunk_words(words, max_words=5, max_chars=26, pause_gap=0.28, min_clause_words=3)
        groups = []

        def _make_punch_tokens(line_words: List[Dict[str, Any]], highlight_mode: str) -> List[Dict[str, Any]]:
            toks: List[Dict[str, Any]] = []
            if not line_words:
                return toks
            hi_idxs = set()
            if highlight_mode == "l2":
                scores = [
                    _word_score(x["text"], x["end"] - x["start"])
                    for x in line_words
                ]
                strong = [i for i, sc in enumerate(scores) if sc >= 3.5]
                total_len = sum(len(x["text"]) for x in line_words) + max(0, len(line_words) - 1)
                if strong:
                    if len(strong) == 1:
                        hi_idxs.add(strong[0])
                    elif len(line_words) <= 2:
                        hi_idxs.update(strong)
                    elif len(strong) == len(line_words) and total_len <= 14:
                        hi_idxs.update(strong)
                    else:
                        top_sorted = sorted(strong, key=lambda i: scores[i], reverse=True)
                        hi_idxs.update(top_sorted[:2])
                else:
                    best_i = max(range(len(line_words)), key=lambda i: len(_clean_word(line_words[i]["text"])))
                    if len(_clean_word(line_words[best_i]["text"])) > 3:
                        hi_idxs.add(best_i)
            for idx_w, w in enumerate(line_words):
                txt = w["text"]
                is_last = idx_w == len(line_words) - 1
                if highlight_mode in ("single", "l2") and is_last:
                    m = re.match(r"^(.*?)([.?!]+)$", txt)
                    if m and m.group(1):
                        toks.append({"text": m.group(1), "orange": idx_w in hi_idxs})
                        toks.append({"text": m.group(2), "orange": True})
                    else:
                        toks.append({"text": txt, "orange": idx_w in hi_idxs})
                        toks.append({"text": ".", "orange": True})
                else:
                    suffix = " " if not is_last else ""
                    toks.append({"text": txt + suffix, "orange": idx_w in hi_idxs})
            return toks

        for gi, chunk in enumerate(chunks):
            end_t = _chunk_end_time(chunks, gi, safe_span)
            total_chars = sum(len(x["text"]) for x in chunk) + max(0, len(chunk) - 1)
            if len(chunk) == 1 or (len(chunk) <= 2 and total_chars <= 13):
                groups.append({
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "single": True,
                    "l1_size": 98.0,
                    "l1_italic": False,
                    "l1_tokens": _make_punch_tokens(chunk, "single"),
                    "l2_start": None,
                    "l2_size": 0.0,
                    "l2_tokens": [],
                })
            else:
                sp = _balanced_split_index(chunk)
                l1 = chunk[:sp]
                l2 = chunk[sp:]
                groups.append({
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "single": False,
                    "l1_size": 76.0,
                    "l1_italic": (gi % 3 == 1),
                    "l1_tokens": _make_punch_tokens(l1, "l1"),
                    "l2_start": l2[0]["start"],
                    "l2_size": 92.0,
                    "l2_tokens": _make_punch_tokens(l2, "l2"),
                })
        return {"style": style, "groups": groups}

    if style == "emerald":
        chunks = _chunk_words(words, max_words=4, max_chars=24, pause_gap=0.28, min_clause_words=3)
        groups = []
        normals_since_hero = 2
        hero_count = 0
        for gi, chunk in enumerate(chunks):
            end_t = _chunk_end_time(chunks, gi, safe_span)
            scores = [_word_score(w["text"], w["end"] - w["start"]) for w in chunk]
            best_idx = max(range(len(chunk)), key=lambda i: scores[i])
            best_score = scores[best_idx]
            eligible = (
                len(chunk) >= 2
                and best_score >= 4.5
                and (
                    normals_since_hero >= 2
                    or (normals_since_hero >= 1 and best_score >= 8.5 and hero_count == 0)
                )
            )
            if eligible:
                hero_word = chunk[best_idx]
                if best_idx == 0:
                    hero_display = _title_first(_strip_edge_punct(hero_word["text"]))
                    groups.append({
                        "kind": "hero_top",
                        "start": chunk[0]["start"],
                        "end": end_t,
                        "hero": hero_display,
                        "hero_t": hero_word["start"],
                        "words": chunk[1:],
                    })
                    normals_since_hero = 0
                    hero_count += 1
                elif best_idx == len(chunk) - 1:
                    hero_display = _title_first(hero_word["text"])
                    groups.append({
                        "kind": "hero_bottom",
                        "start": chunk[0]["start"],
                        "end": end_t,
                        "hero": hero_display,
                        "hero_t": hero_word["start"],
                        "words": chunk[:-1],
                    })
                    normals_since_hero = 0
                    hero_count += 1
                else:
                    split_end = chunk[best_idx + 1]["start"]
                    hero_display = _title_first(hero_word["text"])
                    groups.append({
                        "kind": "hero_bottom",
                        "start": chunk[0]["start"],
                        "end": max(hero_word["end"], split_end),
                        "hero": hero_display,
                        "hero_t": hero_word["start"],
                        "words": chunk[:best_idx],
                    })
                    groups.append({
                        "kind": "normal",
                        "start": split_end,
                        "end": end_t,
                        "hero": None,
                        "hero_t": None,
                        "words": chunk[best_idx + 1 :],
                    })
                    normals_since_hero = 1
                    hero_count += 1
            else:
                groups.append({
                    "kind": "normal",
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "hero": None,
                    "hero_t": None,
                    "words": chunk,
                })
                normals_since_hero += 1
        return {"style": style, "groups": groups}

    if style == "editorial":
        chunks = _chunk_words(words, max_words=5, max_chars=28, pause_gap=0.28, min_clause_words=3)
        groups = []
        for gi, chunk in enumerate(chunks):
            end_t = _chunk_end_time(chunks, gi, safe_span)
            n = len(chunk)
            lo = max(0, n - 4)
            hi = min(n - 1, 3)
            if n >= 3:
                int_lo = max(1, n - 4)
                int_hi = min(n - 2, 3)
                pool = list(range(int_lo, int_hi + 1)) if int_lo <= int_hi else list(range(lo, hi + 1))
                hero_idx = max(
                    pool,
                    key=lambda i: _word_score(chunk[i]["text"], chunk[i]["end"] - chunk[i]["start"]),
                )
            elif n == 2:
                hero_idx = max(
                    (0, 1),
                    key=lambda i: _word_score(chunk[i]["text"], chunk[i]["end"] - chunk[i]["start"]),
                )
            else:
                hero_idx = 0
            groups.append({
                "start": chunk[0]["start"],
                "end": end_t,
                "l1": chunk[:hero_idx],
                "hero": {"text": _strip_edge_punct(chunk[hero_idx]["text"]), "start": chunk[hero_idx]["start"]},
                "l3": chunk[hero_idx + 1 :],
            })
        return {"style": style, "groups": groups}

    if style == "headline":
        chunks = _chunk_words(words, max_words=5, max_chars=28, pause_gap=0.28, min_clause_words=3)
        groups = []
        prev_was_hero = False
        for gi, chunk in enumerate(chunks):
            end_t = _chunk_end_time(chunks, gi, safe_span)
            n = len(chunk)
            lo = max(0, n - 4)
            hi = min(n - 1, 3)
            eligible_all = [
                i for i in range(lo, hi + 1)
                if 4 <= len(_clean_word(chunk[i]["text"])) <= 12
                and _word_score(chunk[i]["text"], chunk[i]["end"] - chunk[i]["start"]) >= 4.0
            ]
            eligible_interior = [i for i in eligible_all if 0 < i < n - 1]
            pool = eligible_interior if eligible_interior else eligible_all
            if n >= 3 and pool and (not prev_was_hero or gi == 0):
                hero_idx = max(
                    pool,
                    key=lambda i: _word_score(chunk[i]["text"], chunk[i]["end"] - chunk[i]["start"]),
                )
                groups.append({
                    "kind": "hero",
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "l1": chunk[:hero_idx],
                    "hero": {"text": _strip_edge_punct(chunk[hero_idx]["text"]).upper(), "start": chunk[hero_idx]["start"]},
                    "l3": chunk[hero_idx + 1 :],
                })
                prev_was_hero = True
            else:
                groups.append({
                    "kind": "conn",
                    "start": chunk[0]["start"],
                    "end": end_t,
                    "words": chunk,
                })
                prev_was_hero = False
        return {"style": style, "groups": groups}

    if style == "invert":
        top_heroes: List[Dict[str, Any]] = []
        lower_diffs: List[Dict[str, Any]] = []
        lower_normals: List[Dict[str, Any]] = []
        last_top_hero_end = -10.0
        last_diff_end = -10.0
        color_idx = 0
        i = 0
        n = len(words)
        while i < n:
            w = words[i]
            cw = _clean_word(w["text"])
            sc = _word_score(w["text"], w["end"] - w["start"])
            nxt_s = words[i + 1]["start"] if i + 1 < n else safe_span

            can_top = (
                (w["start"] - last_top_hero_end >= 1.35 or (not top_heroes and w["start"] >= 0.25))
                and w["start"] >= last_diff_end + 0.04
            )
            matched_k = -1
            if can_top:
                for k in (0, 1, 2):
                    if i + k >= n:
                        break
                    cand = words[i + k]
                    cc = _clean_word(cand["text"])
                    cs = _word_score(cand["text"], cand["end"] - cand["start"])
                    if len(cc) >= 4 and cs >= 3.5:
                        matched_k = k
                        break

            if matched_k >= 0:
                lead_in = words[i : i + matched_k]
                hw = words[i + matched_k]
                tail_idx = i + matched_k + 1
                ref_end = words[tail_idx]["end"] if tail_idx < n else (hw["end"] + 0.35)
                hero_end = min(safe_span, max(hw["end"] + 0.35, ref_end))
                hero_end = min(hero_end, hw["start"] + 1.05)
                hex_col, ass_col = _INVERT_COLORS[color_idx % len(_INVERT_COLORS)]
                color_idx += 1
                top_heroes.append({
                    "lead_in": [{"text": lw["text"], "start": lw["start"]} for lw in lead_in],
                    "hero": _strip_edge_punct(hw["text"]),
                    "hero_t0": hw["start"],
                    "start": lead_in[0]["start"] if lead_in else hw["start"],
                    "end": max(hw["end"] + 0.12, hero_end),
                    "color": hex_col,
                    "color_ass": ass_col,
                })
                last_top_hero_end = top_heroes[-1]["end"]
                last_diff_end = top_heroes[-1]["end"]
                if tail_idx < n and words[tail_idx]["start"] < hero_end - 0.05 and len(_clean_word(words[tail_idx]["text"])) <= 7:
                    tw = words[tail_idx]
                    t_next = words[tail_idx + 1]["start"] if tail_idx + 1 < n else safe_span
                    t1 = min(safe_span, max(tw["end"], t_next if t_next - tw["end"] < 0.25 else tw["end"] + 0.12))
                    lower_normals.append({"text": tw["text"], "t0": tw["start"], "t1": max(tw["start"] + 0.06, t1)})
                    i = tail_idx + 1
                else:
                    i = tail_idx
                continue

            can_lower_diff = (
                (w["start"] - last_diff_end >= 0.70)
                and (w["start"] - last_top_hero_end < 1.35)
                and len(cw) >= 5
                and sc >= 4.0
            )
            if can_lower_diff:
                tier = "large" if len(cw) <= 7 else "med"
                hex_col, ass_col = ("#FA9870", "&H7098FA&") if tier == "large" else ("#FFFFFF", "&HFFFFFF&")
                t1 = min(safe_span, max(w["end"], nxt_s))
                t1 = min(t1, w["start"] + 0.70)
                lower_diffs.append({
                    "text": w["text"],
                    "t0": w["start"],
                    "t1": max(w["start"] + 0.14, t1),
                    "tier": tier,
                    "color": hex_col,
                    "color_ass": ass_col,
                })
                last_diff_end = lower_diffs[-1]["t1"]
                i += 1
                continue

            t1 = min(safe_span, max(w["end"], nxt_s if nxt_s - w["end"] < 0.25 else w["end"] + 0.12))
            lower_normals.append({
                "text": w["text"],
                "t0": w["start"],
                "t1": max(w["start"] + 0.06, t1),
            })
            i += 1

        # Enforce strict non-overlap across ALL difference-blended spans
        diff_refs: List[Tuple[float, str, Dict[str, Any]]] = []
        for h in top_heroes:
            diff_refs.append((h["hero_t0"], "top", h))
        for d in lower_diffs:
            diff_refs.append((d["t0"], "low", d))
        diff_refs.sort(key=lambda item: item[0])
        for idx_d in range(len(diff_refs) - 1):
            _, kind_a, obj_a = diff_refs[idx_d]
            start_b, _, _ = diff_refs[idx_d + 1]
            end_key = "end" if kind_a == "top" else "t1"
            start_key = "hero_t0" if kind_a == "top" else "t0"
            if obj_a[end_key] > start_b - 0.02:
                obj_a[end_key] = max(obj_a[start_key] + 0.06, start_b - 0.02)
        return {
            "style": style,
            "groups": [],
            "top_heroes": top_heroes,
            "lower_diffs": lower_diffs,
            "lower_normals": lower_normals,
        }

    # marker (sub9)
    chunks = _chunk_words(words, max_words=5, max_chars=26, pause_gap=0.28, min_clause_words=3)
    groups = []
    for gi, chunk in enumerate(chunks):
        end_t = _chunk_end_time(chunks, gi, safe_span)
        if len(chunk) == 1:
            groups.append({"start": chunk[0]["start"], "end": end_t, "l1": chunk, "l2": []})
        else:
            sp = _balanced_split_index(chunk)
            groups.append({"start": chunk[0]["start"], "end": end_t, "l1": chunk[:sp], "l2": chunk[sp:]})
    return {"style": style, "groups": groups}


def _ass_header(width: int, height: int, styles: List[str]) -> str:
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    lines.extend(styles)
    lines.extend([
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    return "\n".join(lines) + "\n"


def _scale_metrics(width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float, default_y: float) -> Tuple[float, float, float, float]:
    land_mul = 1.12 if width > height else 1.0
    sh = (height / 1080.0) * float(size_scale) * land_mul
    dx_off = ((float(pos_x_pct) - 50.0) / 100.0) * width
    dy_off = ((float(pos_y_pct) - float(default_y)) / 100.0) * height
    return sh, dx_off, dy_off, land_mul


def _fit_line_scale(pil_font: Any, text: str, tracking: float, max_w: float) -> float:
    w = _adv(pil_font, text, tracking)
    if w > max_w > 1.0:
        return max_w / w
    return 1.0


def _fit_words_scale(pil_font: Any, words: List[str], tracking: float, space_w: float, max_w: float) -> Tuple[float, List[float], float]:
    widths = [_adv(pil_font, w, tracking) for w in words]
    total = sum(widths) + max(0, len(widths) - 1) * space_w
    if total > max_w > 1.0:
        ratio = max_w / total
        return ratio, [x * ratio for x in widths], total * ratio
    return 1.0, widths, total


def _build_spotlight_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["spotlight"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_w = width * 0.90

    l1_size, l1_fsp = 84.0 * sh, -2.4 * sh
    l2_size, l2_fsp = 58.0 * sh, -1.6 * sh
    l1_pil = _load_pil_for_ass("PlusJakartaSans-ExtraBold.ttf", l1_size)
    l2_pil = _load_pil_for_ass("PlusJakartaSans-ExtraBold.ttf", l2_size)

    l1_y = 740.0 * pos_sh + dy_off
    l1_single_y = 768.0 * pos_sh + dy_off
    l2_y = 783.0 * pos_sh + dy_off
    l1_slide = 18.0 * sh
    l2_slide = 14.0 * sh
    l1_blur = 9.0 * sh
    l2_blur = 8.0 * sh
    sh_a = _alpha_tag(0.65)
    sh_blur = 9.0 * sh
    sdy = 2.0 * sh

    header = _ass_header(width, height, [
        f"Style: L1,Plus Jakarta Sans ExtraBold,{l1_size:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{l1_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: L2,Plus Jakarta Sans ExtraBold,{l2_size:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{l2_fsp:.2f},0,1,0,0,5,0,0,0,1",
    ])
    events: List[str] = []

    def emit_line(style: str, text: str, t0: float, t1: float, y_tgt: float, slide_px: float, color_bgr: str, blur0: float, base_size: float, base_fsp: float, pil_f: Any):
        ratio = _fit_line_scale(pil_f, text, base_fsp, max_w)
        sz_tag = f"\\fs{base_size * ratio:.1f}\\fsp{base_fsp * ratio:.2f}" if ratio < 0.999 else ""
        dur_ms = max(40, min(165, int(round((t1 - t0) * 1000.0 * 0.8))))
        y_from = y_tgt + slide_px
        txt = _esc_ass(text)
        events.append(_dlg(0, t0, t1, style,
            f"{{{sz_tag}\\an5\\move({cx:.1f},{y_from + sdy:.1f},{cx:.1f},{y_tgt + sdy:.1f},0,{dur_ms})"
            f"\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{blur0 + sh_blur * 0.5:.1f}"
            f"\\t(0,{dur_ms},0.45,\\1a{sh_a}\\blur{sh_blur:.1f})}}{txt}"
        ))
        events.append(_dlg(2, t0, t1, style,
            f"{{{sz_tag}\\an5\\move({cx:.1f},{y_from:.1f},{cx:.1f},{y_tgt:.1f},0,{dur_ms})"
            f"\\1c{color_bgr}\\1a&HFF&\\bord0\\shad0\\blur{blur0:.1f}"
            f"\\t(0,{dur_ms},0.45,\\1a&H00&\\blur{max(0.25, 0.3 * sh):.2f})}}{txt}"
        ))

    for g in plan["groups"]:
        t0, t1 = g["start"], g["end"]
        l1_text = " ".join(w["text"] for w in g["l1"])
        if not g["l2"]:
            emit_line("L1", l1_text, t0, t1, l1_single_y, l1_slide, "&H00E8FF&", l1_blur, l1_size, l1_fsp, l1_pil)
        else:
            l2_text = " ".join(w["text"] for w in g["l2"])
            emit_line("L1", l1_text, t0, t1, l1_y, l1_slide, "&H00E8FF&", l1_blur, l1_size, l1_fsp, l1_pil)
            emit_line("L2", l2_text, g["l2_start"], t1, l2_y, l2_slide, "&HFFFFFF&", l2_blur, l2_size, l2_fsp, l2_pil)

    return header + "\n".join(events) + "\n"


def _build_stacked_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["stacked"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_w = width * 0.90

    fontsize = 79.0 * sh
    spacing = -2.2 * sh
    space_w = 16.5 * sh
    y_bottom = 754.0 * pos_sh + dy_off
    line_pitch = 46.0 * sh
    sh_a = _alpha_tag(0.58)
    sh_blur = 8.0 * sh
    sdy = 2.0 * sh
    base_pil = _load_pil_for_ass("Inter-Black.ttf", fontsize)

    header = _ass_header(width, height, [
        f"Style: Main,Inter Black,{fontsize:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{spacing:.2f},0,1,0,0,5,0,0,0,1",
    ])
    events: List[str] = []

    for g in plan["groups"]:
        b_end = g["end"]
        lines = g["lines"]
        n_lines = len(lines)
        for li, words in enumerate(lines):
            line_y = y_bottom - (n_lines - 1 - li) * line_pitch
            next_line_t = lines[li + 1][0]["start"] if li + 1 < n_lines else None
            ratio, advs, total_w = _fit_words_scale(base_pil, [w["text"] for w in words], spacing, space_w, max_w)
            eff_sp = space_w * ratio
            sz_tag = f"\\fs{fontsize * ratio:.1f}\\fsp{spacing * ratio:.2f}" if ratio < 0.999 else ""
            cur_x = cx - total_w * 0.5
            for w, w_adv in zip(words, advs):
                w_start = w["start"]
                w_cx = cur_x + w_adv * 0.5
                cur_x += w_adv + eff_sp
                dur_ms = max(35, min(115, int(round((b_end - w_start) * 1000.0 * 0.85))))
                txt = _esc_ass(w["text"])
                dim_tag = ""
                if next_line_t is not None and next_line_t > w_start + 0.05:
                    dt_ms = int(round((next_line_t - w_start) * 1000.0))
                    dim_tag = f"\\t({dt_ms},{dt_ms + 220},0.6,\\1c&HD6D6D6&)"
                events.append(_dlg(0, w_start, b_end, "Main",
                    f"{{{sz_tag}\\an5\\pos({w_cx:.1f},{line_y + sdy:.1f})"
                    f"\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{sh_blur:.1f}"
                    f"\\t(0,{dur_ms},0.5,\\1a{sh_a})}}{txt}"
                ))
                events.append(_dlg(2, w_start, b_end, "Main",
                    f"{{{sz_tag}\\an5\\pos({w_cx:.1f},{line_y:.1f})"
                    f"\\1c&HFFFFFF&\\1a&HFF&\\bord0\\shad0\\blur{max(0.25, 0.3 * sh):.2f}"
                    f"\\t(0,{dur_ms},0.5,\\1a&H00&){dim_tag}}}{txt}"
                ))

    return header + "\n".join(events) + "\n"


def _build_punch_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["punch"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_w = width * 0.90

    l1_fsp = -2.1 * sh
    l2_fsp = -2.6 * sh
    y1 = 658.0 * pos_sh + dy_off
    y2 = 706.0 * pos_sh + dy_off
    y_single = 686.0 * pos_sh + dy_off
    fg_a0 = _alpha_tag(0.80)
    sh_a0 = _alpha_tag(0.25)
    sh_a1 = _alpha_tag(0.58)
    sdy = 2.0 * sh
    blur0 = 11.5 * sh
    sh_b0 = 16.0 * sh
    sh_b1 = 8.0 * sh
    white = "&HFFFFFF&"
    orange = "&H5CB2FF&"

    header = _ass_header(width, height, [
        f"Style: L1,Inter Black,{56.0 * sh:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{l1_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: L2,Inter Black,{76.0 * sh:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{l2_fsp:.2f},0,1,0,0,5,0,0,0,1",
    ])
    events: List[str] = []

    def emit_line(style: str, tokens: List[Dict[str, Any]], ref_size: float, ref_fsp: float, italic: bool, t0: float, t1: float, y_tgt: float):
        fs = ref_size * sh
        pil_f = _load_pil_for_ass("Inter-Black.ttf", fs)
        plain = "".join(t["text"] for t in tokens)
        ratio = _fit_line_scale(pil_f, plain, ref_fsp, max_w)
        eff_fs = fs * ratio
        eff_fsp = ref_fsp * ratio
        dur_ms = max(60, min(200, int(round((t1 - t0) * 1000.0 * 0.85))))
        b0 = min(40, max(0, dur_ms - 40))
        b1 = min(200, dur_ms)
        fax_tag = "\\fax-0.16" if italic else ""
        sz_tag = f"\\fs{eff_fs:.1f}\\fsp{eff_fsp:.2f}{fax_tag}"

        events.append(_dlg(0, t0, t1, style,
            f"{{{sz_tag}\\an5\\pos({cx:.1f},{y_tgt + sdy:.1f})"
            f"\\fscx92.0\\fscy92.0\\1c&H000000&\\1a{sh_a0}\\bord0\\shad0\\blur{sh_b0:.1f}"
            f"\\t(0,{dur_ms},0.42,\\fscx100\\fscy100\\1a{sh_a1}\\blur{sh_b1:.1f})}}{_esc_ass(plain)}"
        ))
        parts = []
        for tok in tokens:
            target = orange if tok["orange"] else white
            parts.append(f"{{\\1c{white}\\t({b0},{b1},0.45,\\1c{target})}}{_esc_ass(tok['text'])}")
        events.append(_dlg(2, t0, t1, style,
            f"{{{sz_tag}\\an5\\pos({cx:.1f},{y_tgt:.1f})"
            f"\\fscx92.0\\fscy92.0\\1a{fg_a0}\\bord0\\shad0\\blur{blur0:.1f}"
            f"\\t(0,{dur_ms},0.42,\\fscx100\\fscy100\\1a&H00&\\blur{max(0.25, 0.25 * sh):.2f})}}{''.join(parts)}"
        ))

    for g in plan["groups"]:
        if g["single"]:
            emit_line("L2", g["l1_tokens"], g["l1_size"], l2_fsp, g["l1_italic"], g["start"], g["end"], y_single)
        else:
            emit_line("L1", g["l1_tokens"], g["l1_size"], l1_fsp, g["l1_italic"], g["start"], g["end"], y1)
            emit_line("L2", g["l2_tokens"], g["l2_size"], l2_fsp, False, g["l2_start"], g["end"], y2)

    return header + "\n".join(events) + "\n"


def _build_emerald_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["emerald"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_w = width * 0.90

    hero_size = 152.0 * sh
    hero_fsp = -3.0 * sh
    comp_size, comp_fsp, comp_sw = 80.0 * sh, -2.4 * sh, 14.5 * sh
    top_size, top_fsp, top_sw = 84.0 * sh, -2.4 * sh, 15.0 * sh
    norm_size, norm_fsp, norm_sw = 58.0 * sh, -1.5 * sh, 10.5 * sh

    hero_top_y = 628.0 * pos_sh + dy_off
    hero_top_white_y = 706.0 * pos_sh + dy_off
    hero_bot_white_y = 626.0 * pos_sh + dy_off
    hero_bot_y = 696.0 * pos_sh + dy_off
    normal_y = 665.0 * pos_sh + dy_off

    hero_pil = _load_pil_for_ass("PlayfairDisplay-BlackItalic.ttf", hero_size)
    comp_pil = _load_pil_for_ass("Inter-Black.ttf", comp_size)
    top_pil = _load_pil_for_ass("Inter-Black.ttf", top_size)
    norm_pil = _load_pil_for_ass("Inter-Black.ttf", norm_size)

    sh_a_white = _alpha_tag(0.62)
    sh_a_hero = _alpha_tag(0.45)
    gl_a_wide = _alpha_tag(0.22)
    gl_a_tight = _alpha_tag(0.38)
    sdy = 2.0 * sh
    sh_blur_w = 8.0 * sh
    sh_blur_h = 10.0 * sh
    rise_px = 24.0 * sh
    b0 = 9.5 * sh
    green_bgr = "&H14EA16&"
    glow_bgr = "&H0CE00E&"

    header = _ass_header(width, height, [
        f"Style: Hero,Playfair Display Black,{hero_size:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,-1,0,0,100,100,{hero_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: White,Inter Black,{norm_size:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{norm_fsp:.2f},0,1,0,0,5,0,0,0,1",
    ])
    events: List[str] = []

    def emit_hero_word(word: str, t_start: float, t_end: float, y: float):
        ratio = _fit_line_scale(hero_pil, word, hero_fsp, max_w)
        eff_sz = hero_size * ratio
        eff_fsp = hero_fsp * ratio
        eff_pil = _load_pil_for_ass("PlayfairDisplay-BlackItalic.ttf", eff_sz) if ratio < 0.999 else hero_pil
        sz_tag = f"\\fs{eff_sz:.1f}\\fsp{eff_fsp:.2f}" if ratio < 0.999 else ""
        total_w = _adv(eff_pil, word, eff_fsp)
        left_x = cx - total_w * 0.5
        n_ch = max(1, len(word))
        avail_s = max(0.06, (t_end - t_start) - 0.145)
        stagger_s = min(0.050, avail_s / max(1, n_ch - 1)) if n_ch > 1 else 0.0
        for k, ch in enumerate(word):
            if ch == " ":
                continue
            prev_w = _adv(eff_pil, word[:k], eff_fsp)
            curr_w = _adv(eff_pil, word[: k + 1], eff_fsp)
            char_cx = left_x + 0.5 * (prev_w + curr_w)
            t_ch = t_start + k * stagger_s
            if t_ch >= t_end - 0.04:
                t_ch = max(t_start, t_end - 0.06)
            dur_ms = max(40, min(145, int(round((t_end - t_ch) * 1000.0 * 0.85))))
            txt = _esc_ass(ch)
            y_from = y + rise_px
            events.append(_dlg(0, t_ch, t_end, "Hero",
                f"{{{sz_tag}\\an5\\move({char_cx:.1f},{y_from + sdy:.1f},{char_cx:.1f},{y + sdy:.1f},0,{dur_ms})"
                f"\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{b0 + 4 * sh:.1f}"
                f"\\t(0,{dur_ms},0.35,\\1a{sh_a_hero}\\blur{sh_blur_h:.1f})}}{txt}"
            ))
            events.append(_dlg(1, t_ch, t_end, "Hero",
                f"{{{sz_tag}\\an5\\move({char_cx:.1f},{y_from:.1f},{char_cx:.1f},{y:.1f},0,{dur_ms})"
                f"\\1a&HFF&\\3c{glow_bgr}\\3a&HD8&\\bord{10.0 * sh:.1f}\\shad0\\blur{24.0 * sh:.1f}"
                f"\\t(0,{dur_ms},0.35,\\3a{gl_a_wide}\\blur{22.0 * sh:.1f})}}{txt}"
            ))
            events.append(_dlg(2, t_ch, t_end, "Hero",
                f"{{{sz_tag}\\an5\\move({char_cx:.1f},{y_from:.1f},{char_cx:.1f},{y:.1f},0,{dur_ms})"
                f"\\1a&HFF&\\3c{glow_bgr}\\3a&HC4&\\bord{4.0 * sh:.1f}\\shad0\\blur{12.0 * sh:.1f}"
                f"\\t(0,{dur_ms},0.35,\\3a{gl_a_tight}\\blur{9.0 * sh:.1f})}}{txt}"
            ))
            events.append(_dlg(3, t_ch, t_end, "Hero",
                f"{{{sz_tag}\\an5\\move({char_cx:.1f},{y_from:.1f},{char_cx:.1f},{y:.1f},0,{dur_ms})"
                f"\\1c{green_bgr}\\1a&H00&\\bord0\\shad0\\blur{b0:.1f}"
                f"\\t(0,{dur_ms},0.35,\\1a&H00&\\blur{max(0.25, 0.25 * sh):.2f})}}{txt}"
            ))

    def emit_white_line(words_list: List[Dict[str, Any]], t_end: float, y: float, sz: float, fsp: float, sw: float, pil_f: Any):
        if not words_list:
            return
        ratio, advs, total_w = _fit_words_scale(pil_f, [w["text"] for w in words_list], fsp, sw, max_w)
        eff_sw = sw * ratio
        cur_x = cx - total_w * 0.5
        sz_tag = f"\\fs{sz * ratio:.1f}\\fsp{fsp * ratio:.2f}"
        for w, w_adv in zip(words_list, advs):
            w_cx = cur_x + w_adv * 0.5
            cur_x += w_adv + eff_sw
            ws = w["start"]
            dur_ms = max(35, min(110, int(round((t_end - ws) * 1000.0 * 0.85))))
            txt = _esc_ass(w["text"])
            events.append(_dlg(0, ws, t_end, "White",
                f"{{{sz_tag}\\an5\\pos({w_cx:.1f},{y + sdy:.1f})\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{sh_blur_w:.1f}"
                f"\\t(0,{dur_ms},0.5,\\1a{sh_a_white})}}{txt}"
            ))
            events.append(_dlg(4, ws, t_end, "White",
                f"{{{sz_tag}\\an5\\pos({w_cx:.1f},{y:.1f})\\1c&HFFFFFF&\\1a&HFF&\\bord0\\shad0\\blur{max(0.25, 0.3 * sh):.2f}"
                f"\\t(0,{dur_ms},0.5,\\1a&H00&)}}{txt}"
            ))

    for g in plan["groups"]:
        if g["kind"] == "hero_top":
            emit_hero_word(g["hero"], g["hero_t"], g["end"], hero_top_y)
            emit_white_line(g["words"], g["end"], hero_top_white_y, comp_size, comp_fsp, comp_sw, comp_pil)
        elif g["kind"] == "hero_bottom":
            emit_white_line(g["words"], g["end"], hero_bot_white_y, top_size, top_fsp, top_sw, top_pil)
            emit_hero_word(g["hero"], g["hero_t"], g["end"], hero_bot_y)
        else:
            emit_white_line(g["words"], g["end"], normal_y, norm_size, norm_fsp, norm_sw, norm_pil)

    return header + "\n".join(events) + "\n"


def _build_editorial_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["editorial"]["default_y"])
    pos_sh = height / 1080.0
    x_left = max(width * 0.04, min(width * 0.40, width * (48.0 / 606.0) + dx_off))
    max_w = max(width * 0.45, width - x_left - width * 0.07)

    sm_sz, sm_fsp, sm_sw = 41.0 * sh, -0.4 * sh, 10.5 * sh
    hr_sz, hr_fsp = 112.0 * sh, -2.4 * sh
    sm_pil = _load_pil_for_ass("Outfit-Medium.ttf", sm_sz)
    hr_pil = _load_pil_for_ass("PlayfairDisplay-Bold.ttf", hr_sz)
    y1 = 608.0 * pos_sh + dy_off
    y2 = 656.0 * pos_sh + dy_off
    y3 = 706.0 * pos_sh + dy_off
    rpad = 12.0 * sh
    sh_a = _alpha_tag(0.55)
    sh_b = 7.0 * sh
    sdy = 2.0 * sh

    header = _ass_header(width, height, [
        f"Style: Small,Outfit Medium,{sm_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{sm_fsp:.2f},0,1,0,0,4,0,0,0,1",
        f"Style: Hero,Playfair Display,{hr_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,{hr_fsp:.2f},0,1,0,0,4,0,0,0,1",
    ])
    events: List[str] = []

    def emit_small_line(words_list: List[Dict[str, Any]], t_end: float, start_x: float, y: float):
        if not words_list:
            return
        ratio, advs, _ = _fit_words_scale(sm_pil, [w["text"] for w in words_list], sm_fsp, sm_sw, max_w)
        eff_sw = sm_sw * ratio
        sz_tag = f"\\fs{sm_sz * ratio:.1f}\\fsp{sm_fsp * ratio:.2f}" if ratio < 0.999 else ""
        cur_x = start_x
        for w, w_adv in zip(words_list, advs):
            ws = w["start"]
            dur_ms = max(35, min(100, int(round((t_end - ws) * 1000.0 * 0.85))))
            txt = _esc_ass(w["text"])
            events.append(_dlg(0, ws, t_end, "Small",
                f"{{{sz_tag}\\an4\\pos({cur_x:.1f},{y + sdy:.1f})\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{sh_b:.1f}"
                f"\\t(0,{dur_ms},0.5,\\1a{sh_a})}}{txt}"
            ))
            events.append(_dlg(2, ws, t_end, "Small",
                f"{{{sz_tag}\\an4\\pos({cur_x:.1f},{y:.1f})\\1c&HEBF4F5&\\1a&HFF&\\bord0\\shad0\\blur{max(0.25, 0.25 * sh):.2f}"
                f"\\t(0,{dur_ms},0.5,\\1a&H00&)}}{txt}"
            ))
            cur_x += w_adv + eff_sw

    for g in plan["groups"]:
        t_end = g["end"]
        hero_text = g["hero"]["text"]
        hero_t = g["hero"]["start"]
        hr_ratio = _fit_line_scale(hr_pil, hero_text, hr_fsp, max_w)
        eff_hr_sz = hr_sz * hr_ratio
        eff_hr_fsp = hr_fsp * hr_ratio
        eff_hr_pil = _load_pil_for_ass("PlayfairDisplay-Bold.ttf", eff_hr_sz) if hr_ratio < 0.999 else hr_pil
        hero_w = _adv(eff_hr_pil, hero_text, eff_hr_fsp)
        sz_tag = f"\\fs{eff_hr_sz:.1f}\\fsp{eff_hr_fsp:.2f}" if hr_ratio < 0.999 else ""

        emit_small_line(g["l1"], t_end, x_left, y1)

        hero_dur_ms = max(35, min(100, int(round((t_end - hero_t) * 1000.0 * 0.85))))
        txt = _esc_ass(hero_text)
        events.append(_dlg(0, hero_t, t_end, "Hero",
            f"{{{sz_tag}\\an4\\pos({x_left:.1f},{y2 + sdy:.1f})\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{sh_b:.1f}"
            f"\\t(0,{hero_dur_ms},0.5,\\1a{sh_a})}}{txt}"
        ))
        events.append(_dlg(3, hero_t, t_end, "Hero",
            f"{{{sz_tag}\\an4\\pos({x_left:.1f},{y2:.1f})\\1c&HDAF3F7&\\1a&HFF&\\bord0\\shad0\\blur{max(0.25, 0.25 * sh):.2f}"
            f"\\t(0,{hero_dur_ms},0.5,\\1a&H00&)}}{txt}"
        ))

        if g["l3"]:
            _, _, l3_total = _fit_words_scale(sm_pil, [w["text"] for w in g["l3"]], sm_fsp, sm_sw, max_w)
            l3_x = max(x_left, x_left + hero_w + rpad - l3_total)
            emit_small_line(g["l3"], t_end, l3_x, y3)

    return header + "\n".join(events) + "\n"


def _build_headline_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["headline"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_w = width * 0.90

    hr_sz, hr_fsp = 224.0 * sh, 0.5 * sh
    sm_sz, sm_fsp, sm_sw = 48.0 * sh, -1.1 * sh, 13.0 * sh
    hr_pil = _load_pil_for_ass("Anton-Regular.ttf", hr_sz)
    sm_pil = _load_pil_for_ass("PlusJakartaSans-Bold.ttf", sm_sz)

    hy = 728.0 * pos_sh + dy_off
    conn_y = 728.0 * pos_sh + dy_off
    sh_a = _alpha_tag(0.58)
    sh_b = 8.0 * sh
    sdy = 3.0 * sh

    header = _ass_header(width, height, [
        f"Style: Hero,Anton,{hr_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{hr_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: Small,Plus Jakarta Sans,{sm_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,{sm_fsp:.2f},0,1,0,0,4,0,0,0,1",
    ])
    events: List[str] = []

    def emit_small_words(words_list: List[Dict[str, Any]], t_end: float, start_x: float, y: float):
        if not words_list:
            return
        ratio, advs, _ = _fit_words_scale(sm_pil, [w["text"] for w in words_list], sm_fsp, sm_sw, max_w)
        eff_sw = sm_sw * ratio
        sz_tag = f"\\fs{sm_sz * ratio:.1f}\\fsp{sm_fsp * ratio:.2f}" if ratio < 0.999 else ""
        cur_x = start_x
        for w, w_adv in zip(words_list, advs):
            ws = w["start"]
            dur_ms = max(35, min(90, int(round((t_end - ws) * 1000.0 * 0.85))))
            txt = _esc_ass(w["text"])
            events.append(_dlg(0, ws, t_end, "Small",
                f"{{{sz_tag}\\an4\\pos({cur_x:.1f},{y + sdy:.1f})\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{sh_b:.1f}"
                f"\\t(0,{dur_ms},0.5,\\1a{sh_a})}}{txt}"
            ))
            events.append(_dlg(2, ws, t_end, "Small",
                f"{{{sz_tag}\\an4\\pos({cur_x:.1f},{y:.1f})\\1c&HFFFFFF&\\1a&HFF&\\bord0\\shad0\\blur{max(0.25, 0.25 * sh):.2f}"
                f"\\t(0,{dur_ms},0.5,\\1a&H00&)}}{txt}"
            ))
            cur_x += w_adv + eff_sw

    for g in plan["groups"]:
        t_end = g["end"]
        if g["kind"] == "conn":
            _, _, tw = _fit_words_scale(sm_pil, [w["text"] for w in g["words"]], sm_fsp, sm_sw, max_w)
            emit_small_words(g["words"], t_end, cx - tw * 0.5, conn_y)
        else:
            ht = g["hero"]["text"]
            hero_t = g["hero"]["start"]
            ratio = _fit_line_scale(hr_pil, ht, hr_fsp, max_w)
            eff_hr_sz = hr_sz * ratio
            eff_hr_fsp = hr_fsp * ratio
            eff_hr_pil = _load_pil_for_ass("Anton-Regular.ttf", eff_hr_sz) if ratio < 0.999 else hr_pil
            hero_w = _adv(eff_hr_pil, ht, eff_hr_fsp)
            sz_tag = f"\\fs{eff_hr_sz:.1f}\\fsp{eff_hr_fsp:.2f}" if ratio < 0.999 else ""
            h_left = max(width * 0.05, cx - hero_w * 0.5)
            h_right = min(width * 0.95, cx + hero_w * 0.5)
            v_ratio = 0.35 + 0.65 * ratio
            cur_l1_y = hy - 96.0 * sh * v_ratio
            cur_l3_y = hy + 94.0 * sh * v_ratio

            emit_small_words(g["l1"], t_end, h_left, cur_l1_y)

            hero_dur_ms = max(35, min(90, int(round((t_end - hero_t) * 1000.0 * 0.85))))
            esc_ht = _esc_ass(ht)
            events.append(_dlg(0, hero_t, t_end, "Hero",
                f"{{{sz_tag}\\an5\\pos({cx:.1f},{hy + sdy:.1f})\\1c&H000000&\\1a&HFF&\\bord0\\shad0\\blur{sh_b:.1f}"
                f"\\t(0,{hero_dur_ms},0.5,\\1a{sh_a})}}{esc_ht}"
            ))
            events.append(_dlg(3, hero_t, t_end, "Hero",
                f"{{{sz_tag}\\an5\\pos({cx:.1f},{hy:.1f})\\1c&HFFFFFF&\\1a&HFF&\\bord0\\shad0\\blur{max(0.25, 0.25 * sh):.2f}"
                f"\\t(0,{hero_dur_ms},0.5,\\1a&H00&)}}{esc_ht}"
            ))

            if g["l3"]:
                _, _, l3_w = _fit_words_scale(sm_pil, [w["text"] for w in g["l3"]], sm_fsp, sm_sw, max_w)
                emit_small_words(g["l3"], t_end, max(width * 0.05, h_right - l3_w), cur_l3_y)

    return header + "\n".join(events) + "\n"


def _build_invert_ass_triplet(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> Tuple[str, str, str]:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["invert"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_hero_w = width * (540.0 / 606.0)
    max_w = width * 0.90

    hero_sz, hero_fsp = 118.0 * sh, -3.8 * sh
    lead_sz, lead_fsp, lead_sw = 42.0 * sh, -1.2 * sh, 11.0 * sh
    sm_sz, sm_fsp = 48.0 * sh, -1.2 * sh
    med_sz, med_fsp = 72.0 * sh, -2.0 * sh
    lrg_sz, lrg_fsp = 94.0 * sh, -2.8 * sh

    hero_pil = _load_pil_for_ass("Inter-Black.ttf", hero_sz)
    lead_pil = _load_pil_for_ass("Inter-Black.ttf", lead_sz)
    sm_pil = _load_pil_for_ass("PlusJakartaSans-ExtraBold.ttf", sm_sz)
    med_pil = _load_pil_for_ass("Inter-Black.ttf", med_sz)
    lrg_pil = _load_pil_for_ass("Inter-Black.ttf", lrg_sz)

    hero_y = max(height * 0.10, min(height * 0.36, 196.0 * pos_sh + dy_off * 0.35))
    lead_base_y = max(height * 0.06, min(height * 0.30, 148.0 * pos_sh + dy_off * 0.35))
    small_y = 700.0 * pos_sh + dy_off
    med_y = 688.0 * pos_sh + dy_off
    large_y = 680.0 * pos_sh + dy_off
    sb = 8.0 * sh
    sdy = 2.5 * sh
    sh_lead = _alpha_tag(0.35)
    sh_low = _alpha_tag(0.50)

    def fit_hero(word: str) -> Tuple[float, float, float, float]:
        raw_w = _adv(hero_pil, word, hero_fsp)
        if raw_w > max_hero_w > 1.0:
            r = max_hero_w / raw_w
            esz, efsp = hero_sz * r, hero_fsp * r
            epil = _load_pil_for_ass("Inter-Black.ttf", esz)
            ew = _adv(epil, word, efsp)
        else:
            esz, efsp, ew = hero_sz, hero_fsp, raw_w
        ely = lead_base_y if (esz / max(0.01, sh)) >= 100.0 else (hero_y - esz * 0.42)
        return esz, efsp, ew, ely

    col_header = _ass_header(width, height, [
        "Style: Solid,Inter Black,10,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
    ])
    mask_header = _ass_header(width, height, [
        f"Style: HeroMask,Inter Black,{hero_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{hero_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: MedMask,Inter Black,{med_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{med_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: LargeMask,Inter Black,{lrg_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{lrg_fsp:.2f},0,1,0,0,5,0,0,0,1",
    ])
    norm_header = _ass_header(width, height, [
        f"Style: Lead,Inter Black,{lead_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{lead_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: Small,Plus Jakarta Sans ExtraBold,{sm_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{sm_fsp:.2f},0,1,0,0,5,0,0,0,1",
    ])

    col_events: List[str] = []
    mask_events: List[str] = []
    norm_events: List[str] = []
    rect_draw = f"m 0 0 l {width} 0 {width} {height} 0 {height}"

    for cue in plan["top_heroes"]:
        t0, t1 = cue["hero_t0"], cue["end"]
        dur_ms = max(10, int(round((t1 - t0) * 1000.0)))
        in_ms = min(110, dur_ms // 2)
        out_ms = min(115, dur_ms - in_ms)
        out_start = max(in_ms, dur_ms - out_ms)
        esz, efsp, hero_w, eff_lead_y = fit_hero(cue["hero"])
        sz_tag = f"\\fs{esz:.1f}\\fsp{efsp:.2f}" if abs(esz - hero_sz) > 0.1 else ""
        col_events.append(_dlg(0, t0, t1, "Solid", f"{{\\an7\\pos(0,0)\\1c{cue['color_ass']}\\1a&H00&\\bord0\\shad0\\p1}}{rect_draw}{{\\p0}}"))
        mask_events.append(_dlg(1, t0, t1, "HeroMask",
            f"{{\\an5\\pos({cx:.1f},{hero_y:.1f}){sz_tag}\\1c&HFFFFFF&\\bord0\\shad0"
            f"\\fscx94\\fscy94\\blur{7.5 * sh:.1f}\\1a&HFF&"
            f"\\t(0,{in_ms},0.42,\\fscx100\\fscy100\\blur{max(0.25, 0.25 * sh):.2f}\\1a&H00&)"
            f"\\t({out_start},{dur_ms},1.0,\\blur{10.0 * sh:.1f}\\1a&HFF&)}}{_esc_ass(cue['hero'])}"
        ))

        cur_x = cx - hero_w * 0.5 + 4.0 * sh
        for lw in cue["lead_in"]:
            ww = _adv(lead_pil, lw["text"], lead_fsp)
            wcx = cur_x + ww * 0.5
            cur_x += ww + lead_sw
            wt0 = lw["start"]
            wdur = max(10, int(round((t1 - wt0) * 1000.0)))
            win_ms = min(85, wdur // 2)
            wout_ms = min(115, wdur - win_ms)
            wout_s = max(win_ms, wdur - wout_ms)
            txt = _esc_ass(lw["text"])
            norm_events.append(_dlg(0, wt0, t1, "Lead",
                f"{{\\an5\\pos({wcx:.1f},{eff_lead_y + sdy:.1f})\\1c&H000000&\\blur{sb + 2 * sh:.1f}\\1a&HFF&"
                f"\\t(0,{win_ms},0.45,\\blur{sb:.1f}\\1a{sh_lead})"
                f"\\t({wout_s},{wdur},1.0,\\blur{sb + 4 * sh:.1f}\\1a&HFF&)}}{txt}"
            ))
            norm_events.append(_dlg(1, wt0, t1, "Lead",
                f"{{\\an5\\pos({wcx:.1f},{eff_lead_y:.1f})\\1c&HFFFFFF&\\blur{6.0 * sh:.1f}\\1a&HFF&"
                f"\\t(0,{win_ms},0.45,\\blur{max(0.25, 0.25 * sh):.2f}\\1a&H00&)"
                f"\\t({wout_s},{wdur},1.0,\\blur{9.0 * sh:.1f}\\1a&HFF&)}}{txt}"
            ))

    for cue in plan["lower_diffs"]:
        t0, t1 = cue["t0"], cue["t1"]
        dur_ms = max(10, int(round((t1 - t0) * 1000.0)))
        if cue["tier"] == "large":
            style, y, base_sz, base_fsp, pil_f = "LargeMask", large_y, lrg_sz, lrg_fsp, lrg_pil
            in_ms = min(70, dur_ms // 2)
            out_ms = min(70, dur_ms - in_ms)
            init_blur = 5.5 * sh
        else:
            style, y, base_sz, base_fsp, pil_f = "MedMask", med_y, med_sz, med_fsp, med_pil
            in_ms = min(90, dur_ms // 2)
            out_ms = min(75, dur_ms - in_ms)
            init_blur = 6.5 * sh
        out_start = max(in_ms, dur_ms - out_ms)
        r = _fit_line_scale(pil_f, cue["text"], base_fsp, max_w)
        sz_tag = f"\\fs{base_sz * r:.1f}\\fsp{base_fsp * r:.2f}" if r < 0.999 else ""
        col_events.append(_dlg(0, t0, t1, "Solid", f"{{\\an7\\pos(0,0)\\1c{cue['color_ass']}\\1a&H00&\\bord0\\shad0\\p1}}{rect_draw}{{\\p0}}"))
        mask_events.append(_dlg(1, t0, t1, style,
            f"{{\\an5\\pos({cx:.1f},{y:.1f}){sz_tag}\\1c&HFFFFFF&\\bord0\\shad0"
            f"\\fscx95\\fscy95\\blur{init_blur:.1f}\\1a&HFF&"
            f"\\t(0,{in_ms},0.45,\\fscx100\\fscy100\\blur{max(0.25, 0.25 * sh):.2f}\\1a&H00&)"
            f"\\t({out_start},{dur_ms},1.0,\\blur{7.0 * sh:.1f}\\1a&HFF&)}}{_esc_ass(cue['text'])}"
        ))

    for cue in plan["lower_normals"]:
        t0, t1 = cue["t0"], cue["t1"]
        dur_ms = max(10, int(round((t1 - t0) * 1000.0)))
        if dur_ms < 180:
            in_ms = min(55, dur_ms // 2)
            out_ms = min(45, dur_ms - in_ms)
        else:
            in_ms = min(85, dur_ms // 2)
            out_ms = min(75, dur_ms - in_ms)
        out_start = max(in_ms, dur_ms - out_ms)
        r = _fit_line_scale(sm_pil, cue["text"], sm_fsp, max_w)
        sz_tag = f"\\fs{sm_sz * r:.1f}\\fsp{sm_fsp * r:.2f}" if r < 0.999 else ""
        txt = _esc_ass(cue["text"])
        norm_events.append(_dlg(0, t0, t1, "Small",
            f"{{\\an5\\pos({cx:.1f},{small_y + sdy:.1f}){sz_tag}\\1c&H000000&"
            f"\\fscx95\\fscy95\\blur{sb + 3 * sh:.1f}\\1a&HFF&"
            f"\\t(0,{in_ms},0.45,\\fscx100\\fscy100\\blur{sb:.1f}\\1a{sh_low})"
            f"\\t({out_start},{dur_ms},1.0,\\blur{sb + 3 * sh:.1f}\\1a&HFF&)}}{txt}"
        ))
        norm_events.append(_dlg(1, t0, t1, "Small",
            f"{{\\an5\\pos({cx:.1f},{small_y:.1f}){sz_tag}\\1c&HFFFFFF&"
            f"\\fscx95\\fscy95\\blur{6.0 * sh:.1f}\\1a&HFF&"
            f"\\t(0,{in_ms},0.45,\\fscx100\\fscy100\\blur{max(0.25, 0.25 * sh):.2f}\\1a&H00&)"
            f"\\t({out_start},{dur_ms},1.0,\\blur{6.5 * sh:.1f}\\1a&HFF&)}}{txt}"
        ))

    return col_header + "\n".join(col_events) + "\n", mask_header + "\n".join(mask_events) + "\n", norm_header + "\n".join(norm_events) + "\n"


def _build_marker_ass(plan: Dict[str, Any], width: int, height: int, size_scale: float, pos_x_pct: float, pos_y_pct: float) -> str:
    sh, dx_off, dy_off, _ = _scale_metrics(width, height, size_scale, pos_x_pct, pos_y_pct, STUDIO_SUB_PRESETS["marker"]["default_y"])
    pos_sh = height / 1080.0
    cx = width * 0.5 + dx_off
    max_w = width * (550.0 / 606.0)

    l1_sz, l1_fsp = 56.0 * sh, -0.6 * sh
    l2_sz, l2_fsp, l2_sw = 86.0 * sh, -1.6 * sh, 18.0 * sh
    l1_pil = _load_pil_for_ass("Urbanist-Light.ttf", l1_sz)
    l2_pil = _load_pil_for_ass("Kalam-Bold.ttf", l2_sz)

    l1_y = 708.0 * pos_sh + dy_off
    l1_single_y = 728.0 * pos_sh + dy_off
    l2_y = 752.0 * pos_sh + dy_off
    l1_sh_a = _alpha_tag(0.58)
    l2_sh_a = _alpha_tag(0.45)
    l2_gl_a = _alpha_tag(0.48)
    l1_sh_b = 8.0 * sh
    l2_sh_b = 7.0 * sh
    l2_gl_b = 14.0 * sh

    header = _ass_header(width, height, [
        f"Style: L1,Urbanist Light,{l1_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,{l1_fsp:.2f},0,1,0,0,5,0,0,0,1",
        f"Style: L2,Kalam,{l2_sz:.1f},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,{l2_fsp:.2f},0,1,0,0,5,0,0,0,1",
    ])
    events: List[str] = []

    for g in plan["groups"]:
        t0, t1 = g["start"], g["end"]
        l1_text = " ".join(w["text"] for w in g["l1"])
        cur_l1_y = l1_single_y if not g["l2"] else l1_y
        in_ms = min(150, max(20, int(round((t1 - t0) * 500.0))))
        r1 = _fit_line_scale(l1_pil, l1_text, l1_fsp, max_w)
        sz1 = f"\\fs{l1_sz * r1:.1f}\\fsp{l1_fsp * r1:.2f}" if r1 < 0.999 else ""
        esc_l1 = _esc_ass(l1_text)
        events.append(_dlg(0, t0, t1, "L1",
            f"{{\\an5\\pos({cx:.1f},{cur_l1_y + 2.0 * sh:.1f}){sz1}\\1c&H000000&"
            f"\\fscx95\\fscy95\\blur{l1_sh_b + 5.0 * sh:.1f}\\1a&HFF&"
            f"\\t(0,{in_ms},0.45,\\fscx100\\fscy100\\blur{l1_sh_b:.1f}\\1a{l1_sh_a})}}{esc_l1}"
        ))
        events.append(_dlg(1, t0, t1, "L1",
            f"{{\\an5\\pos({cx:.1f},{cur_l1_y:.1f}){sz1}\\1c&HFFFFFF&"
            f"\\fscx95\\fscy95\\blur{12.0 * sh:.1f}\\1a&HFF&"
            f"\\t(0,{in_ms},0.45,\\fscx100\\fscy100\\blur{max(0.25, 0.25 * sh):.2f}\\1a&H00&)}}{esc_l1}"
        ))

        if g["l2"]:
            r2, widths, total_w = _fit_words_scale(l2_pil, [w["text"] for w in g["l2"]], l2_fsp, l2_sw, max_w)
            eff_sw = l2_sw * r2
            sz2 = f"\\fs{l2_sz * r2:.1f}\\fsp{l2_fsp * r2:.2f}" if r2 < 0.999 else ""
            cur_x = cx - total_w * 0.5
            for w, ww in zip(g["l2"], widths):
                wcx = cur_x + ww * 0.5
                cur_x += ww + eff_sw
                wt0 = w["start"]
                w_in_ms = min(90, max(20, int(round((t1 - wt0) * 500.0))))
                esc_w = _esc_ass(w["text"])
                events.append(_dlg(2, wt0, t1, "L2",
                    f"{{\\an5\\pos({wcx:.1f},{l2_y + 2.5 * sh:.1f}){sz2}\\1c&H000000&"
                    f"\\fscx94\\fscy94\\blur{l2_sh_b + 4.0 * sh:.1f}\\1a&HFF&"
                    f"\\t(0,{w_in_ms},0.40,\\fscx100\\fscy100\\blur{l2_sh_b:.1f}\\1a{l2_sh_a})}}{esc_w}"
                ))
                events.append(_dlg(3, wt0, t1, "L2",
                    f"{{\\an5\\pos({wcx:.1f},{l2_y:.1f}){sz2}\\1c&H00E0FF&"
                    f"\\fscx94\\fscy94\\blur{l2_gl_b + 5.0 * sh:.1f}\\1a&HFF&"
                    f"\\t(0,{w_in_ms},0.40,\\fscx100\\fscy100\\blur{l2_gl_b:.1f}\\1a{l2_gl_a})}}{esc_w}"
                ))
                events.append(_dlg(4, wt0, t1, "L2",
                    f"{{\\an5\\pos({wcx:.1f},{l2_y:.1f}){sz2}\\1c&H00E4FF&"
                    f"\\fscx94\\fscy94\\blur{9.5 * sh:.1f}\\1a&HFF&"
                    f"\\t(0,{w_in_ms},0.40,\\fscx100\\fscy100\\blur{max(0.25, 0.25 * sh):.2f}\\1a&H00&)}}{esc_w}"
                ))

    return header + "\n".join(events) + "\n"


def _write_temp_ass(content: str, prefix: str = "luna_sub_") -> str:
    fd, path = tempfile.mkstemp(prefix=prefix, suffix=".ass")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def _ass_filter_arg(ass_path: str) -> str:
    filt = f"ass=filename='{_escape_ffmpeg_filter_path(ass_path)}'"
    if os.path.isdir(STUDIO_FONTS_DIR):
        filt += f":fontsdir='{_escape_ffmpeg_filter_path(STUDIO_FONTS_DIR)}'"
    return filt


@dataclass
class SubtitleFilterBundle:
    vf_filters: List[str] = field(default_factory=list)
    needs_complex_graph: bool = False
    target_fps: Optional[int] = None
    temp_files: List[str] = field(default_factory=list)
    diff_color_ass: Optional[str] = None
    diff_mask_ass: Optional[str] = None
    normal_ass: Optional[str] = None
    even_scale: bool = False

    def cleanup(self) -> None:
        for path in self.temp_files:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
        self.temp_files.clear()

    def build_complex_video_chain(
        self,
        in_label: str,
        out_label: str,
        pre_filters: Optional[List[str]] = None,
    ) -> str:
        """Build self-contained FFmpeg filter_complex chain for difference-blended presets."""
        pre = ",".join(f for f in (pre_filters or []) if f)
        pre_part = f"{pre}," if pre else ""
        tail_scale = ",scale=trunc(iw/2)*2:trunc(ih/2)*2" if self.even_scale else ""
        if not self.needs_complex_graph or not self.diff_color_ass or not self.diff_mask_ass or not self.normal_ass:
            vf = ",".join(self.vf_filters)
            chain = f"{pre_part}{vf}{tail_scale}" if vf else f"{pre.rstrip(',')}{tail_scale}"
            return f"{in_label}{chain}{out_label}" if chain else f"{in_label}null{out_label}"

        col_f = _ass_filter_arg(self.diff_color_ass)
        mask_f = _ass_filter_arg(self.diff_mask_ass)
        norm_f = _ass_filter_arg(self.normal_ass)
        return (
            f"{in_label}{pre_part}format=gbrp,split=3[sub_ba][sub_bb][sub_blk];"
            f"[sub_blk]lutrgb=r=0:g=0:b=0,split=2[sub_bc][sub_bm];"
            f"[sub_bc]{col_f},format=gbrp[sub_fc];"
            f"[sub_bm]{mask_f},format=gbrp[sub_fm];"
            f"[sub_ba][sub_fc]blend=all_mode=difference:shortest=1[sub_df];"
            f"[sub_bb][sub_df][sub_fm]maskedmerge,format=yuv420p,{norm_f},setsar=1{tail_scale}{out_label}"
        )


def build_studio_ass(
    style_key: str,
    resolved_words: List[Dict[str, Any]],
    span: float,
    width: int,
    height: int,
    size_scale: float,
    pos_x_pct: float,
    pos_y_pct: float,
) -> str:
    """Build primary ASS script string for any v3.4.0 preset (for tests and simple presets)."""
    style = resolve_sub_style(style_key, default="selene")
    plan = plan_preset_timeline(style, resolved_words, span)
    if style == "spotlight":
        return _build_spotlight_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
    if style == "stacked":
        return _build_stacked_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
    if style == "punch":
        return _build_punch_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
    if style == "emerald":
        return _build_emerald_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
    if style == "editorial":
        return _build_editorial_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
    if style == "headline":
        return _build_headline_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
    if style == "invert":
        _, _, norm_ass = _build_invert_ass_triplet(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
        return norm_ass
    return _build_marker_ass(plan, width, height, size_scale, pos_x_pct, pos_y_pct)


def build_subtitle_filter_bundle(
    cues: List[Dict[str, Any]],
    trim_start: float,
    trim_end: float,
    width: int,
    height: int,
    size_scale: float,
    pos_x_pct: float,
    pos_y_pct: float,
    sub_style: str,
    words: Optional[List[Dict[str, Any]]] = None,
    *,
    selene_builder: Optional[Callable[..., str]] = None,
    resolve_words_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    pts_offset: Optional[float] = None,
) -> SubtitleFilterBundle:
    """Create temporary ASS files and return a ready-to-use SubtitleFilterBundle."""
    bundle = SubtitleFilterBundle(even_scale=(width <= 0 or height <= 0 or width % 2 != 0 or height % 2 != 0))
    style = resolve_sub_style(sub_style, default="none")
    if style == "none" or not cues:
        return bundle

    if style == "selene":
        if selene_builder is None:
            return bundle
        ass_text = selene_builder(cues, trim_start, trim_end, width, height, size_scale, pos_x_pct, pos_y_pct)
        ass_path = _write_temp_ass(ass_text, prefix="luna_selene_")
        bundle.temp_files.append(ass_path)
        if pts_offset is not None:
            bundle.vf_filters.append(f"setpts=PTS-STARTPTS+{max(0.0, float(pts_offset)):.6f}/TB")
        else:
            bundle.vf_filters.append("setpts=PTS-STARTPTS")
        bundle.vf_filters.append(_ass_filter_arg(ass_path))
        return bundle

    resolved_words = (
        resolve_words_fn(cues, words, trim_start, trim_end)
        if resolve_words_fn is not None
        else list(words or [])
    )
    span = max(0.2, float(trim_end) - float(trim_start))

    if style == "invert":
        plan = plan_preset_timeline("invert", resolved_words, span)
        col_ass, mask_ass, norm_ass = _build_invert_ass_triplet(plan, width, height, size_scale, pos_x_pct, pos_y_pct)
        has_diff = bool(plan["top_heroes"] or plan["lower_diffs"])
        norm_path = _write_temp_ass(norm_ass, prefix="luna_inv_norm_")
        bundle.temp_files.append(norm_path)
        bundle.normal_ass = norm_path
        if pts_offset is None:
            bundle.target_fps = 60
        if not has_diff:
            if pts_offset is not None:
                bundle.vf_filters.append(f"setpts=PTS-STARTPTS+{max(0.0, float(pts_offset)):.6f}/TB")
            else:
                bundle.vf_filters.append("setpts=PTS-STARTPTS")
                bundle.vf_filters.append("fps=60")
            bundle.vf_filters.append(_ass_filter_arg(norm_path))
            return bundle
        col_path = _write_temp_ass(col_ass, prefix="luna_inv_col_")
        mask_path = _write_temp_ass(mask_ass, prefix="luna_inv_mask_")
        bundle.temp_files.extend([col_path, mask_path])
        bundle.diff_color_ass = col_path
        bundle.diff_mask_ass = mask_path
        bundle.needs_complex_graph = True
        return bundle

    ass_text = build_studio_ass(style, resolved_words, span, width, height, size_scale, pos_x_pct, pos_y_pct)
    ass_path = _write_temp_ass(ass_text, prefix=f"luna_{style}_")
    bundle.temp_files.append(ass_path)
    if pts_offset is not None:
        bundle.vf_filters.append(f"setpts=PTS-STARTPTS+{max(0.0, float(pts_offset)):.6f}/TB")
    else:
        bundle.vf_filters.append("setpts=PTS-STARTPTS")
        if style in ANIMATED_SUB_STYLES:
            bundle.target_fps = 60
            bundle.vf_filters.append("fps=60")
    bundle.vf_filters.append(_ass_filter_arg(ass_path))
    return bundle
