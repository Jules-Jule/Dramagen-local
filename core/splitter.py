# -*- coding: utf-8 -*-
"""
splitter.py — Bộ phát hiện & tách file Tổng tập (総集編 / nhiều truyện ghép chung).

Hoạt động ở 2 tầng:
  1. Heuristic deterministic (quét dấu hiệu kết thúc/tự giới thiệu mới/dòng tiêu đề mới).
  2. (Tùy chọn ở runner) Gửi chỉ danh sách ứng viên cho LLM xác nhận ranh giới thật vs hồi tưởng.
"""
import re

_SELF_INTRO_RE = re.compile(
    r"^(?:俺|私|僕)の名前は[^\n。]{1,18}[、。]|"
    r"^(?:俺|私|僕)は[^\n。]{1,12}、\d{2}歳"
)
_OUTRO_CTA_RE = re.compile(
    r"(?:チャンネル登録|高評価|ご視聴ありがとう|ご清聴ありがとう|次回のお話|人気動画\s*おすすめ動画)"
)
_TITLE_HOOK_RE = re.compile(r"^(?:【[^】]+】|[^\n]{10,80}(?:→|…|w)$)")
_OPENING_QUOTE_RE = re.compile(r"^「[^」\n]{4,}」?$")
_PURE_SECTION_MARKER_RE = re.compile(r"^(?:純愛|第[0-9０-９一二三四五六七八九十]+話)$")
_ENDING_CUE_RE = re.compile(
    r"(?:頑張るぞ|確信している|始ま(?:る|った)|生きていく|励んでいる|愛おしかった|手を合わせ)[。！!]?$"
)


def clean_raw_txt(raw_text: str) -> str:
    """Dọn BOM, chuẩn hóa xuống dòng và bỏ dòng trống thừa (giữ nguyên dấu hiệu ranh giới để quét)."""
    text = raw_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return "\n".join(lines)


def find_split_candidates(text: str, min_story_chars: int = 1800) -> list[dict]:
    """
    Trả về danh sách vị trí ứng viên tách truyện (line_index 0-based là dòng ĐẦU TIÊN của truyện mới).
    Mỗi phần tử: {"line_index": int, "reason": str, "preview": str, "confidence": float}.
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []

    cum_chars: list[int] = []
    acc = 0
    for ln in lines:
        cum_chars.append(acc)
        acc += len(ln)
    total_chars = acc

    candidates: list[dict] = []
    last_split_char = 0

    for i, ln in enumerate(lines):
        if i == 0:
            continue
        chars_since_last = cum_chars[i] - last_split_char
        if chars_since_last < min_story_chars:
            continue
        if (total_chars - cum_chars[i]) < min_story_chars * 0.6:
            continue

        # Tín hiệu 1: Dòng đánh dấu mục rõ ràng ("純愛", "第2話")
        if _PURE_SECTION_MARKER_RE.match(ln):
            candidates.append({
                "line_index": i,
                "reason": f"Section marker ('{ln}')",
                "preview": " | ".join(lines[i : min(len(lines), i + 3)])[:120],
                "confidence": 0.92,
            })
            last_split_char = cum_chars[i]
            continue

        # Tín hiệu 2: Tự giới thiệu nhân vật chính mới xuất hiện ở giữa file ("俺の名前は〜" / "私の名前は〜")
        if _SELF_INTRO_RE.match(ln):
            start_idx = i
            for back in range(1, min(20, i) + 1):
                prev_idx = i - back
                prev = lines[prev_idx]
                if (cum_chars[i] - cum_chars[prev_idx]) > 450:
                    break
                if _SELF_INTRO_RE.match(prev) or len(prev) > 200 or _ENDING_CUE_RE.search(prev):
                    break
                if _OUTRO_CTA_RE.search(prev):
                    start_idx = prev_idx + 1
                    break
                if _PURE_SECTION_MARKER_RE.match(prev):
                    start_idx = prev_idx
                    break
                if _TITLE_HOOK_RE.match(prev) and back >= 2:
                    start_idx = prev_idx
                    break
                if _OPENING_QUOTE_RE.match(prev) and back >= 2:
                    start_idx = prev_idx
            if not candidates or (start_idx - candidates[-1]["line_index"]) > 2:
                if (cum_chars[start_idx] - last_split_char) >= min_story_chars * 0.8:
                    candidates.append({
                        "line_index": start_idx,
                        "reason": f"New protagonist self-intro ('{ln[:18]}')",
                        "preview": " | ".join(lines[start_idx : min(len(lines), start_idx + 3)])[:120],
                        "confidence": 0.88,
                    })
                    last_split_char = cum_chars[start_idx]

    return candidates


def split_text_by_indices(text: str, split_start_lines: list[int]) -> list[dict]:
    """Cắt text thành danh sách story_unit dựa trên các chỉ số dòng bắt đầu mới và lọc bỏ CTA rác."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []

    starts = sorted({0, *[idx for idx in split_start_lines if 0 < idx < len(lines)]})
    units: list[dict] = []

    for part_no, s_idx in enumerate(starts, start=1):
        e_idx = starts[part_no] if part_no < len(starts) else len(lines)
        chunk_lines = [ln for ln in lines[s_idx:e_idx] if not _OUTRO_CTA_RE.search(ln)]
        chunk_text = "\n".join(chunk_lines).strip()
        if not chunk_text:
            continue
        first_line = chunk_lines[0][:50]
        units.append({
            "part_index": part_no,
            "start_line": s_idx,
            "end_line": e_idx,
            "char_count": len(chunk_text.replace("\n", "")),
            "title_hint": first_line,
            "text": chunk_text,
        })
    return units


def split_compilation_heuristic(raw_text: str, min_story_chars: int = 1800) -> list[dict]:
    """Tách nhanh bằng heuristic thuần Python (dùng ngay khi độ tin cậy >= 0.85)."""
    cleaned = clean_raw_txt(raw_text)
    cands = find_split_candidates(cleaned, min_story_chars=min_story_chars)
    high_conf = [c["line_index"] for c in cands if c["confidence"] >= 0.85]
    return split_text_by_indices(cleaned, high_conf)
