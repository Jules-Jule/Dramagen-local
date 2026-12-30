# -*- coding: utf-8 -*-
"""
casting.py — Hệ thống gán VA chuẩn VOICEVOX-studio + ymm4-characters.json cho Kando & Sukatto.

Quy tắc:
  - Kế thừa PROFILE 39 VA, AGES, MOOD_STYLES từ voice_knowledge.py và YMM4_CHAR_MAP từ voice_ymm4.py.
  - Mono mode: 1 giọng Narrator duy nhất.
  - Multi mode: 1 giọng Narrator + tối đa 5 giọng nhân vật (không trùng VA Narrator).
  - Tự loại bỏ các giọng quirky/mascot (quirk=True hoặc có flair như ずんだもん, ちび式じい)
    và giữ giọng child chỉ dành cho vai trẻ con.
"""
import json
import os
import unicodedata
from dataclasses import dataclass, field

MAX_CHARACTER_VAS = 5
AGES = ("child", "teen", "adult", "old")

VOICE_MODE_MONO = "mono"
VOICE_MODE_MULTI = "multi"


def norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").strip()


def _p(gender: str, ages: list[str], latin: str, style_ages=None, flair=None, quirk: bool = False) -> dict:
    return {
        "gender": gender,
        "ages": tuple(ages),
        "latin": latin,
        "style_ages": {norm(k): tuple(v) for k, v in (style_ages or {}).items()},
        "flair": flair or {},
        "quirk": quirk,
    }


# Đồng bộ 100% từ VOICEVOX-studio/voice_knowledge.py
_RAW_PROFILE = {
    # ---- Nữ trẻ con ----
    "ずんだもん":   _p("female", ["child"], "Zundamon", flair={"nanoda": 18}),
    "雨晴はう":     _p("female", ["child"], "Amehare Hau"),
    "春歌ナナ":     _p("female", ["child"], "Haruka Nana"),
    "猫使ビィ":     _p("female", ["child"], "Nekotsukai Bi"),
    "櫻歌ミコ":     _p("female", ["child"], "Ouka Miko",
                       style_ages={"ロリ": ["child"], "第二形態": ["adult"]}),
    # ---- Nữ trẻ ----
    "四国めたん":   _p("female", ["teen"], "Shikoku Metan"),
    "春日部つむぎ": _p("female", ["teen"], "Kasukabe Tsumugi"),
    "冥鳴ひまり":   _p("female", ["teen"], "Meimei Himari"),
    "もち子さん":   _p("female", ["teen"], "Mochiko-san"),
    "WhiteCUL":     _p("female", ["teen"], "WhiteCUL"),
    "No.7":         _p("female", ["teen"], "No.7"),
    "小夜/SAYO":    _p("female", ["teen"], "Sayo"),
    "ナースロボ＿タイプＴ": _p("female", ["teen"], "Nurse Robo Type", quirk=True),
    "中国うさぎ":   _p("female", ["teen"], "Chugoku Usagi"),
    "あいえるたん": _p("female", ["teen"], "Aieru-tan"),
    "満別花丸":     _p("female", ["teen"], "Manbetsu Hanamaru"),
    "琴詠ニア":     _p("female", ["teen"], "Kotoyomi Nia"),
    "Voidoll":      _p("female", ["teen"], "Voidoll", quirk=True),
    "ぞん子":       _p("female", ["teen"], "Zonko"),
    "ユーレイちゃん": _p("female", ["teen"], "Yurei-chan"),
    "東北ずん子":   _p("female", ["teen"], "Tohoku Zunko"),
    # ---- Nữ trưởng thành ----
    "波音リツ":     _p("female", ["adult", "old"], "Namine Ritsu"),
    "九州そら":     _p("female", ["adult"], "Kyushu Sora"),
    "後鬼":         _p("female", ["adult"], "Goki"),
    "猫使アル":     _p("female", ["adult"], "Nekotsukai Aru",
                       style_ages={"おちつき": ["adult", "old"], "うきうき": ["adult"]}),
    "東北きりたん": _p("female", ["adult"], "Tohoku Kiritan"),
    "東北イタコ":   _p("female", ["adult"], "Tohoku Itako"),
    # ---- Nữ già ----
    "中部つるぎ":   _p("female", ["old"], "Chubu Tsurugi"),
    # ---- Nam trẻ ----
    "†聖騎士 紅桜†": _p("male", ["teen", "adult"], "Paladin Benizakura"),
    # ---- Nam trưởng thành ----
    "白上虎太郎":   _p("male", ["adult"], "Shirakami Kotaro"),
    "玄野武宏":     _p("male", ["adult"], "Takehiro Kurono"),
    "剣崎雌雄":     _p("male", ["adult"], "Kenzaki Mesuo"),
    "雀松朱司":     _p("male", ["adult"], "Suzumatsu Akashi"),
    "離途":         _p("male", ["adult"], "Rito"),
    "黒沢冴白":     _p("male", ["adult"], "Kurosawa Sae shiro"),
    "麒ヶ島宗麟":   _p("male", ["adult", "old"], "Kirigashima Sorin"),
    "栗田まろん":   _p("male", ["adult", "old"], "Kurita Maron"),
    # ---- Nam già ----
    "青山龍星":     _p("male", ["old"], "Aoyama Ryusei"),
    # ---- Khác (rối nam) ----
    "ちび式じい":   _p("male", ["old"], "Chibi Shiki-jii", flair={"old_speech": 18}, quirk=True),
}

