# -*- coding: utf-8 -*-
"""
kakiniwa_formatter.py — Kiểm định, đếm chữ thực đọc (spoken chars) và chuẩn hóa Kakiniwa / Mono.

Tuân thủ tài liệu chính thức Kakiniwa 台本記法:
  - Dòng không đọc thành tiếng: `#`, `##`, `@背景`, `@BGM`, `@BGM停止`, `@SE`, `> ト書き`, `// 伏線:`, `// 回収:`
  - Dòng đọc thành tiếng: `ナレーション: ...` và `キャラ名(表情): セリフ` (hoặc `キャラ名: セリフ`)
  - Thẻ inline bên trong thoại: `[間:0.8]`, `[SE:...]`, `[改行]`, ruby `｜漢字《かんじ》`, `《《強調》》`, `^10^`
"""
import re

from core.casting import KAKINIWA_EXPRESSIONS, norm

_SPEAKER_LINE_RE = re.compile(r"^\s*([^:：\n()（）]+?)(?:\(([^)\n]+)\)|（([^）\n]+)）)?\s*[:：]\s*(.+)$")
_INLINE_TAG_RE = re.compile(r"\[(?:間|pause|SE|改行|br|pausa)(?::[^\]]*)?\]", re.IGNORECASE)
_RUBY_PIPE_RE = re.compile(r"[｜|]([^《\n]+)《[^》\n]+》")
_RUBY_SIMPLE_RE = re.compile(r"([一-龥々ヶ]+)《[^》\n]+》")
_BOUTEN_RE = re.compile(r"《《([^》\n]+)》》")
_TATE_NUM_RE = re.compile(r"\^([0-9A-Za-z]+)\^")
_MARKDOWN_POLLUTION_RE = re.compile(r"(\*\*[^*\n]+\*\*|^-{3,}$|^```)", re.MULTILINE)
_JP_SPACE_BEFORE_NUM = re.compile(r"([ぁ-んァ-ヶ一-龥「『（])\s+(\d)")
_JP_SPACE_AFTER_NUM = re.compile(r"(\d)\s+([ぁ-んァ-ヶ一-龥」』）歳円年万円ヶ月回日])")


def clean_japanese_spacing(text: str) -> str:
    text = _JP_SPACE_BEFORE_NUM.sub(r"\1\2", text)
    text = _JP_SPACE_AFTER_NUM.sub(r"\1\2", text)
    return text


def strip_non_spoken_markup(utterance: str) -> str:
    """Lột thẻ inline và ký hiệu ruby/bàng điểm để tính đúng số chữ thực sự VOICEVOX sẽ đọc."""
    s = _INLINE_TAG_RE.sub("", utterance)
    s = _BOUTEN_RE.sub(r"\1", s)
    s = _RUBY_PIPE_RE.sub(r"\1", s)
    s = _RUBY_SIMPLE_RE.sub(r"\1", s)
    s = _TATE_NUM_RE.sub(r"\1", s)
    s = re.sub(r"\s+", "", s)
    return s


