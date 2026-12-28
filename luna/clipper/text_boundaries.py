# Copyright (C) 2026 Miqdad
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of Luna. See LICENSE and NOTICE at the repository root.

"""Pure-Python linguistic boundary guards, utterance helpers, and lightweight topic segmentation.

Zero external ML dependencies so it runs in <0.2s even on <8 GB RAM machines.
"""
import bisect
import math
import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

SENTENCE_ENDINGS = (".", "!", "?", "\u3002", "\uff01", "\uff1f")

_ABBREVIATIONS: Set[str] = {
    "dr.", "mr.", "mrs.", "ms.", "prof.", "st.", "vs.", "etc.", "no.", "rp.",
    "e.g.", "i.e.", "u.s.", "u.k.", "pt.", "cv.", "tbk.", "jl.", "hj.", "h.",
}

_TRAILING_HANGING_WORDS: Set[str] = {
    # Indonesian connectors / open prepositions / incomplete clause tails
    "karena", "karna", "tapi", "tetapi", "jadi", "kalau", "kalo", "nah",
    "misalnya", "misal", "terus", "trus", "lalu", "dan", "atau", "yang",
    "dengan", "untuk", "buat", "dari", "ke", "di", "pada", "bahwa", "supaya",
    "agar", "sehingga", "kayak", "kaya", "seperti", "pas", "waktu", "ketika",
    "saat", "makanya", "padahal", "sedangkan", "sementara", "adalah", "yaitu",
    "yakni", "gini", "begini", "sama", "tentang", "soal", "soalnya", "biar",
    "kalopun", "walaupun", "meskipun", "sampai", "sampe", "hingga", "hingga",
    "kalau", "selain", "sebelum", "sesudah", "setelah", "ketika", "kalau",
    # English connectors / open prepositions / articles
    "and", "but", "so", "because", "or", "that", "which", "who", "where",
    "when", "if", "then", "with", "for", "from", "to", "in", "on", "at",
    "of", "the", "a", "an", "like", "about", "into", "while", "although",
    "though", "however", "actually", "basically", "meaning", "whether",
}

_WEAK_OPENING_WORDS: Set[str] = {
    "tapi", "tetapi", "karena", "karna", "terus", "trus", "dan", "atau",
    "jadi", "yang", "sehingga", "makanya", "padahal", "sedangkan", "soalnya",
    "and", "but", "so", "because", "which", "that", "or", "then", "however",
    "yet", "nor",
}

_CONTINUATION_OPENERS: Set[str] = {
    # Indonesian argument / explanation / contrast continuations
    "tapi", "tetapi", "karena", "karna", "makanya", "jadi", "sedangkan",
    "sementara", "padahal", "akhirnya", "soalnya", "maksudnya", "contohnya",
    "artinya", "apalagi", "nah", "terus", "trus", "lalu", "bahkan", "malah",
    "cuman", "cuma", "kecuali", "sehingga", "makannya", "misalnya",
    # English argument / explanation / contrast continuations
    "but", "because", "however", "though", "although", "instead", "meanwhile",
    "while", "so", "then", "actually", "basically", "meaning", "plus",
    "except", "otherwise", "therefore", "which",
}

_CONTINUATION_TWO_WORD_OPENERS: Set[Tuple[str, str]] = {
    ("gua", "cuma"), ("gue", "cuma"), ("aku", "cuma"), ("yang", "penting"),
    ("that's", "why"), ("thats", "why"), ("which", "means"), ("in", "fact"),
    ("for", "example"), ("on", "top"), ("not", "only"), ("the", "problem"),
    ("the", "thing"), ("and", "then"), ("so", "basically"),
}

_SHORT_SETUP_RESPONSES: Set[str] = {
    "oke", "ok", "okay", "iya", "ya", "yap", "yep", "betul", "bener", "benar",
    "nah", "gini", "begini", "semenit", "sebentar", "tunggu", "wait", "kenapa",
    "why", "contoh", "misalnya", "serius", "beneran", "really", "right",
    "yeah", "yes", "no", "nope", "exactly", "listen", "look", "watch",
    "ready", "siap", "lanjut", "terus", "bentar", "coba", "gini",
}

_OPEN_DEMONSTRATIVES: Set[str] = {"ini", "itu", "these", "those", "this"}

_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u00C0-\u024F']+")
_DECIMAL_RE = re.compile(r"\d+\.\d*$")

_STOPWORDS: Set[str] = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "untuk", "dengan", "pada",
    "juga", "atau", "ada", "tidak", "gak", "ga", "enggak", "nggak", "bisa",
    "akan", "sudah", "udah", "kalau", "kalo", "tapi", "karena", "jadi", "gua",
    "gue", "aku", "lu", "elo", "lo", "kamu", "dia", "mereka", "kita", "kami",
    "nya", "ya", "nih", "tuh", "sih", "dong", "deh", "lah", "kan", "gitu",
    "banget", "cuma", "cuman", "terus", "lagi", "aja", "buat", "sama", "kayak",
    "the", "and", "to", "of", "a", "in", "is", "it", "you", "that", "for",
    "on", "are", "with", "as", "this", "be", "at", "have", "from", "or", "by",
    "not", "but", "they", "we", "an", "was", "so", "if", "my", "your", "just",
    "like", "about", "what", "when", "out", "up", "all", "can", "do", "there",
    "one", "very", "really", "actually", "going", "know", "think", "right",
}

