# -*- coding: utf-8 -*-
"""
library_manager.py — Quản lý Kho tri thức tích lũy (7 tệp JSON), khử trùng lặp và rút mẫu LRU.
"""
import datetime
import json
import os
import re
from pathlib import Path

BUCKETS = (
    "hooks_cold_open",
    "motifs_suppression",
    "motifs_trump_cards",
    "motifs_kando_anchors",
    "motifs_collapse",
    "jp_reality_context",
    "transitions_atmosphere",
)

# Hạt giống tối thiểu ban đầu để ngày 1 chưa cần ingest vẫn có khung gợi ý sạch
DEFAULT_SEEDS: dict[str, list[dict]] = {
    "hooks_cold_open": [
        {
            "motif_key": "shock_humiliation_dismissal",
            "core_genre": "sukatto",
            "sub_niche": "workplace_b2b",
            "pattern": "Mở đầu bằng 1 câu thoại khinh miệt trực diện của kẻ nắm quyền, kèm 2-3 câu dẫn lấp lửng hậu quả.",
            "artistic_intent": "Tạo bất công tức thì (emotional debt) và giữ chân người nghe đợi màn lật kèo.",
        },
        {
            "motif_key": "quiet_loss_contrast",
            "core_genre": "kando",
            "sub_niche": "family_memory",
            "pattern": "Mở đầu từ 1 đồ vật bình dị gợi ký ức người thân, đối lập với cuộc sống cô độc hiện tại.",
            "artistic_intent": "Gieo câu hỏi cảm xúc (mystery + empathy) trước khi quay về quá khứ.",
        },
    ],
    "motifs_suppression": [
        {
            "motif_key": "credit_theft_and_demotion",
            "core_genre": "sukatto",
            "sub_niche": "office",
            "pattern": "Cấp trên cướp công / đẩy lỗi, đày nhân vật chính hoặc đồng minh giỏi ra góc khuất.",
            "artistic_intent": "Tích tụ bất công có căn cứ để chứng minh năng lực thật ở cao trào.",
        }
    ],
    "motifs_trump_cards": [
        {
            "motif_key": "contract_clause_deadman_switch",
            "core_genre": "sukatto",
            "sub_niche": "b2b",
            "pattern": "Điều khoản hợp đồng ký từ đầu (thời hạn chờ, quyền sở hữu đất, xác thực định kỳ) tự kích hoạt khi phản diện vi phạm.",
            "artistic_intent": "Lật kèo bằng luật chơi chính thống, không cần cãi vã tay đôi.",
        }
    ],
    "motifs_kando_anchors": [
        {
            "motif_key": "silent_parental_meal_or_note",
            "core_genre": "kando",
            "sub_niche": "family",
            "pattern": "Người thân ít nói thể hiện tình thương qua hành động cụ thể (bữa cơm vụng về, cuốn sổ tay, di thư).",
            "artistic_intent": "Tạo điểm neo nước mắt và chiều sâu nhân văn bên trong truyện.",
        }
    ],
    "motifs_collapse": [
        {
            "motif_key": "three_stage_villain_collapse",
            "core_genre": "sukatto",
            "sub_niche": "general",
            "pattern": "Chối tội/vu ngược -> Đe dọa côn đồ lộ bản chất -> Quỳ xin tha thứ giả tạo trước khi bị pháp lý/cấp trên xử lý.",
            "artistic_intent": "Tối đa hóa cảm giác công lý trọn vẹn cho người nghe.",
        }
    ],
    "jp_reality_context": [
        {
            "motif_key": "legal_notice_and_registry",
            "core_genre": "sukatto",
            "sub_niche": "divorce_property",
            "pattern": "Sử dụng 内容証明郵便, 登記簿上の単独名義, 有印私文書偽造 để hợp thức hóa đòn phản công.",
            "artistic_intent": "Tăng độ tin cậy thực tế theo bối cảnh pháp luật Nhật Bản.",
        }
    ],
    "transitions_atmosphere": [
        {
            "motif_key": "fade_to_black_morning_after",
            "core_genre": "naresome_kando",
            "sub_niche": "romance_adult",
            "pattern": "Xây dựng sự đồng cảm, khoảng cách gần và ánh mắt -> cắt cảnh sang ánh sáng sáng hôm sau hoặc ly cà phê.",
            "artistic_intent": "Gợi cảm xúc thân mật người lớn tinh tế mà không mô tả thô tục.",
        }
    ],
}


