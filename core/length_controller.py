# -*- coding: utf-8 -*-
"""
length_controller.py — Tính toán sàn/trần độ dài và điều phối ngân sách chữ từng Hồi (Act).

Tham chiếu tốc độ đọc nhanh từ VOICEVOX-studio (voice_kakiniwa.py):
  chars_per_second = 6.0 (360 chữ Nhật / phút)
  => 8 phút đọc nhanh ≈ 2.880 chữ => Kẹp sàn cứng >= 3.000 chữ Nhật (chỉ tính phần thoại/dẫn được đọc).
"""
from dataclasses import dataclass, field

FAST_CPS = 6.0
MIN_FLOOR_CHARS = 3000
STANDARD_LONG_MIN = 12000
STANDARD_LONG_CAP = 35000
SUPER_LONG_MIN = 35000
SUPER_LONG_CAP = 80000
DEFAULT_TOLERANCE = 0.15

PRESET_SAME_SCALE = "same_scale"
PRESET_STANDARD_LONG = "standard_long"
PRESET_SUPER_LONG = "super_long"
VALID_PRESETS = (PRESET_SAME_SCALE, PRESET_STANDARD_LONG, PRESET_SUPER_LONG)


@dataclass
class LengthPlan:
    scale_preset: str
    source_mode: str
    source_chars: int
    target_chars: int
    min_chars: int
    max_chars: int
    total_acts: int
    target_chars_per_act: int
    estimated_minutes_fast: float
    warnings: list[str] = field(default_factory=list)


def estimate_minutes(char_count: int, cps: float = FAST_CPS) -> float:
    safe_cps = max(1.0, float(cps))
    return round(max(0, char_count) / safe_cps / 60.0, 2)


def compute_length_plan(
    source_chars: int,
    source_mode: str = "FROM_FILE",
    scale_preset: str = PRESET_SAME_SCALE,
    tolerance: float = DEFAULT_TOLERANCE,
    idea_target_chars: int = 5500,
    extend_multiplier: float = 2.0,
) -> LengthPlan:
    """
    source_mode: 'FROM_FILE' | 'DIRECT_IDEA'
    scale_preset: 'same_scale' | 'standard_long' | 'super_long'
    """
    if scale_preset not in VALID_PRESETS:
        raise ValueError(f"Unsupported scale_preset: {scale_preset}")

    tol = max(0.05, min(0.35, float(tolerance)))
    src_len = max(0, int(source_chars))
    warnings: list[str] = []

    if scale_preset == PRESET_SAME_SCALE:
        if source_mode == "DIRECT_IDEA" or src_len < 500:
            raw_target = max(MIN_FLOOR_CHARS, min(12000, int(idea_target_chars)))
            if src_len > 0 and src_len < 500:
                warnings.append(
                    f"Ý tưởng đầu vào ngắn ({src_len} ký tự): đặt mục tiêu {raw_target} chữ (>= sàn 8 phút)."
                )
        else:
            raw_target = max(MIN_FLOOR_CHARS, src_len)
            if src_len < MIN_FLOOR_CHARS:
                warnings.append(
                    f"Input ngắn hơn 8 phút ({src_len} < {MIN_FLOOR_CHARS} chữ): tự động nâng sàn lên {MIN_FLOOR_CHARS} chữ."
                )

        min_chars = max(MIN_FLOOR_CHARS, int(round(raw_target * (1.0 - tol))))
        max_chars = max(min_chars + 300, int(round(raw_target * (1.0 + tol))))
        target_chars = max(min_chars, min(max_chars, raw_target))

    elif scale_preset == PRESET_STANDARD_LONG:
        mult = max(1.3, float(extend_multiplier))
        if source_mode == "DIRECT_IDEA" or src_len < 500:
            raw_target = 18000
            warnings.append(
                "Đang chạy Mức Dài (Standard Long ~18.000 chữ) từ 1 ý tưởng ngắn: sẽ tự mở cấu trúc đa tầng."
            )
        else:
            raw_target = min(STANDARD_LONG_CAP, max(STANDARD_LONG_MIN, int(round(src_len * mult))))

        min_chars = max(STANDARD_LONG_MIN - 1500, int(round(raw_target * (1.0 - tol))))
        max_chars = min(STANDARD_LONG_CAP + 4000, int(round(raw_target * (1.0 + tol))))
        target_chars = max(min_chars, min(max_chars, raw_target))

    else:  # PRESET_SUPER_LONG
        mult = max(2.2, float(extend_multiplier))
        if source_mode == "DIRECT_IDEA" or src_len < 3000:
            raw_target = 42000
            warnings.append(
                "CẢNH BÁO: Chọn preset Siêu dài (<= 80.000 chữ) từ input/ý tưởng ngắn. "
                "Model 8B-9B chạy khoảng 2-3 giờ và dễ loãng mạch nếu ý tưởng ban đầu quá mỏng."
            )
        else:
            raw_target = min(SUPER_LONG_CAP, max(SUPER_LONG_MIN, int(round(src_len * mult))))

        min_chars = max(SUPER_LONG_MIN - 3000, int(round(raw_target * (1.0 - tol))))
        max_chars = min(SUPER_LONG_CAP, int(round(raw_target * (1.0 + tol))))
        if max_chars < min_chars:
            max_chars = SUPER_LONG_CAP
        target_chars = min(SUPER_LONG_CAP, max(min_chars, raw_target))

    # Tính số Hồi (Acts) tối ưu cho cửa sổ ngữ cảnh của model 8B-9B
    if target_chars <= 4500:
        ideal_per_act = 750
        min_acts, max_acts = 4, 7
    elif target_chars <= 35000:
        ideal_per_act = 950
        min_acts, max_acts = 5, 38
    else:
        ideal_per_act = 1200
        min_acts, max_acts = 28, 68

    total_acts = max(min_acts, min(max_acts, int(round(target_chars / ideal_per_act))))
    target_per_act = int(round(target_chars / total_acts))

    return LengthPlan(
        scale_preset=scale_preset,
        source_mode=source_mode,
        source_chars=src_len,
        target_chars=target_chars,
        min_chars=min_chars,
        max_chars=max_chars,
        total_acts=total_acts,
        target_chars_per_act=target_per_act,
        estimated_minutes_fast=estimate_minutes(target_chars, FAST_CPS),
        warnings=warnings,
    )