PROFILE = {norm(k): dict(v, name=k) for k, v in _RAW_PROFILE.items()}

# Đồng bộ từ VOICEVOX-studio/voice_ymm4.py + ymm4-characters.json
YMM4_CHAR_MAP = {
    norm("ずんだもん"): "ずんだもん - Zundamon",
    norm("四国めたん"): "四国めたん - Shikoku Metan",
    norm("波音リツ"): "波音リツ - Namine Ritsu",
    norm("春日部つむぎ"): "春日部つむぎ - Kasukabe Tsumugi",
    norm("雨晴はう"): "雨晴はう - Amehare Hau",
    norm("玄野武宏"): "玄野武宏 - Takehiro Kurono",
    norm("白上虎太郎"): "白上虎太郎 - Shirakami Kotaro",
    norm("青山龍星"): "青山龍星 - Aoyama Ryusei",
    norm("冥鳴ひまり"): "冥鳴ひまり - Meimei Himari",
    norm("九州そら"): "九州そら - Kyushu Sora",
    norm("もち子さん"): "もち子さん - Mochiko-san",
    norm("剣崎雌雄"): "剣崎雌雄 - Kenzaki Mesuo",
    norm("WhiteCUL"): "WhiteCUL",
    norm("後鬼"): "後鬼 - Goki",
    norm("No.7"): "No.7",
    norm("ちび式じい"): "ちび式じい - Chibi Shiki-jii",
    norm("櫻歌ミコ"): "VOICEVOX/櫻歌ミコ - Ouka Miko",
    norm("小夜/SAYO"): "Sayo",
    norm("ナースロボ＿タイプＴ"): "ナースロボータイプ - Nurse Robo Type",
    norm("†聖騎士 紅桜†"): "+聖騎士紅桜+ - Paladin Benizakura",
    norm("雀松朱司"): "雀松朱司 - Suzumatsu Akashi",
    norm("麒ヶ島宗麟"): "麒ヶ島宗麟 - Kirigashima Sorin",
    norm("春歌ナナ"): "春歌ナナ - Haruka Nana",
    norm("猫使アル"): "猫使アル - Nekotsukai Aru",
    norm("猫使ビィ"): "猫使ビィ - Nekotsukai Bi",
    norm("中国うさぎ"): "中国うさぎ - Chugoku Usagi",
    norm("栗田まろん"): "栗田まろん - Kurita Maron",
    norm("あいえるたん"): "あいえるたん - Aieru-tan",
    norm("満別花丸"): "満別花丸 - Manbetsu Hanamaru",
    norm("琴詠ニア"): "琴詠ニア - Kotoyomi Nia",
    norm("Voidoll"): "Voidoll",
    norm("ぞん子"): "ぞん子 - Zonko",
    norm("中部つるぎ"): "中部つるぎ - Chubu Tsurugi",
    norm("離途"): "離途 - Rito",
    norm("黒沢冴白"): "黒沢冴白 - Kurosawa Sae shiro",
    norm("ユーレイちゃん"): "ユーレイちゃん - Yurei-chan",
    norm("東北ずん子"): "東北ずん子 - Tohoku Zunko",
    norm("東北きりたん"): "東北きりたん - Tohoku Kiritan",
    norm("東北イタコ"): "東北イタコ - Tohoku Itako",
}