_LISTICLE_CUE_RE = re.compile(
    r"\b(?:number\s+\d+|#\d+|next\s+(?:up|one|repo|tool|app)|first(?:ly)?|second(?:ly)?|third(?:ly)?|"
    r"lastly|finally|this\s+(?:person|guy|repo|project|tool)|here'?s?\s+(?:another|one|the\s+next)|"
    r"yang\s+(?:pertama|kedua|ketiga|keempat|kelima|terakhir|berikutnya|selanjutnya)|"
    r"nomor\s+\d+|poin\s+(?:pertama|kedua|ketiga|\d+))\b",
    re.IGNORECASE,
)


def group_utterances(
    segments: Sequence[Dict],
    *,
    pause_gap: float = 0.55,
    max_utterance_s: float = 9.0,
    max_chars: int = 160,
) -> List[Dict]:
    """Merge fragmented short mid-sentence cues into clean utterance units without altering complete ones."""
    if not segments:
        return []
    merged: List[Dict] = []
    for raw in segments:
        txt = " ".join(str(raw.get("text") or "").split()).strip()
        if not txt:
            continue
        seg = {
            "start": round(float(raw["start"]), 3),
            "end": round(max(float(raw["start"]) + 0.05, float(raw["end"])), 3),
            "text": txt,
        }
        if not merged:
            merged.append(seg)
            continue
        prev = merged[-1]
        gap = seg["start"] - prev["end"]
        combined_dur = seg["end"] - prev["start"]
        combined_len = len(prev["text"]) + 1 + len(seg["text"])
        prev_closed = ends_sentence(prev["text"])
        if (
            not prev_closed
            and gap < pause_gap
            and combined_dur <= max_utterance_s
            and combined_len <= max_chars
        ):
            prev["end"] = max(prev["end"], seg["end"])
            prev["text"] = f"{prev['text']} {seg['text']}".strip()
        else:
            merged.append(seg)
    return merged


def is_sentence_ending_token(token: str) -> bool:
    """True when a word token cleanly terminates a sentence (excluding abbreviations and decimals)."""
    stripped = str(token or "").strip()
    if not stripped:
        return False
    low = stripped.lower().rstrip('"\')]}')
    if not low or not low.endswith(SENTENCE_ENDINGS):
        return False
    if low in _ABBREVIATIONS:
        return False
    if _DECIMAL_RE.search(low):
        return False
    if len(low) == 2 and low[0].isalpha() and low[1] == ".":
        return False
    return True


def ends_sentence(text: str) -> bool:
    """True when text finishes cleanly with sentence-ending punctuation."""
    toks = str(text or "").strip().split()
    if not toks:
        return False
    return is_sentence_ending_token(toks[-1])


def is_question_ending(text: str) -> bool:
    """True when text finishes on an open question."""
    cleaned = str(text or "").strip().rstrip('"\')]}')
    if not cleaned:
        return False
    return cleaned.endswith(("?", "\uff1f"))


def has_hanging_ending(text: str) -> bool:
    """True when text ends on an incomplete connector, preposition, or open clause."""
    cleaned = str(text or "").strip()
    if not cleaned:
        return True
    if is_question_ending(cleaned):
        return True
    if ends_sentence(cleaned):
        return False
    toks = cleaned.split()
    if not toks:
        return True
    last_tok = toks[-1].strip(".,;:!?\"'()[]{}").lower()
    if last_tok in _TRAILING_HANGING_WORDS:
        return True
    if last_tok in _OPEN_DEMONSTRATIVES:
        return True
    # Trailing comma or colon signals the speaker is mid-enumeration/explanation
    if cleaned.endswith((",", ":", ";", "-")):
        return True
    return False


def is_orphan_tail_fragment(text: str) -> bool:
    """True for 1-2 word leftover sentence tails like 'harusnya.' or 'masalah.' at segment start."""
    cleaned = str(text or "").strip()
    if not cleaned:
        return True
    toks = cleaned.split()
    if len(toks) <= 2 and ends_sentence(cleaned) and not is_question_ending(cleaned):
        first_w = toks[0].strip(".,;:!?\"'()[]{}")
        if first_w and first_w[0].islower():
            return True
    if len(toks) == 1 and toks[0].strip(".,;:!?\"'()[]{}").lower() in _TRAILING_HANGING_WORDS:
        return True
    return False