def is_kakiniwa_directive_or_meta(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    return s.startswith(("#", "@", "＠", "//", ">", "＞"))


def normalize_kakiniwa_act(text: str) -> str:
    """Chuẩn hóa nhẹ dấu câu toàn giác -> bán giác ở đầu thẻ Kakiniwa và bỏ fence thừa."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    m = re.search(r"```(?:\w+)?\s*(.*?)\s*```", text, flags=re.DOTALL)
    if m:
        text = m.group(1).strip()

    out_lines: list[str] = []
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln:
            if out_lines and out_lines[-1] != "":
                out_lines.append("")
            continue
        ln = ln.replace("“", "「").replace("”", "」").replace("\u2014", "")
        ln = clean_japanese_spacing(ln)

        if ln.startswith(("＠", "@")):
            ln = "@" + ln[1:].strip()
        elif ln.startswith(("＞", ">")):
            ln = "> " + ln[1:].strip()
        elif ln.startswith(("＃", "#")):
            hashes = len(ln) - len(ln.lstrip("＃#"))
            body = ln[hashes:].strip()
            ln = ("#" * min(2, hashes)) + " " + body
        else:
            sm = _SPEAKER_LINE_RE.match(ln)
            if sm and not ln.startswith(("//", "http", "午前", "午後")):
                spk = sm.group(1).strip()
                expr = (sm.group(2) or sm.group(3) or "").strip()
                body = sm.group(4).strip()
                if expr:
                    ln = f"{spk}({expr}): {body}"
                else:
                    ln = f"{spk}: {body}"
        out_lines.append(ln)

    return "\n".join(out_lines).strip()


def count_spoken_chars(text: str, voice_mode: str = "multi") -> int:
    """Đếm chính xác số chữ Nhật được đọc thành tiếng (loại trừ thẻ Kakiniwa & tên speaker)."""
    if voice_mode == "mono":
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not is_kakiniwa_directive_or_meta(ln)]
        return sum(len(strip_non_spoken_markup(ln)) for ln in lines)

    total = 0
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln or is_kakiniwa_directive_or_meta(ln):
            continue
        sm = _SPEAKER_LINE_RE.match(ln)
        if sm:
            total += len(strip_non_spoken_markup(sm.group(4)))
        else:
            total += len(strip_non_spoken_markup(ln))
    return total


def validate_kakiniwa_act(
    text: str,
    allowed_speakers: set[str],
    allowed_expressions: set[str] | None = None,
) -> dict:
    """Kiểm tra cú pháp Kakiniwa, khóa danh sách nhân vật (1 Narrator + <=5 VA) và thẻ rác."""
    expr_set = allowed_expressions or set(KAKINIWA_EXPRESSIONS.keys())
    norm_allowed = {norm(s): s for s in allowed_speakers}

    errors: list[str] = []
    warnings: list[str] = []
    speakers_used: set[str] = set()
    unknown_speakers: set[str] = set()
    unknown_expressions: set[str] = set()
    foreshadow_plants: list[str] = []
    foreshadow_payoffs: list[str] = []
    untagged_prose_lines: list[int] = []

    if _MARKDOWN_POLLUTION_RE.search(text):
        errors.append("Phát hiện định dạng Markdown không hợp lệ trong Kakiniwa (**bold**, ---, hoặc ```).")

    for idx, raw in enumerate(text.splitlines(), start=1):
        ln = raw.strip()
        if not ln:
            continue
        if ln.startswith("//"):
            if "伏線:" in ln or "伏線：" in ln:
                foreshadow_plants.append(ln.split(":", 1)[-1].split("：", 1)[-1].strip())
            elif "回収:" in ln or "回収：" in ln:
                foreshadow_payoffs.append(ln.split(":", 1)[-1].split("：", 1)[-1].strip())
            continue
        if ln.startswith(("#", "@", ">")):
            continue

        sm = _SPEAKER_LINE_RE.match(ln)
        if sm:
            spk = norm(sm.group(1))
            expr = (sm.group(2) or sm.group(3) or "").strip()
            if spk not in norm_allowed:
                unknown_speakers.add(sm.group(1).strip())
            else:
                speakers_used.add(norm_allowed[spk])
            if expr and expr not in expr_set:
                unknown_expressions.add(expr)
        else:
            untagged_prose_lines.append(idx)

    if unknown_speakers:
        errors.append(
            f"Xuất hiện nhân vật ngoài bảng Cast đã khóa: {sorted(unknown_speakers)}. "
            "Phải đổi về tên trong Cast hoặc chuyển sang ナレーション."
        )
    if untagged_prose_lines:
        errors.append(
            f"Có {len(untagged_prose_lines)} dòng thiếu nhãn 'ナレーション:' hoặc 'キャラ名:' (dòng {untagged_prose_lines[:5]})."
        )
    if unknown_expressions:
        warnings.append(f"Biểu cảm chưa chuẩn hóa sang MOOD_STYLES: {sorted(unknown_expressions)}")

    spoken_chars = count_spoken_chars(text, voice_mode="multi")
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "spoken_chars": spoken_chars,
        "speakers_used": sorted(speakers_used),
        "foreshadow_plants": foreshadow_plants,
        "foreshadow_payoffs": foreshadow_payoffs,
    }


def kakiniwa_to_mono_text(kakiniwa_md: str) -> str:
    """Chuyển đổi sạch bản Multi Kakiniwa sang văn xuôi Mono thuần túy."""
    out: list[str] = []
    for raw in kakiniwa_md.splitlines():
        ln = raw.strip()
        if not ln or is_kakiniwa_directive_or_meta(ln):
            continue
        sm = _SPEAKER_LINE_RE.match(ln)
        if sm:
            spk = sm.group(1).strip()
            body = _INLINE_TAG_RE.sub("", sm.group(4)).strip()
            body = _BOUTEN_RE.sub(r"\1", body)
            body = _RUBY_PIPE_RE.sub(r"\1", body)
            body = _RUBY_SIMPLE_RE.sub(r"\1", body)
            if spk == "ナレーション":
                out.append(body)
            else:
                if not (body.startswith("「") and body.endswith("」")):
                    body = f"「{body}」"
                out.append(body)
        else:
            out.append(_INLINE_TAG_RE.sub("", ln).strip())
    return "\n".join(out) + "\n"


def build_cast_manifest(cast_data: dict, title: str, episode: str = "1") -> dict:
    """Tạo *_cast.json chuẩn để nối vào VOICEVOX-studio / Kakiniwa."""
    return {
        "format": "dramagen_cast_v1",
        "title": title,
        "episode": episode,
        "voice_mode": cast_data["voice_mode"],
        "narrator": cast_data["narrator"],
        "characters": cast_data["characters"],
        "overflow_to_narrator": cast_data.get("overflow_to_narrator", []),
        "expression_to_mood": KAKINIWA_EXPRESSIONS,
    }