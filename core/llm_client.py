# -*- coding: utf-8 -*-
"""
llm_client.py — Giao tiếp OpenAI-compatible Local API (streaming, retry, JSON parse, think-budget guard).
"""
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


def load_config(root_dir: Path) -> dict:
    cfg_path = root_dir / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Không tìm thấy {cfg_path}. Hãy copy config.example.json thành config.json.")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def get_model_for_role(cfg: dict, role: str) -> str:
    models = cfg.get("models", {})
    if models.get(role):
        return models[role]
    fallback_order = {
        "ingest": ("brief", "plan"),
        "split": ("qa", "brief"),
        "plan": ("brief",),
        "state": ("qa", "brief"),
        "revise": ("write",),
    }
    for fb in fallback_order.get(role, ()):
        if models.get(fb):
            return models[fb]
    raise KeyError(f"Thiếu cấu hình model cho vai trò '{role}' trong config.json")


def strip_think_and_fences(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    return text


def extract_json(text: str) -> dict:
    cleaned = strip_think_and_fences(text)
    try:
        return json.loads(cleaned, strict=False)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            return json.loads(cleaned[start : end + 1], strict=False)
        raise


def render_prompt(prompts_dir: Path, filename: str, vars_map: dict) -> str:
    txt = (prompts_dir / filename).read_text(encoding="utf-8")
    for k, v in vars_map.items():
        txt = txt.replace(f"{{{{{k}}}}}", str(v))
    return txt


class LLMClient:
    def __init__(self, cfg: dict, prompts_dir: Path) -> None:
        self.cfg = cfg
        self.prompts_dir = Path(prompts_dir)

    def stream_chat(
        self,
        model: str,
        messages: list[dict],
        temp: float,
        max_tokens: int | None = None,
        presence_penalty: float | None = None,
    ) -> str:
        url = self.cfg["api_base"].rstrip("/") + "/chat/completions"
        body: dict = {
            "model": model,
            "messages": messages,
            "temperature": temp,
            "stream": True,
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if presence_penalty is not None:
            body["presence_penalty"] = presence_penalty

        payload = json.dumps(body).encode("utf-8")
        last_exc: Exception | None = None

        for net_try in range(3):
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.cfg.get('api_key', '')}",
                },
                method="POST",
            )
            chunks: list[str] = []
            tok_count = 0
            print(f"  -> Calling {model} (streaming)", end="", flush=True)
            try:
                with urllib.request.urlopen(req, timeout=self.cfg.get("timeout_sec", 300)) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        chunk = json.loads(data_str)
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        piece = delta.get("content") or ""
                        think_piece = delta.get("reasoning_content") or ""
                        if piece:
                            chunks.append(piece)
                        if piece or think_piece:
                            tok_count += 1
                            if tok_count % 30 == 0:
                                print(".", end="", flush=True)
                print(f" done ({tok_count} chunks)")
                return "".join(chunks)
            except urllib.error.URLError as exc:
                last_exc = exc
                print(f" [net retry {net_try + 1}/3]")
                time.sleep(3 * (net_try + 1))

        raise RuntimeError(f"API error calling {url}: {last_exc}") from last_exc

    def call_text(
        self,
        role: str,
        prompt: str,
        temp_key: str | None = None,
        max_tokens: int = 4096,
        presence_penalty: float | None = 0.15,
    ) -> str:
        model = get_model_for_role(self.cfg, role)
        temp = self.cfg.get("temperature", {}).get(temp_key or role, 0.5)
        raw = self.stream_chat(
            model,
            [{"role": "user", "content": prompt}],
            temp,
            max_tokens=max_tokens,
            presence_penalty=presence_penalty,
        )
        return strip_think_and_fences(raw)

    def call_json(
        self,
        role: str,
        prompt: str,
        temp_key: str | None = None,
        retries: int = 2,
        max_tokens: int = 3500,
        presence_penalty: float | None = 0.15,
    ) -> dict:
        model = get_model_for_role(self.cfg, role)
        temp = self.cfg.get("temperature", {}).get(temp_key or role, 0.35)
        messages = [{"role": "user", "content": prompt}]

        for attempt in range(retries + 1):
            raw = ""
            try:
                raw = self.stream_chat(
                    model,
                    messages,
                    temp,
                    max_tokens=max_tokens,
                    presence_penalty=presence_penalty,
                )
                return extract_json(raw)
            except (json.JSONDecodeError, KeyError, IndexError) as exc:
                print(" [JSON parse retry]")
                if attempt >= retries:
                    raise RuntimeError(f"Failed JSON parse from {role} ({model}): {exc}\nRaw:\n{raw[:500]}") from exc
                messages.append({"role": "assistant", "content": raw})
                messages.append({
                    "role": "user",
                    "content": "Your previous reply was not valid JSON or got cut off. Skip long reasoning and output ONLY valid JSON immediately.",
                })
        raise RuntimeError("Unreachable")