def has_weak_opening(text: str, prev_text: str = "", prev_gap: float = 1.0) -> bool:
    """True when a clip opening begins mid-clause or as an orphan tail of the previous sentence."""
    cleaned = str(text or "").strip()
    if not cleaned:
        return True
    if is_orphan_tail_fragment(cleaned):
        return True
    toks = cleaned.split()
    first_raw = toks[0].strip("\"'([{")
    first_low = first_raw.rstrip(".,;:!?").lower()
    prev_closed = not prev_text or ends_sentence(prev_text)
    if not prev_closed and prev_gap < 0.45:
        if first_raw and first_raw[0].islower():
            return True
        if first_low in _WEAK_OPENING_WORDS:
            return True
    return False


def is_short_setup_ending(text: str) -> bool:
    """True when a segment is a tiny setup/acknowledgement ('Oke.', 'Iya.', 'Semenit.') that leaves the clip hanging."""
    cleaned = str(text or "").strip()
    if not cleaned:
        return True
    toks = [t.strip(".,;:!?\"'()[]{}").lower() for t in cleaned.split()]
    toks = [t for t in toks if t]
    if not toks:
        return True
    if len(toks) <= 3 and toks[-1] in _SHORT_SETUP_RESPONSES:
        return True
    if len(toks) <= 2 and cleaned.endswith((":", "...")):
        return True
    return False


def next_segment_continues_thought(
    next_text: str,
    gap_after: float,
    *,
    has_punctuation: bool = True,
    curr_closed: bool = False,
) -> bool:
    """Look-ahead guard: True when next segment tightly continues the current argument or punchline."""
    if gap_after >= 0.70:
        return False
    cleaned = str(next_text or "").strip()
    if not cleaned:
        return False
    raw_toks = cleaned.split()
    first_raw = raw_toks[0].strip("\"'([{")
    norm_toks = [t.strip(".,;:!?\"'()[]{}").lower() for t in raw_toks[:2]]
    norm_toks = [t for t in norm_toks if t]
    if not norm_toks:
        return False
    if not curr_closed and has_punctuation and gap_after < 0.45 and first_raw and first_raw[0].islower():
        return True
    if norm_toks[0] in _CONTINUATION_OPENERS:
        return True
    if len(norm_toks) >= 2 and (norm_toks[0], norm_toks[1]) in _CONTINUATION_TWO_WORD_OPENERS:
        return True
    return False