class ActBudgetTracker:
    """Theo dõi và tự điều phối ngân sách chữ còn lại qua từng Hồi."""

    def __init__(self, plan: LengthPlan) -> None:
        self.plan = plan
        self.written_per_act: list[int] = []

    @property
    def chars_written(self) -> int:
        return sum(self.written_per_act)

    @property
    def acts_completed(self) -> int:
        return len(self.written_per_act)

    @property
    def remaining_acts(self) -> int:
        return max(0, self.plan.total_acts - len(self.written_per_act))

    @property
    def remaining_budget(self) -> int:
        return self.plan.target_chars - self.chars_written

    def record_act(self, spoken_char_count: int) -> None:
        self.written_per_act.append(max(0, int(spoken_char_count)))

    def next_act_budget(self) -> tuple[int, int, int]:
        """Trả về (target_act, min_act, max_act) cho Hồi tiếp theo."""
        rem_acts = self.remaining_acts
        if rem_acts <= 0:
            return (0, 0, 0)

        rem_target = self.remaining_budget
        ideal = int(round(rem_target / rem_acts))

        if rem_acts == 1:
            # Hồi cuối cùng: ép về nằm gọn trong [min_chars, max_chars]
            rem_to_min = max(350, self.plan.min_chars - self.chars_written)
            rem_to_max = max(rem_to_min + 150, self.plan.max_chars - self.chars_written)
            target_act = max(rem_to_min, min(rem_to_max, ideal))
            target_act = max(400, min(1800, target_act))
            min_act = max(350, min(rem_to_min, target_act - 120))
            max_act = min(1900, max(target_act + 150, rem_to_max))
            return (target_act, min_act, max_act)

        # Các hồi giữa: kẹp an toàn để model 8B-9B không viết quá ngắn hoặc lan man
        target_act = max(550, min(1450, ideal))
        min_act = max(450, int(round(target_act * 0.78)))
        max_act = min(1650, int(round(target_act * 1.22)))
        return (target_act, min_act, max_act)

    def check_total_bounds(self) -> tuple[bool, str]:
        total = self.chars_written
        if total < self.plan.min_chars:
            return False, f"Thiếu độ dài: {total} < sàn {self.plan.min_chars} chữ."
        if total > self.plan.max_chars:
            return False, f"Vượt trần độ dài: {total} > trần {self.plan.max_chars} chữ."
        return True, f"Đạt chuẩn: {total} chữ (mục tiêu {self.plan.min_chars}~{self.plan.max_chars}, ~{estimate_minutes(total)} phút)."