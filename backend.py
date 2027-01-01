from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
import yt_dlp
import os
import uuid
import tempfile

app = FastAPI(title="VidBibo")
from fastapi.responses import Response

@app.get("/sitemap.xml", include_in_schema=False)
def sitemap():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url>
        <loc>https://vidbibo.com/</loc>
    </url>
</urlset>"""
    return Response(content=xml, media_type="application/xml")


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return Response(
        content="User-agent: *\nAllow: /\nSitemap: https://vidbibo.com/sitemap.xml\n",
        media_type="text/plain"
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DOWNLOAD_DIR = tempfile.mkdtemp(prefix="vidbibo_")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

@app.get("/", response_class=HTMLResponse)
def home():
    html_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>VidBibo</h1><p>index.html not found in same folder.</p>"

def download_with_ytdlp(url: str, output_path: str):
    opts = {
        "outtmpl": output_path,
        "format": "best[ext=mp4]/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        },
    }
    # Extra options for YouTube
    if "youtube.com" in url or "youtu.be" in url:
        opts["extractor_args"] = {"youtube": {"player_client": ["android", "ios", "web"]}}
        opts["format"] = "best"

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        if not os.path.exists(filename):
            base = filename.rsplit(".", 1)[0]
            for ext in ["mp4", "webm", "mkv"]:
                if os.path.exists(f"{base}.{ext}"):
                    filename = f"{base}.{ext}"
                    break
        return filename, info

@app.post("/download")
async def download_video(data: dict):
    url = data.get("url", "").strip()
    if not url:
        raise HTTPException(400, "URL required")

    platforms = ["instagram.com", "tiktok.com", "facebook.com", "fb.watch", "youtube.com", "youtu.be"]
    if not any(p in url.lower() for p in platforms):
        raise HTTPException(400, "Supported: Instagram, TikTok, Facebook, YouTube Shorts")

    file_id = uuid.uuid4().hex[:8]
    output_template = os.path.join(DOWNLOAD_DIR, f"{file_id}.%(ext)s")

    try:
        filename, info = download_with_ytdlp(url, output_template)
        if not os.path.exists(filename):
            raise Exception("Download completed but file not found")

        title = (info.get("title") or "video")[:60]
        ext = filename.split(".")[-1]
        safe_name = f"{title}.{ext}".replace("/", "_").replace("\\", "_")

        return FileResponse(filename, filename=safe_name, media_type="application/octet-stream")

    except Exception as e:
        msg = str(e)
        if "Sign in to confirm" in msg or "bot" in msg.lower():
            detail = "YouTube blocked this request (bot protection). Try another video or Instagram/TikTok."
        elif "Private" in msg or "login" in msg.lower():
            detail = "Private content or login required."
        elif "unavailable" in msg.lower() or "not found" in msg.lower():
            detail = "Video not found or unavailable."
        else:
            detail = f"Failed: {msg[:180]}"
        raise HTTPException(400, detail)

@app.get("/health")
def health():
    return {"status": "ok", "platforms": ["Instagram", "TikTok", "Facebook", "YouTube Shorts"]}

if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*50)
    print("VidBibo is ready!")
    print("Open in browser: http://127.0.0.1:8000")
    print("="*50 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)