def refine_clip_segment_bounds(
    segments: Sequence[Dict],
    first: int,
    last: int,
    *,
    min_s: float = 15.0,
    target_max_s: float = 60.0,
    soft_max_s: float = 75.0,
    window_start: int = 0,
    window_stop: Optional[int] = None,
    peak_idx: Optional[int] = None,
) -> Tuple[int, int]:
    """Snap [first, last] cleanly to natural sentence starts and complete non-hanging endings.

    Prevents starting on leftover 1-2 word tails ('harusnya.') or mid-clause connectors, and
    prevents ending mid-question, on short setup responses ('Oke.', 'Semenit.'), or right before
    a tightly attached continuation ('Tapi...', 'Karena...', 'Makanya...'), while honoring
    soft_max_s and preserving peak_idx inside [first, last].
    """
    n = len(segments)
    if n == 0:
        return 0, 0
    lo_bound = max(0, int(window_start))
    hi_bound = min(n - 1, (int(window_stop) - 1) if window_stop is not None else (n - 1))
    first = max(lo_bound, min(hi_bound, int(first)))
    last = max(first, min(hi_bound, int(last)))
    orig_last = last
    eff_peak: Optional[int] = None
    if peak_idx is not None:
        try:
            pk = int(peak_idx)
            if first <= pk <= last:
                eff_peak = pk
        except (TypeError, ValueError):
            pass
    min_keep_last = min(eff_peak + 1, orig_last) if eff_peak is not None else first

    def _span(a: int, b: int) -> float:
        return float(segments[b]["end"]) - float(segments[a]["start"])

    def _gap_after(idx: int) -> float:
        if idx + 1 >= n:
            return 9.9
        return max(0.0, float(segments[idx + 1]["start"]) - float(segments[idx]["end"]))

    def _gap_before(idx: int) -> float:
        if idx <= 0:
            return 9.9
        return max(0.0, float(segments[idx]["start"]) - float(segments[idx - 1]["end"]))

    probe_lo = max(lo_bound, first - 2)
    probe_hi = min(hi_bound + 1, last + 6)
    has_punctuation = any(ends_sentence(str(segments[k].get("text") or "")) for k in range(probe_lo, probe_hi))
    has_pause_valleys = any(
        _gap_after(k) >= 0.45 for k in range(probe_lo, min(hi_bound, probe_hi))
    )

    def _is_bad_end(idx: int) -> bool:
        txt = str(segments[idx].get("text") or "")
        if is_question_ending(txt) or has_hanging_ending(txt):
            return True
        gap_next = _gap_after(idx)
        if idx + 1 <= hi_bound:
            if is_short_setup_ending(txt) and gap_next < 1.25:
                return True
            nxt_txt = str(segments[idx + 1].get("text") or "")
            if next_segment_continues_thought(
                nxt_txt, gap_next, has_punctuation=has_punctuation, curr_closed=ends_sentence(txt)
            ):
                return True
        if has_punctuation and not ends_sentence(txt) and gap_next < 0.35:
            return True
        # Unpunctuated ASR (e.g. Groq Whisper): avoid cutting mid-flow when real pause valleys exist nearby
        if not has_punctuation and has_pause_valleys and idx + 1 <= hi_bound and gap_next < 0.35:
            return True
        return False

    # 1. Starting Guard: drop orphan tail fragments or snap weak mid-clause openings
    for _ in range(2):
        if first >= last:
            break
        cur_txt = str(segments[first].get("text") or "")
        prev_txt = str(segments[first - 1].get("text") or "") if first > 0 else ""
        prev_gap = _gap_before(first)
        if is_orphan_tail_fragment(cur_txt):
            if (eff_peak is None or first + 1 <= eff_peak) and first + 1 <= last and _span(first + 1, last) >= min_s * 0.85:
                first += 1
                continue
        if has_punctuation and has_weak_opening(cur_txt, prev_txt, prev_gap):
            # Prefer stepping back 1-2 segments to the true start of this sentence if within soft_max_s
            stepped_back = False
            for back in (1, 2):
                cand = first - back
                if cand < lo_bound:
                    break
                if _span(cand, last) > soft_max_s:
                    break
                cand_prev = str(segments[cand - 1].get("text") or "") if cand > 0 else ""
                if not has_weak_opening(str(segments[cand].get("text") or ""), cand_prev, _gap_before(cand)):
                    first = cand
                    stepped_back = True
                    break
            if stepped_back:
                break
            # Otherwise advance 1 segment if it lands cleanly and keeps length healthy
            if (eff_peak is None or first + 1 <= eff_peak) and first + 1 <= last and _span(first + 1, last) >= min_s:
                nxt_txt = str(segments[first + 1].get("text") or "")
                if not has_weak_opening(nxt_txt, cur_txt, _gap_after(first)):
                    first += 1
                    continue
        break

    # 2. Enforce soft_max_s upper ceiling without blind mid-sentence cuts
    was_over_soft_max = _span(first, last) > soft_max_s
    if was_over_soft_max:
        if eff_peak is not None:
            min_end = max(first, min_keep_last)
            fits = [i for i in range(min_end, last + 1) if _span(first, i) <= soft_max_s]
            if not fits:
                fits = [i for i in range(max(first, eff_peak), last + 1) if _span(first, i) <= soft_max_s]
            if not fits:
                print(
                    f"[boundaries] peak_idx={eff_peak} exceeds soft_max_s={soft_max_s:.1f}s "
                    f"from first={first}; falling back",
                    flush=True,
                )
                fits = [i for i in range(first, last + 1) if _span(first, i) <= soft_max_s]
        else:
            fits = [i for i in range(first, last + 1) if _span(first, i) <= soft_max_s]
        clean_fits = [i for i in fits if not _is_bad_end(i)]
        target_clean = [i for i in clean_fits if _span(first, i) <= target_max_s and _span(first, i) >= min_s]
        if target_clean:
            last = target_clean[-1]
        elif clean_fits:
            last = clean_fits[-1]
        elif fits:
            last = fits[-1]

    # 3. Expand if shorter than min_s (respecting soft_max_s)
    while _span(first, last) < min_s:
        if last + 1 <= hi_bound and _span(first, last + 1) <= soft_max_s:
            last += 1
        elif first > lo_bound and _span(first - 1, last) <= soft_max_s:
            first -= 1
        else:
            break

    # 4. Ending Guard: never stop on an unanswered question, connector, or mid-sentence tight run
    max_extra = 8 if is_question_ending(str(segments[last].get("text") or "")) else 6
    extra_used = 0
    while extra_used < max_extra and _is_bad_end(last):
        if last + 1 <= hi_bound and _span(first, last + 1) <= soft_max_s:
            last += 1
            extra_used += 1
        else:
            break

    # Normal path: keep extension position without trimming back past orig_last / peak.
    # Over-ceiling path: trim back only while respecting min_s and peak invariant.
    if was_over_soft_max and _is_bad_end(last):
        min_trim = max(first, min_keep_last)
        for back_idx in range(last - 1, min_trim - 1, -1):
            if _span(first, back_idx) < min_s:
                break
            if not _is_bad_end(back_idx):
                last = back_idx
                break

    if eff_peak is not None and not (first <= eff_peak <= last):
        print(
            f"[boundaries] peak_idx={eff_peak} fell outside refined [{first}, {last}]",
            flush=True,
        )
    return first, last


def _content_tokens(text: str) -> List[str]:
    return [
        t for t in (m.group(0).lower() for m in _TOKEN_RE.finditer(text or ""))
        if len(t) >= 3 and t not in _STOPWORDS and not t.isdigit()
    ]