# Ánh xạ biểu cảm Kakiniwa chuẩn -> nhóm MOOD_STYLES trong voice_knowledge.py
KAKINIWA_EXPRESSIONS = {
    "通常": "normal",
    "笑顔": "joy",
    "怒り": "anger",
    "悲しみ": "sad",
    "困り": "fear",
    "恐怖": "fear",
    "ささやき": "whisper",
    "落ち着き": "calm",
    "驚き": "excited",
    "真剣": "serious",
}

# Ưu tiên Narrator & Role phù hợp cho Kando / Sukatto (tránh giọng nhân vật kỳ quặc/mascot)
NARRATOR_CANDIDATES = {
    "female": ["波音リツ", "四国めたん", "九州そら", "もち子さん", "東北イタコ", "No.7", "冥鳴ひまり"],
    "male": ["玄野武宏", "青山龍星", "黒沢冴白", "剣崎雌雄", "雀松朱司", "離途"],
}

# Giọng mang sắc thái đặc thù (mascot/fantasy/robot) chỉ bật nếu allow_mascot=True
MASCOT_OR_FANTASY_VAS = {
    norm("†聖騎士 紅桜†"),
    norm("ユーレイちゃん"),
    norm("中国うさぎ"),
    norm("猫使アル"),
    norm("ぞん子"),
    norm("あいえるたん"),
    norm("櫻歌ミコ"),
}

# Ưu tiên theo (gender, age_cat) cho nhân vật drama
DRAMA_POOL_PRIORITY = {
    ("male", "adult"): ["玄野武宏", "剣崎雌雄", "黒沢冴白", "白上虎太郎", "雀松朱司", "離途", "栗田まろん"],
    ("male", "old"): ["青山龍星", "麒ヶ島宗麟", "栗田まろん", "雀松朱司"],
    ("male", "teen"): ["白上虎太郎", "玄野武宏", "離途"],
    ("male", "child"): ["猫使ビィ", "春歌ナナ", "雨晴はう"],
    ("female", "adult"): ["波音リツ", "九州そら", "東北イタコ", "東北きりたん", "後鬼", "No.7", "四国めたん"],
    ("female", "old"): ["中部つるぎ", "波音リツ", "九州そら", "東北イタコ"],
    ("female", "teen"): ["春日部つむぎ", "四国めたん", "冥鳴ひまり", "もち子さん", "小夜/SAYO", "満別花丸", "WhiteCUL", "東北ずん子"],
    ("female", "child"): ["雨晴はう", "春歌ナナ", "猫使ビィ"],
}


def load_ymm4_char_map(path: str | None = None) -> dict[str, str]:
    out = dict(YMM4_CHAR_MAP)
    if not path or not os.path.isfile(path):
        return out
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        for ch in data.get("characters", []):
            name = (ch.get("name") or "").strip()
            disp = ((ch.get("voice") or {}).get("Display") or "").strip()
            if not name or not disp:
                continue
            jp = disp.split("/", 1)[1].strip() if "/" in disp else disp
            if jp:
                # Giữ ưu tiên tên có chứa bản chữ Nhật nếu bị trùng UUID (ví dụ 黒沢冴白)
                existing = out.get(norm(jp))
                if existing and norm(jp) in norm(existing) and norm(jp) not in norm(name):
                    continue
                out[norm(jp)] = name
    except Exception:
        pass
    return out