def _tokenize_jp_or_latin(text: str) -> set[str]:
    text = (text or "").lower()
    words = set(re.findall(r"[a-z0-9_]{2,}|[一-龥ァ-ヶー]{2,}", text))
    return words


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class LibraryManager:
    def __init__(self, library_dir: Path) -> None:
        self.library_dir = Path(library_dir)
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.ensure_initialized()

    def _bucket_path(self, bucket: str) -> Path:
        if bucket not in BUCKETS:
            raise ValueError(f"Unknown library bucket: {bucket}")
        return self.library_dir / f"{bucket}.json"

    def ensure_initialized(self) -> None:
        for b in BUCKETS:
            p = self._bucket_path(b)
            if not p.exists():
                items = []
                for idx, seed in enumerate(DEFAULT_SEEDS.get(b, []), start=1):
                    item = dict(seed)
                    item.setdefault("id", f"{b[:4]}_{idx:04d}")
                    item.setdefault("source_count", 1)
                    item.setdefault("usage_count", 0)
                    item.setdefault("last_used_at", "")
                    items.append(item)
                self._atomic_write(p, items)

    @staticmethod
    def _atomic_write(path: Path, data: object) -> None:
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def load_bucket(self, bucket: str) -> list[dict]:
        p = self._bucket_path(bucket)
        return json.loads(p.read_text(encoding="utf-8"))

    def add_entries(self, bucket: str, new_entries: list[dict], dedup_threshold: float = 0.72) -> dict:
        """Thêm entry mới có kiểm tra trùng motif_key hoặc tương đồng Jaccard."""
        items = self.load_bucket(bucket)
        added, merged = 0, 0
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")

        for entry in new_entries:
            key = (entry.get("motif_key") or "").strip()
            pattern = (entry.get("pattern") or "").strip()
            if not key or not pattern:
                continue

            new_tokens = _tokenize_jp_or_latin(key + " " + pattern)
            matched_idx = None

            for idx, existing in enumerate(items):
                if existing.get("motif_key") == key:
                    matched_idx = idx
                    break
                ex_tokens = _tokenize_jp_or_latin(
                    (existing.get("motif_key") or "") + " " + (existing.get("pattern") or "")
                )
                if _jaccard(new_tokens, ex_tokens) >= dedup_threshold:
                    matched_idx = idx
                    break

            if matched_idx is not None:
                items[matched_idx]["source_count"] = items[matched_idx].get("source_count", 1) + 1
                items[matched_idx]["updated_at"] = now_iso
                merged += 1
            else:
                rec = dict(entry)
                rec["id"] = f"{bucket[:4]}_{len(items) + 1:04d}"
                rec.setdefault("source_count", 1)
                rec.setdefault("usage_count", 0)
                rec.setdefault("last_used_at", "")
                rec["created_at"] = now_iso
                items.append(rec)
                added += 1

        self._atomic_write(self._bucket_path(bucket), items)
        return {"bucket": bucket, "added": added, "merged": merged, "total": len(items)}

    def sample_for_generation(
        self,
        core_genre: str = "sukatto",
        avoid_keys: set[str] | None = None,
        per_bucket: int = 2,
        mark_used: bool = True,
    ) -> dict[str, list[dict]]:
        """Rút mẫu theo chiến lược LRU (ưu tiên ít dùng nhất) và đa dạng ngách trong cùng lõi."""
        avoid = avoid_keys or set()
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        sampled: dict[str, list[dict]] = {}

        for b in BUCKETS:
            items = self.load_bucket(b)
            # Ưu tiên đúng core_genre (hoặc general), nhưng vẫn giữ phần còn lại nếu thiếu
            ranked = sorted(
                items,
                key=lambda x: (
                    1 if x.get("motif_key") in avoid else 0,
                    0 if x.get("core_genre") in (core_genre, "general") else 1,
                    x.get("usage_count", 0),
                    x.get("last_used_at", ""),
                ),
            )
            chosen = ranked[:per_bucket]
            if mark_used and chosen:
                chosen_ids = {c["id"] for c in chosen}
                for it in items:
                    if it["id"] in chosen_ids:
                        it["usage_count"] = it.get("usage_count", 0) + 1
                        it["last_used_at"] = now_iso
                self._atomic_write(self._bucket_path(b), items)
            sampled[b] = chosen

        return sampled