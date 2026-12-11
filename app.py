"""Conversor em lote YouTube -> MP3 (128 kbps). Corre localmente: python app.py"""
import io
import os
import shutil
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, abort, jsonify, request, send_file, send_from_directory
import yt_dlp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
BITRATE = "128"
MAX_PARALLEL = 3  # downloads em simultâneo (não subas muito: o YouTube limita)

app = Flask(__name__, static_folder="static")
jobs = {}  # job_id -> {"dir": str, "items": [ {...} ]}
lock = threading.Lock()
executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL)


def update(item, **kw):
    with lock:
        item.update(kw)


def process(job_dir, item):
    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            pct = round(d.get("downloaded_bytes", 0) * 100 / total) if total else None
            update(item, status="a descarregar", progress=pct)
        elif d["status"] == "finished":
            update(item, status="a converter", progress=100)

    opts = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(job_dir, "%(title)s [%(id)s].%(ext)s"),
        "noplaylist": True,
        "windowsfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": BITRATE},
            {"key": "FFmpegMetadata"},
        ],
    }
    try:
        update(item, status="a iniciar")
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(item["url"], download=True)
        vid = info.get("id", "")
        mp3 = next((f for f in os.listdir(job_dir) if f.endswith(f"[{vid}].mp3")), None)
        if not mp3:
            raise RuntimeError("MP3 não encontrado após conversão")
        update(item, status="concluído", title=info.get("title"), file=mp3, progress=100)
    except Exception as e:  # noqa: BLE001 - queremos mostrar qualquer erro na UI
        msg = str(e).replace("\x1b[0;31mERROR:\x1b[0m ", "").strip()
        update(item, status="erro", error=msg[:300])


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.post("/api/jobs")
def create_job():
    raw = (request.get_json(silent=True) or {}).get("urls", "")
    urls, seen = [], set()
    for line in raw.splitlines():
        u = line.strip()
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
    if not urls:
        return jsonify(error="Nenhum link indicado"), 400

    job_id = uuid.uuid4().hex[:10]
    job_dir = DOWNLOAD_DIR  # todos os MP3 ficam diretamente em downloads/
    os.makedirs(job_dir, exist_ok=True)
    items = [{"url": u, "status": "em fila", "progress": 0, "title": None, "file": None, "error": None}
             for u in urls]
    jobs[job_id] = {"dir": job_dir, "items": items}
    for it in items:
        executor.submit(process, job_dir, it)
    return jsonify(job_id=job_id)


@app.get("/api/jobs/<job_id>")
def job_status(job_id):
    job = jobs.get(job_id) or abort(404)
    with lock:
        return jsonify(items=[dict(it) for it in job["items"]])


@app.get("/api/jobs/<job_id>/file/<int:idx>")
def job_file(job_id, idx):
    job = jobs.get(job_id) or abort(404)
    if idx >= len(job["items"]) or not job["items"][idx]["file"]:
        abort(404)
    return send_from_directory(job["dir"], job["items"][idx]["file"], as_attachment=True)


@app.get("/api/jobs/<job_id>/zip")
def job_zip(job_id):
    job = jobs.get(job_id) or abort(404)
    files = [it["file"] for it in job["items"] if it["file"]]
    if not files:
        abort(404)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # MP3 já é comprimido
        for f in files:
            z.write(os.path.join(job["dir"], f), arcname=f)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"musicas-{job_id}.zip")


def any_running():
    with lock:
        return any(it["status"] not in ("concluído", "erro")
                   for job in jobs.values() for it in job["items"])


@app.get("/api/downloads")
def downloads_info():
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    mp3s = [f for _, _, fs in os.walk(DOWNLOAD_DIR) for f in fs if f.endswith(".mp3")]
    return jsonify(count=len(mp3s))


@app.delete("/api/downloads")
def delete_downloads():
    """Apaga TODO o conteúdo de downloads/ (só quando nada está a converter)."""
    if any_running():
        return jsonify(error="Ainda há conversões a decorrer"), 409
    removed = 0
    for entry in os.scandir(DOWNLOAD_DIR):
        if entry.is_dir():
            shutil.rmtree(entry.path, ignore_errors=True)  # subpastas da versão antiga
        else:
            os.remove(entry.path)
            removed += entry.name.endswith(".mp3")
    jobs.clear()
    return jsonify(ok=True, removed=removed)


if __name__ == "__main__":
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    print("Abre http://127.0.0.1:5000 no browser")
    app.run(host="127.0.0.1", port=5000, threaded=True)