def is_drama_eligible(va_name: str, role_age: str = "adult", allow_quirk: bool = False, allow_mascot: bool = False) -> bool:
    prof = PROFILE.get(norm(va_name))
    if not prof:
        return False
    if not allow_quirk and (prof["quirk"] or prof["flair"]):
        return False
    if not allow_mascot and norm(va_name) in MASCOT_OR_FANTASY_VAS:
        return False
    if role_age != "child" and prof["ages"] == ("child",):
        return False
    return True


@dataclass
class CastMember:
    char_name: str
    role: str              # "narrator" | "protagonist" | "antagonist" | "ally" | "support"
    gender: str            # "male" | "female"
    age_cat: str           # "child" | "teen" | "adult" | "old"
    va_name: str
    ymm4_name: str
    default_style: str = "ノーマル"
    first_person: str = ""
    merged_aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "char_name": self.char_name,
            "role": self.role,
            "gender": self.gender,
            "age_cat": self.age_cat,
            "va_name": self.va_name,
            "ymm4_name": self.ymm4_name,
            "default_style": self.default_style,
            "first_person": self.first_person,
            "merged_aliases": self.merged_aliases,
        }


def _pick_narrator(
    gender_pref: str,
    preferred_va: str,
    char_map: dict[str, str],
    allow_quirk: bool,
    allow_mascot: bool,
) -> CastMember:
    chosen = ""
    if preferred_va and norm(preferred_va) in PROFILE:
        if is_drama_eligible(preferred_va, "adult", allow_quirk=allow_quirk, allow_mascot=allow_mascot):
            chosen = PROFILE[norm(preferred_va)]["name"]

    if not chosen:
        g = gender_pref if gender_pref in ("male", "female") else "male"
        for cand in NARRATOR_CANDIDATES[g]:
            if is_drama_eligible(cand, "adult", allow_quirk=allow_quirk, allow_mascot=allow_mascot):
                chosen = cand
                break

    if not chosen:
        chosen = "波音リツ" if gender_pref == "female" else "玄野武宏"

    prof = PROFILE[norm(chosen)]
    return CastMember(
        char_name="ナレーション",
        role="narrator",
        gender=prof["gender"],
        age_cat=prof["ages"][0],
        va_name=prof["name"],
        ymm4_name=char_map.get(norm(chosen), chosen),
        default_style="ノーマル",
    )


def _pick_va_for_character(
    gender: str,
    age_cat: str,
    used_vas: set[str],
    char_map: dict[str, str],
    allow_quirk: bool,
    allow_mascot: bool,
) -> str:
    g = gender if gender in ("male", "female") else "female"
    a = age_cat if age_cat in AGES else "adult"

    # 1. Tìm trong danh sách ưu tiên đúng (gender, age_cat) chưa dùng
    for cand in DRAMA_POOL_PRIORITY.get((g, a), []):
        if norm(cand) not in used_vas and is_drama_eligible(cand, a, allow_quirk, allow_mascot):
            return PROFILE[norm(cand)]["name"]

    # 2. Tìm trong toàn bộ PROFILE cùng giới tính, tuổi gần nhất
    ai = AGES.index(a)
    scored: list[tuple[int, int, str]] = []
    for k, prof in PROFILE.items():
        if k in used_vas or prof["gender"] != g:
            continue
        if not is_drama_eligible(prof["name"], a, allow_quirk, allow_mascot):
            continue
        dist = min(abs(AGES.index(pa) - ai) for pa in prof["ages"])
        scored.append((dist, 1 if prof["quirk"] else 0, prof["name"]))

    if scored:
        scored.sort()
        return scored[0][2]

    # 3. Nếu kịch bản có quá nhiều nhân vật cùng 1 giới (vd toàn nữ già), cho phép tái sử dụng khác narrator
    for cand in DRAMA_POOL_PRIORITY.get((g, a), []):
        if is_drama_eligible(cand, a, allow_quirk, allow_mascot):
            return PROFILE[norm(cand)]["name"]

    return "玄野武宏" if g == "male" else "四国めたん"


