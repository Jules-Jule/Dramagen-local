# -*- coding: utf-8 -*-
"""
dramagen_cli.py — CLI chạy sinh kịch bản (Create / Expand / Direct Idea / Batch / Resume).
"""
import argparse
import datetime
from pathlib import Path

from core.casting import VOICE_MODE_MONO, VOICE_MODE_MULTI
from core.length_controller import PRESET_SAME_SCALE, PRESET_STANDARD_LONG, PRESET_SUPER_LONG
from core.llm_client import LLMClient, load_config
from core.story_pipeline import MODE_CREATE, MODE_EXPAND, StoryPipeline

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Dramagen Local CLI (Kando & Sukatto)")
    parser.add_argument("--inputs", nargs="+", help="File .txt/.srt hoặc thư mục nguồn")
    parser.add_argument("--idea", nargs="+", help="Một hoặc nhiều ý tưởng/tiêu đề ngắn trực tiếp")
    parser.add_argument("--mode", choices=[MODE_CREATE, MODE_EXPAND], default=MODE_CREATE)
    parser.add_argument("--scale", choices=[PRESET_SAME_SCALE, PRESET_STANDARD_LONG, PRESET_SUPER_LONG], default=PRESET_SAME_SCALE)
    parser.add_argument("--voice-mode", choices=[VOICE_MODE_MULTI, VOICE_MODE_MONO], default=VOICE_MODE_MULTI)
    parser.add_argument("--branches", type=int, default=1, help="Số kịch bản mới sinh ra từ mỗi input (Create mode)")
    parser.add_argument("--idea-chars", type=int, default=5500, help="Số chữ mục tiêu khi chạy Direct Idea ở mức same_scale")
    parser.add_argument("--extend-mult", type=float, default=2.0, help="Hệ số nhân độ dài khi chạy Extended/Expand")
    parser.add_argument("--narrator-gender", choices=["auto", "male", "female"], default="auto")
    parser.add_argument("--narrator-va", type=str, default="", help="Ép VA cố định cho Narrator")
    parser.add_argument("--ymm4-chars", type=str, default="", help="Đường dẫn tới ymm4-characters.json")
    parser.add_argument("--resume", type=str, help="Resume 1 thư mục run (runs/...)")
    parser.add_argument("--resume-batch", type=str, help="Resume 1 thư mục batch (batches/...)")
    parser.add_argument("--stop-on-error", action="store_true")
    args = parser.parse_args()

    cfg = load_config(ROOT)
    llm = LLMClient(cfg, ROOT / "prompts")
    pipe = StoryPipeline(ROOT, cfg, llm)

    if args.resume_batch:
        bdir = Path(args.resume_batch)
        if not bdir.is_absolute():
            bdir = ROOT / bdir
        pipe.run_batch(bdir, continue_on_error=not args.stop_on_error)
        return

    if args.resume:
        rdir = Path(args.resume)
        if not rdir.is_absolute():
            rdir = ROOT / rdir
        pipe.run_single(rdir)
        return

    if not args.inputs and not args.idea:
        parser.error("Cần truyền --inputs, --idea, --resume hoặc --resume-batch.")

    tasks = pipe.prepare_batch_tasks(
        raw_inputs=args.inputs,
        direct_ideas=args.idea,
        mode=args.mode,
        scale_preset=args.scale,
        voice_mode=args.voice_mode,
        branches=max(1, args.branches),
        idea_target_chars=args.idea_chars,
        extend_multiplier=args.extend_mult,
        narrator_gender=args.narrator_gender,
        preferred_narrator_va=args.narrator_va,
        ymm4_json_path=args.ymm4_chars or None,
    )
    if not tasks:
        raise SystemExit("Không tạo được task hợp lệ nào từ đầu vào.")

    batch_id = "batch_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_dir = ROOT / "batches" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    pipe.run_batch(batch_dir, tasks=tasks, continue_on_error=not args.stop_on_error)


if __name__ == "__main__":
    main()
