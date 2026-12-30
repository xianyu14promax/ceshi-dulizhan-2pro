"""用 RunningHub AI 应用「Flux Kontext 单图模式」为商品详情页批量生成配图。

用法（在项目根目录）：
    .\.venv\Scripts\python.exe tools\runninghub_story.py            # 跑全部未完成的 job
    .\.venv\Scripts\python.exe tools\runninghub_story.py 18 19     # 只跑指定商品 id
    .\.venv\Scripts\python.exe tools\runninghub_story.py --dry-run  # 只打印将提交的任务

前提：
  - data/runninghub_config.json 里有有效 api_key，且 RunningHub 账户有 API 余额
    （余额为 0 时会报 NOT_ENOUGH_BALANCE / 812 企业版余额不足）。
  - .venv 已安装 runninghub-sdk 与 Pillow（pip install runninghub-sdk pillow）。

输出：static/images/story/p{id:02d}-scene.jpg 与 p{id:02d}-detail.jpg（1440 宽 JPEG q84）。
已存在的文件默认跳过；--force 覆盖。
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "data" / "runninghub_config.json"
UPLOAD_CACHE = ROOT / "data" / "runninghub_uploads.json"
JOBS_FILE = ROOT / "tools" / "story_jobs.json"
OUT_DIR = ROOT / "static" / "images" / "story"
IMAGES_DIR = ROOT / "static" / "images"

# Flux Kontext 单图模式（RunningHub AI 应用），节点：39=image, 52=prompt, 37=aspect_ratio
WEBAPP_ID = "1937084629516193794"
ASPECT_RATIO = "4:3"


def _load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _attr(obj, *names):
    for n in names:
        if isinstance(obj, dict) and obj.get(n) is not None:
            return obj[n]
        if hasattr(obj, n) and getattr(obj, n) is not None:
            return getattr(obj, n)
    return None


def download_compress(url: str, dst: Path, max_w: int = 1440, quality: int = 84) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = r.read()
    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = im.size
    if w > max_w:
        im = im.resize((max_w, round(h * max_w / w)), Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)


def main() -> int:
    args = [a for a in sys.argv[1:]]
    dry_run = "--dry-run" in args
    force = "--force" in args
    only = {int(a) for a in args if a.isdigit()}

    cfg = _load_json(CFG, {})
    api_key = (cfg.get("api_key") or "").strip()
    if not api_key:
        print("缺少 data/runninghub_config.json 的 api_key")
        return 2
    jobs = _load_json(JOBS_FILE, [])
    if not jobs:
        print(f"没有任务文件 {JOBS_FILE}")
        return 2
    if only:
        jobs = [j for j in jobs if int(j["id"]) in only]

    pending = []
    for job in jobs:
        for kind, prompt_key in (("scene", "scene_prompt"), ("detail", "detail_prompt")):
            dst = OUT_DIR / f"p{int(job['id']):02d}-{kind}.jpg"
            if dst.exists() and not force:
                continue
            pending.append((job, kind, prompt_key, dst))

    if dry_run:
        for job, kind, prompt_key, dst in pending:
            print(f"[dry-run] {dst.name} <- {job['ref']}\n  {job[prompt_key][:80]}...")
        print(f"共 {len(pending)} 张待生成")
        return 0

    from runninghub_sdk import RunningHubClient, modify_nodes

    uploads = _load_json(UPLOAD_CACHE, {})
    failures = []
    with RunningHubClient(api_key=api_key) as client:
        for job, kind, prompt_key, dst in pending:
            ref = str(IMAGES_DIR / job["ref"])
            reason = job.get("reason")  # 可选：画面概念补充，拼在提示词后面
            prompt = job[prompt_key] + ((" " + reason) if reason else "")
            try:
                if ref not in uploads:
                    up = client.upload_image(ref)
                    uploads[ref] = _attr(up, "fileName", "file_name")
                    _save_json(UPLOAD_CACHE, uploads)
                file_name = uploads[ref]
                modifier = (
                    modify_nodes()
                    .set("39", "image", file_name)
                    .set("52", "prompt", prompt)
                    .set("37", "aspect_ratio", ASPECT_RATIO)
                )
                task = client.run_ai_app_with_modifier(WEBAPP_ID, modifier)
                task_id = _attr(task, "task_id", "taskId")
                print(f"[submit] {dst.name} task={task_id}", flush=True)
                outputs = client.wait_for_completion(task_id)
                url = None
                for o in outputs or []:
                    url = _attr(o, "file_url", "fileUrl", "url")
                    if url:
                        break
                if not url:
                    raise RuntimeError(f"任务无输出: {outputs!r}")
                download_compress(url, dst)
                print(f"[done] {dst.name} {dst.stat().st_size // 1024}KB", flush=True)
                time.sleep(1)
            except Exception as exc:  # noqa: BLE001
                print(f"[fail] {dst.name}: {exc!r}", flush=True)
                failures.append((dst.name, repr(exc)))
    if failures:
        print("\n失败清单：")
        for name, err in failures:
            print(" -", name, err)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())