def assign_drama_cast(
    characters_spec: list[dict],
    voice_mode: str = VOICE_MODE_MULTI,
    narrator_gender_pref: str = "auto",
    preferred_narrator_va: str = "",
    ymm4_json_path: str | None = None,
    allow_quirk: bool = False,
    allow_mascot: bool = False,
) -> dict:
    """
    Khóa Cast cho 1 kịch bản:
      - Mono: chỉ có 1 Narrator, không chia VA nhân vật.
      - Multi: 1 Narrator + tối đa 5 nhân vật chính/phụ có VA riêng (không trùng VA Narrator).
        Nhân vật thứ 6 trở đi sẽ được gom vào danh sách `overflow_to_narrator`.
    """
    char_map = load_ymm4_char_map(ymm4_json_path)

    # Xác định giới tính narrator mặc định theo nhân vật chính nếu 'auto'
    if narrator_gender_pref not in ("male", "female"):
        protag = next((c for c in characters_spec if c.get("role") == "protagonist"), None)
        narrator_gender_pref = protag.get("gender", "male") if protag else "male"

    narrator = _pick_narrator(
        narrator_gender_pref,
        preferred_narrator_va,
        char_map,
        allow_quirk=allow_quirk,
        allow_mascot=allow_mascot,
    )

    if voice_mode == VOICE_MODE_MONO:
        return {
            "voice_mode": VOICE_MODE_MONO,
            "narrator": narrator.to_dict(),
            "characters": [],
            "overflow_to_narrator": [c.get("char_name", "") for c in characters_spec if c.get("char_name")],
            "max_character_vas": 0,
        }

    # Sắp xếp ưu tiên vai chính -> phản diện -> đồng minh -> phụ để 5 slot VA rơi vào đúng vai quan trọng nhất
    role_rank = {"protagonist": 0, "antagonist": 1, "ally": 2, "support": 3}
    ordered = sorted(
        [c for c in characters_spec if norm(c.get("char_name", "")) and norm(c.get("char_name", "")) != norm("ナレーション")],
        key=lambda c: role_rank.get(c.get("role", "support"), 3),
    )

    active_specs = ordered[:MAX_CHARACTER_VAS]
    overflow_specs = ordered[MAX_CHARACTER_VAS:]

    used_vas = {norm(narrator.va_name)}
    assigned_chars: list[CastMember] = []

    for c in active_specs:
        g = c.get("gender", "female")
        a = c.get("age_cat", "adult")
        va = _pick_va_for_character(g, a, used_vas, char_map, allow_quirk, allow_mascot)
        used_vas.add(norm(va))
        assigned_chars.append(
            CastMember(
                char_name=norm(c["char_name"]),
                role=c.get("role", "support"),
                gender=g if g in ("male", "female") else PROFILE[norm(va)]["gender"],
                age_cat=a if a in AGES else PROFILE[norm(va)]["ages"][0],
                va_name=va,
                ymm4_name=char_map.get(norm(va), va),
                default_style=c.get("default_style", "ノーマル"),
                first_person=c.get("first_person", ""),
            )
        )

    return {
        "voice_mode": VOICE_MODE_MULTI,
        "narrator": narrator.to_dict(),
        "characters": [m.to_dict() for m in assigned_chars],
        "overflow_to_narrator": [norm(c["char_name"]) for c in overflow_specs],
        "max_character_vas": MAX_CHARACTER_VAS,
    }