def segment_topics_texttiling(
    segments: Sequence[Dict],
    *,
    block_words: int = 75,
    min_segment_seconds: float = 28.0,
) -> List[int]:
    """Lightweight pure-Python TextTiling (TF-IDF cosine similarity) topic boundary detector.

    Returns sorted segment start indexes where a topic shift occurs (always includes 0).
    Runs in <0.2s on 100-minute transcripts with negligible RAM (<8 GB friendly).
    """
    n = len(segments)
    if n <= 3:
        return [0] if n else []

    seg_tokens: List[List[str]] = [_content_tokens(str(s.get("text") or "")) for s in segments]

    # Build lightweight pseudo-sentences / blocks of ~block_words tokens for TextTiling comparison
    blocks: List[Tuple[int, int, Dict[str, int]]] = []
    cur_start = 0
    cur_counts: Dict[str, int] = {}
    cur_wc = 0
    for i, toks in enumerate(seg_tokens):
        for tok in toks:
            cur_counts[tok] = cur_counts.get(tok, 0) + 1
        cur_wc += len(toks)
        dur = float(segments[i]["end"]) - float(segments[cur_start]["start"])
        if cur_wc >= block_words or dur >= 30.0:
            blocks.append((cur_start, i, cur_counts))
            cur_start = i + 1
            cur_counts = {}
            cur_wc = 0
    if cur_start < n:
        if blocks and cur_wc < max(8, block_words // 4):
            prev_s, _, prev_c = blocks[-1]
            for tok, cnt in cur_counts.items():
                prev_c[tok] = prev_c.get(tok, 0) + cnt
            blocks[-1] = (prev_s, n - 1, prev_c)
        else:
            blocks.append((cur_start, n - 1, cur_counts))

    m = len(blocks)
    if m <= 1:
        cand_indices: Set[int] = set()
        for seg_i in range(1, n):
            head_txt = str(segments[seg_i].get("text") or "")[:48]
            if _LISTICLE_CUE_RE.search(head_txt):
                cand_indices.add(seg_i)
        out = [0]
        last_t = float(segments[0]["start"])
        for idx in sorted(cand_indices):
            ct = float(segments[idx]["start"])
            if ct - last_t >= min_segment_seconds:
                out.append(idx)
                last_t = ct
        return out

    # Document frequency across blocks for TF-IDF weighting
    df: Dict[str, int] = {}
    for _, _, counts in blocks:
        for tok in counts:
            df[tok] = df.get(tok, 0) + 1
    idf = {tok: math.log((m + 1.0) / (freq + 1.0)) + 1.0 for tok, freq in df.items()}

    def _tfidf_cosine(c1: Dict[str, int], c2: Dict[str, int]) -> float:
        if not c1 or not c2:
            return 0.0
        dot = 0.0
        for tok, v1 in c1.items():
            v2 = c2.get(tok)
            if v2:
                w = idf.get(tok, 1.0)
                dot += (v1 * w) * (v2 * w)
        if dot <= 0.0:
            return 0.0
        n1 = math.sqrt(sum((v * idf.get(tok, 1.0)) ** 2 for tok, v in c1.items()))
        n2 = math.sqrt(sum((v * idf.get(tok, 1.0)) ** 2 for tok, v in c2.items()))
        return dot / max(1e-9, n1 * n2)

    # Gap similarity score between adjacent blocks i and i+1 (weighted neighborhood preserves sharp short shifts)
    sims: List[float] = []
    for i in range(m - 1):
        left_c: Dict[str, int] = {tok: cnt * 2 for tok, cnt in blocks[i][2].items()}
        if i > 0:
            for tok, cnt in blocks[i - 1][2].items():
                left_c[tok] = left_c.get(tok, 0) + cnt
        right_c: Dict[str, int] = {tok: cnt * 2 for tok, cnt in blocks[i + 1][2].items()}
        if i + 2 < m:
            for tok, cnt in blocks[i + 2][2].items():
                right_c[tok] = right_c.get(tok, 0) + cnt
        sims.append(_tfidf_cosine(left_c, right_c))

    # Depth score: how deep a local valley is compared to left & right peaks (classic Hearst TextTiling)
    depths: List[float] = []
    for i, sim in enumerate(sims):
        l_peak = sim
        for j in range(i - 1, -1, -1):
            if sims[j] >= l_peak:
                l_peak = sims[j]
            else:
                break
        r_peak = sim
        for j in range(i + 1, len(sims)):
            if sims[j] >= r_peak:
                r_peak = sims[j]
            else:
                break
        depths.append((l_peak - sim) + (r_peak - sim))

    mean_d = sum(depths) / len(depths)
    var_d = sum((d - mean_d) ** 2 for d in depths) / len(depths)
    std_d = math.sqrt(var_d)
    threshold = max(0.08, mean_d + 0.55 * std_d)
    mean_sim = sum(sims) / len(sims)

    # Explicit listicle/section cues mark exact segment starts and take priority over nearby block edges
    explicit_indices: List[int] = []
    for seg_i in range(1, n):
        head_txt = str(segments[seg_i].get("text") or "")[:48]
        if _LISTICLE_CUE_RE.search(head_txt):
            explicit_indices.append(seg_i)

    valley_indices: List[int] = []
    for i, d in enumerate(depths):
        cand_seg_idx = blocks[i + 1][0]
        if d >= threshold or (sims[i] <= 0.05 and mean_sim >= 0.12):
            valley_indices.append(cand_seg_idx)

    # Accept explicit cues first (respecting min_segment_seconds), then add non-colliding TF-IDF valleys
    picked: List[int] = [0]
    for cand_seg_idx in explicit_indices:
        ct = float(segments[cand_seg_idx]["start"])
        if ct - float(segments[picked[-1]]["start"]) >= min_segment_seconds:
            picked.append(cand_seg_idx)

    for cand_seg_idx in valley_indices:
        ct = float(segments[cand_seg_idx]["start"])
        if all(abs(ct - float(segments[p]["start"])) >= min_segment_seconds for p in picked):
            picked.append(cand_seg_idx)

    picked.sort()
    return picked


def detect_content_type(
    segments: Sequence[Dict],
    duration: float,
    *,
    heatmap: Optional[Sequence[Dict]] = None,
    topic_boundaries: Optional[Sequence[int]] = None,
) -> str:
    """Classify video content automatically as 'gaming', 'listicle', or 'talk'."""
    if not segments:
        return "gaming"
    eff_dur = float(duration or 0.0)
    if eff_dur <= 0.0:
        eff_dur = max(1.0, float(segments[-1]["end"]) - float(segments[0]["start"]))
    total_words = sum(len(str(s.get("text") or "").split()) for s in segments)
    wpm = total_words / max(0.25, eff_dur / 60.0)

    # Low-speech / reaction-heavy footage (e.g. GTA gameplay with 904 words in 18m -> ~50 wpm)
    if wpm < 65.0:
        return "gaming"

    # High topic-shift density + explicit transition cues indicate listicle/tutorial compilations
    bounds = list(topic_boundaries) if topic_boundaries is not None else segment_topics_texttiling(segments)
    cue_hits = sum(1 for s in segments if _LISTICLE_CUE_RE.search(str(s.get("text") or "")))
    minutes = max(1.0, eff_dur / 60.0)
    shifts_per_min = max(0, len(bounds) - 1) / minutes
    if cue_hits >= 3 and (cue_hits / minutes >= 0.30 or shifts_per_min >= 0.45):
        return "listicle"

    return "talk"


def _normalize_timed_words(words: Sequence[Dict]) -> List[Dict]:
    """Filter and sort valid timed word dicts as [{start, end, text}]."""
    out: List[Dict] = []
    for w in words or ():
        if not isinstance(w, dict):
            continue
        text = str(w.get("text") if w.get("text") is not None else (w.get("word") or "")).strip()
        if not text:
            continue
        try:
            ws = float(w["start"])
            we = float(w["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(ws) and math.isfinite(we)) or we < ws:
            continue
        out.append({"start": max(0.0, ws), "end": max(0.0, we), "text": text})
    out.sort(key=lambda item: (item["start"], item["end"]))
    return out


def snap_clip_bounds_to_words(
    start_time: float,
    end_time: float,
    words: Sequence[Dict],
    *,
    duration: float = 0.0,
    lead_in: float = 0.12,
    tail_out: float = 0.25,
    min_clip_s: float = 0.0,
    max_clip_s: float = 0.0,
    peak_time: Optional[float] = None,
    max_shift_s: float = 0.85,
) -> Tuple[float, float]:
    """Snap [start_time, end_time] cleanly onto word boundaries with safe silence air."""
    orig_s = max(0.0, float(start_time))
    orig_e = float(end_time)
    if duration > 0.0:
        orig_e = min(float(duration), orig_e)
    norm_words = _normalize_timed_words(words)
    if not norm_words or orig_e <= orig_s + 0.5:
        return round(orig_s, 2), round(orig_e, 2)

    n = len(norm_words)
    w_starts = [w["start"] for w in norm_words]
    eps = 0.015

    # 1. Start snap: never cut mid-word
    snapped_s = orig_s
    pos_s = bisect.bisect_right(w_starts, orig_s) - 1
    straddle_s: Optional[int] = None
    for cand_i in range(max(0, pos_s - 2), min(n, pos_s + 2)):
        wc = norm_words[cand_i]
        if wc["start"] + eps < orig_s < wc["end"] - eps:
            straddle_s = cand_i
            break
    if straddle_s is not None:
        wi = norm_words[straddle_s]
        w_dur = max(0.02, wi["end"] - wi["start"])
        frac_passed = (orig_s - wi["start"]) / w_dur
        if is_sentence_ending_token(wi["text"]) or frac_passed >= 0.45:
            snapped_s = norm_words[straddle_s + 1]["start"] if straddle_s + 1 < n else wi["end"]
        else:
            snapped_s = wi["start"]

    first_idx: Optional[int] = None
    scan_s = max(0, bisect.bisect_right(w_starts, snapped_s) - 2)
    while scan_s < n:
        if norm_words[scan_s]["end"] > snapped_s + eps:
            first_idx = scan_s
            break
        scan_s += 1

    if first_idx is not None:
        # Single-word orphan sentence-tail drop
        if (
            first_idx > 0
            and first_idx + 1 < n
            and is_sentence_ending_token(norm_words[first_idx]["text"])
            and not is_question_ending(norm_words[first_idx]["text"])
            and not is_sentence_ending_token(norm_words[first_idx - 1]["text"])
        ):
            adv_s = norm_words[first_idx + 1]["start"]
            peak_ok = peak_time is None or adv_s <= float(peak_time)
            dur_ok = min_clip_s <= 0.0 or (orig_e - adv_s) >= float(min_clip_s)
            shift_ok = (adv_s - orig_s) <= max(1.5, float(max_shift_s))
            if peak_ok and dur_ok and shift_ok:
                first_idx += 1
                snapped_s = adv_s

        if straddle_s is None and (norm_words[first_idx]["start"] - orig_s) > float(max_shift_s):
            new_start = orig_s
        elif first_idx > 0:
            prev_end = norm_words[first_idx - 1]["end"]
            gap = norm_words[first_idx]["start"] - prev_end
            safe_lead = min(float(lead_in), max(0.0, gap - 0.01)) if gap > 0.01 else 0.0
            new_start = max(prev_end, norm_words[first_idx]["start"] - safe_lead)
        else:
            new_start = max(0.0, norm_words[0]["start"] - float(lead_in))
    else:
        new_start = orig_s

    # 2. End snap: never cut mid-word
    snapped_e = orig_e
    pos_e = bisect.bisect_right(w_starts, orig_e) - 1
    straddle_e: Optional[int] = None
    for cand_j in range(max(0, pos_e - 2), min(n, pos_e + 2)):
        wc = norm_words[cand_j]
        if wc["start"] + eps < orig_e < wc["end"] - eps:
            straddle_e = cand_j
            break
    if straddle_e is not None:
        wj = norm_words[straddle_e]
        w_dur = max(0.02, wj["end"] - wj["start"])
        frac_cov = (orig_e - wj["start"]) / w_dur
        prev_closed = straddle_e > 0 and is_sentence_ending_token(norm_words[straddle_e - 1]["text"])
        if prev_closed or frac_cov < 0.45:
            snapped_e = wj["start"]
        else:
            snapped_e = wj["end"]

    last_idx: Optional[int] = None
    scan_e = min(n - 1, max(0, bisect.bisect_left(w_starts, snapped_e) + 1))
    while scan_e >= 0:
        if norm_words[scan_e]["start"] < snapped_e - eps:
            last_idx = scan_e
            break
        scan_e -= 1

    if last_idx is not None:
        if straddle_e is None and (orig_e - norm_words[last_idx]["end"]) > float(max_shift_s):
            new_end = orig_e
        elif last_idx + 1 < n:
            next_start = norm_words[last_idx + 1]["start"]
            gap = next_start - norm_words[last_idx]["end"]
            safe_tail = min(float(tail_out), max(0.0, gap - 0.01)) if gap > 0.01 else 0.0
            new_end = min(next_start, norm_words[last_idx]["end"] + safe_tail)
        else:
            new_end = norm_words[last_idx]["end"] + float(tail_out)
    else:
        new_end = orig_e

    # 3. Clamp & invariants
    new_start = max(0.0, new_start)
    if duration > 0.0:
        new_end = min(float(duration), new_end)

    if peak_time is not None:
        pk = float(peak_time)
        if new_start > pk:
            new_start = orig_s
        if new_end < pk:
            new_end = orig_e

    orig_dur = orig_e - orig_s
    if min_clip_s > 0.0 and orig_dur >= float(min_clip_s) and (new_end - new_start) < float(min_clip_s) * 0.90:
        new_start, new_end = orig_s, orig_e
    if max_clip_s > 0.0 and orig_dur <= float(max_clip_s) and (new_end - new_start) > float(max_clip_s):
        new_start, new_end = orig_s, orig_e

    if new_end <= new_start + 0.5:
        return round(orig_s, 2), round(orig_e, 2)
    return round(new_start, 2), round(new_end, 2)


def snap_highlights_to_words(
    highlights: List[Dict],
    words: Sequence[Dict],
    *,
    duration: float = 0.0,
    lead_in: float = 0.12,
    tail_out: float = 0.25,
    min_clip_s: float = 0.0,
    max_clip_s: float = 0.0,
) -> List[Dict]:
    """Snap clip highlights (or compilation sub-segments) onto word boundaries without overlap."""
    if not highlights:
        return []
    norm_words = _normalize_timed_words(words)
    if not norm_words:
        return [dict(h) for h in highlights]

    snapped: List[Dict] = []
    for h in highlights:
        item = dict(h)
        raw_segs = item.get("segments")
        if isinstance(raw_segs, list) and len(raw_segs) >= 2:
            new_segs = []
            for seg in raw_segs:
                sc = dict(seg)
                ss, se = snap_clip_bounds_to_words(
                    float(sc["start"]),
                    float(sc["end"]),
                    norm_words,
                    duration=duration,
                    lead_in=lead_in,
                    tail_out=tail_out,
                    min_clip_s=0.0,
                    max_clip_s=0.0,
                )
                sc["start"] = ss
                sc["end"] = se
                new_segs.append(sc)
            item["segments"] = new_segs
            item["start_time"] = new_segs[0]["start"]
            item["end_time"] = new_segs[-1]["end"]
        else:
            ns, ne = snap_clip_bounds_to_words(
                float(item["start_time"]),
                float(item["end_time"]),
                norm_words,
                duration=duration,
                lead_in=lead_in,
                tail_out=tail_out,
                min_clip_s=min_clip_s,
                max_clip_s=max_clip_s,
                peak_time=float(item["peak_time"]) if item.get("peak_time") is not None else None,
            )
            item["start_time"] = ns
            item["end_time"] = ne
        if item.get("peak_time") is not None:
            pk = float(item["peak_time"])
            if pk < item["start_time"] or pk > item["end_time"]:
                item["peak_time"] = round(max(item["start_time"], min(item["end_time"], pk)), 2)
        snapped.append(item)

    # Enforce strict non-overlap across non-compilation clips sorted chronologically
    non_comp_idxs = [
        i for i, it in enumerate(snapped)
        if not (isinstance(it.get("segments"), list) and len(it["segments"]) >= 2)
    ]
    non_comp_idxs.sort(key=lambda idx: (float(snapped[idx]["start_time"]), float(snapped[idx]["end_time"])))
    for pos in range(1, len(non_comp_idxs)):
        prev = snapped[non_comp_idxs[pos - 1]]
        curr = snapped[non_comp_idxs[pos]]
        if float(curr["start_time"]) < float(prev["end_time"]):
            mid = round(0.5 * (float(prev["end_time"]) + float(curr["start_time"])), 2)
            prev_e = max(float(prev["start_time"]) + 0.5, mid)
            curr_s = min(float(curr["end_time"]) - 0.5, mid)
            if curr_s < prev_e:
                prev_e = round(min(float(prev["end_time"]), float(curr["start_time"])), 2)
                curr_s = max(prev_e, float(curr["start_time"]))
            prev["end_time"] = round(prev_e, 2)
            curr["start_time"] = round(curr_s, 2)
            for edge_it in (prev, curr):
                if edge_it.get("peak_time") is not None:
                    pk = float(edge_it["peak_time"])
                    edge_it["peak_time"] = round(
                        max(float(edge_it["start_time"]), min(float(edge_it["end_time"]), pk)), 2
                    )
    return snapped


def word_safe_pause_window(
    start_time: float,
    end_time: float,
    words: Sequence[Dict],
    *,
    offset: float = 0.0,
) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]:
    """Return clip-relative (min_start, max_start, min_end, max_end) bounds that stay outside spoken words."""
    norm_words = _normalize_timed_words(words)
    if not norm_words:
        return None, None, None, None
    n = len(norm_words)
    w_starts = [w["start"] for w in norm_words]
    eps = 0.015

    first_idx: Optional[int] = None
    scan_s = max(0, bisect.bisect_right(w_starts, start_time) - 2)
    while scan_s < n:
        if norm_words[scan_s]["end"] > start_time + eps:
            first_idx = scan_s
            break
        scan_s += 1

    last_idx: Optional[int] = None
    scan_e = min(n - 1, max(0, bisect.bisect_left(w_starts, end_time) + 1))
    while scan_e >= 0:
        if norm_words[scan_e]["start"] < end_time - eps:
            last_idx = scan_e
            break
        scan_e -= 1

    if first_idx is None or last_idx is None or last_idx < first_idx:
        return None, None, None, None

    prev_w = norm_words[first_idx - 1] if first_idx > 0 else None
    first_w = norm_words[first_idx]
    min_start = max(0.0, (prev_w["end"] if prev_w else 0.0) - float(offset))
    max_start = max(min_start, first_w["start"] - float(offset))

    last_w = norm_words[last_idx]
    next_w = norm_words[last_idx + 1] if last_idx + 1 < n else None
    min_end = max(0.0, last_w["end"] - float(offset))
    max_end = max(min_end, next_w["start"] - float(offset)) if next_w else None
    return min_start, max_start, min_end, max_end
