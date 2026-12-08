#!/usr/bin/env python3
"""
학습된 한국어 로토무 GPT-SoVITS v2 서버 실행 및 가중치 로드 헬퍼.
1) GPT-SoVITS의 api_v2.py를 실행 (이미 떠 있으면 재사용)
2) /set_gpt_weights, /set_sovits_weights로 한국어 로토무 모델 적용
3) /tts로 한국어 테스트 음성을 합성해 gpt-sovits/test_rotom_out.wav 저장
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def http_get(url: str, timeout: float = 10.0) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def http_post_json(url: str, payload: dict, timeout: float = 30.0) -> tuple[int, bytes]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def is_server_up(base_url: str) -> bool:
    try:
        http_get(f"{base_url}/", timeout=2.0)
        return True
    except urllib.error.HTTPError:
        # 404/405 still means uvicorn/FastAPI is listening
        return True
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="한국어 로토무 GPT-SoVITS v2 API 런처")
    parser.add_argument("--config", default="gpt-sovits/rotom_tts_config.json", help="설정 JSON 파일 경로")
    parser.add_argument("--skip-spawn", action="store_true", help="이미 실행 중인 api_v2.py에 가중치만 적용")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        print(f"[오류] 설정 파일이 없습니다: {cfg_path}")
        print("gpt-sovits/rotom_tts_config.example.json을 복사해 경로를 채운 뒤 다시 실행해 주세요.")
        return 1

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    host = cfg.get("host", "127.0.0.1")
    port = int(cfg.get("port", 9880))
    base_url = f"http://{host}:{port}"

    proc: subprocess.Popen | None = None
    if not args.skip_spawn and not is_server_up(base_url):
        sovits_dir = Path(cfg["gpt_sovits_dir"]).expanduser().resolve()
        api_script = sovits_dir / "api_v2.py"
        if not api_script.exists():
            print(f"[오류] api_v2.py를 찾지 못했습니다: {api_script}")
            return 1

        py_bin = cfg.get("python_bin", sys.executable)
        cmd = [py_bin, str(api_script), "-a", host, "-p", str(port)]
        print(f"[실행] {' '.join(cmd)}")
        proc = subprocess.Popen(cmd, cwd=str(sovits_dir))

        print("GPT-SoVITS 서버가 준비되길 기다리는 중...")
        for _ in range(60):
            if proc.poll() is not None:
                print("[오류] api_v2.py가 중간에 종료되었습니다.")
                return 1
            if is_server_up(base_url):
                break
            time.sleep(1.0)
        else:
            print("[오류] 60초 안에 서버가 응답하지 않았습니다.")
            proc.terminate()
            return 1

    # Load trained Korean Rotom GPT & SoVITS checkpoints
    if cfg.get("gpt_weights"):
        q = urllib.parse.urlencode({"weights_path": cfg["gpt_weights"]})
        status, _ = http_get(f"{base_url}/set_gpt_weights?{q}", timeout=30.0)
        print(f"[완료] GPT 가중치 로드 ({status}): {cfg['gpt_weights']}")

    if cfg.get("sovits_weights"):
        q = urllib.parse.urlencode({"weights_path": cfg["sovits_weights"]})
        status, _ = http_get(f"{base_url}/set_sovits_weights?{q}", timeout=30.0)
        print(f"[완료] SoVITS 가중치 로드 ({status}): {cfg['sovits_weights']}")

    # Smoke-test Korean Rotom synthesis
    test_payload = {
        "text": "안녕하다로토! 한국어 로토무 음성 합성이 정상 작동 중이다로토!",
        "text_lang": cfg.get("text_lang", "ko"),
        "ref_audio_path": cfg["ref_audio_path"],
        "prompt_lang": cfg.get("prompt_lang", "ko"),
        "prompt_text": cfg.get("prompt_text", ""),
        "text_split_method": "cut5",
        "media_type": "wav",
        "streaming_mode": False,
        "speed_factor": float(cfg.get("speed_factor", 1.08)),
    }
    print("[테스트] 한국어 로토무 테스트 음성 합성 중...")
    status, wav_bytes = http_post_json(f"{base_url}/tts", test_payload, timeout=45.0)
    out_wav = Path("gpt-sovits/test_rotom_out.wav")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    out_wav.write_bytes(wav_bytes)
    print(f"[성공] 테스트 WAV 저장 완료 ({status}, {len(wav_bytes) / 1024:.1f} KB) → {out_wav}")
    print(f"\nROTOM SYSTEM 'GPT-SoVITS 설정'에 아래 주소를 입력해 연결하세요:\n  {base_url}\n")

    if proc is not None:
        print("서버를 유지합니다. 종료하려면 Ctrl+C를 누르세요.")
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
