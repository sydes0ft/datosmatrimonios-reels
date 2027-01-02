import base64
import io
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

REEL_MODE = os.environ.get("REEL_MODE", "planner").strip() or "planner"
PAYLOAD_B64 = os.environ.get("PAYLOAD_B64", "").strip()
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
MAKE_REEL_WEBHOOK_URL = os.environ.get("MAKE_REEL_WEBHOOK_URL", "").strip()
VIDEO_URL = os.environ.get("VIDEO_URL", "").strip()
HANDLE = os.environ.get("HANDLE", "@datosmatrimonios.cl").strip() or "@datosmatrimonios.cl"

W, H = 1080, 1920
OUT_DIR = "build_reel"
META_PATH = os.path.join(OUT_DIR, "meta.json")
os.makedirs(OUT_DIR, exist_ok=True)

TERRACOTA = (200, 138, 101, 255)  # #C88A65

HTTP_HEADERS = {
    "User-Agent": "DatosMatrimonios-ReelBot/1.0 (+https://datosmatrimonios.cl)",
    "Accept": "application/json",
}


def load_font(size: int, serif: bool = False, bold: bool = True):
    if serif:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def fetch_unsplash_fallback(mode: str) -> str:
    """Respaldo directo a Unsplash si PAYLOAD_B64 no trae image_url."""
    if not UNSPLASH_ACCESS_KEY:
        return ""

    queries = {
        "planner": [
            "wedding planning notebook rings minimalist",
            "bride groom hands wedding bouquet aesthetic",
            "minimalist wedding stationery flatlay",
        ],
        "commerce": [
            "luxury wedding venue decor editorial",
            "elegant wedding reception table aesthetic",
        ],
        "blog": [
            "minimalist elegant wedding ceremony editorial",
            "romantic wedding couple portrait outdoor",
        ],
    }
    query = random.choice(queries.get(mode, queries["planner"]))

    try:
        r = requests.get(
            "https://api.unsplash.com/search/photos",
            headers={
                "Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}",
                "Accept-Version": "v1",
            },
            params={
                "query": query,
                "orientation": "portrait",
                "content_filter": "high",
                "per_page": 12,
            },
            timeout=15,
        )
        if r.ok:
            results = r.json().get("results", [])
            valid = [x["urls"]["regular"] for x in results if x.get("urls", {}).get("regular")]
            if valid:
                return random.choice(valid)
        else:
            print(f"Aviso: Unsplash fallback respondio HTTP {r.status_code}.")
    except Exception as e:
        print(f"Aviso: fallback Unsplash fallo ({e}).")
    return ""


def get_content(mode: str) -> dict:
    """Lee el contenido real enviado por Laravel en PAYLOAD_B64 (cero llamadas entrantes al hosting)."""
    fallback = {
        "mode": mode if mode in ("planner", "blog", "commerce") else "planner",
        "badge": "GUÍA DE BODA" if mode == "blog" else ("PROVEEDOR DESTACADO" if mode == "commerce" else "PLANNER DE BODAS"),
        "title": "Organiza tu matrimonio paso a paso",
        "subtitle": "Checklist, presupuesto, invitados y proveedores en un solo lugar.",
        "bullets": [
            "Controla tu presupuesto en tiempo real",
            "Organiza tu lista de invitados y mesas",
            "Arma el timeline completo del día D",
        ] if mode == "planner" else [],
        "cta": "Planner gratis →",
        "url_text": "datosmatrimonios.cl",
        "cta_url": "https://datosmatrimonios.cl/planner-landing",
        "handle": HANDLE,
        "image_url": "",
        "hashtags": "#MatrimoniosChile #BodasChile #DatosMatrimonios",
        "caption": (
            "Organiza tu matrimonio paso a paso 💍✨\n\n"
            "👉 Empieza gratis en datosmatrimonios.cl/planner-landing\n\n"
            "#MatrimoniosChile #BodasChile #DatosMatrimonios"
        ),
        "slug": f"dm-{mode}",
    }

    content = dict(fallback)
    if PAYLOAD_B64:
        try:
            raw = base64.b64decode(PAYLOAD_B64).decode("utf-8")
            data = json.loads(raw)
            if isinstance(data, dict):
                for k, v in data.items():
                    if v is not None and v != "":
                        content[k] = v
                print("Contenido real cargado desde PAYLOAD_B64.")
        except Exception as e:
            print(f"Aviso: PAYLOAD_B64 invalido ({e}), usando respaldo.")
    else:
        print("Aviso: PAYLOAD_B64 vacio, usando texto de respaldo.")

    if not content.get("image_url"):
        unsplash_url = fetch_unsplash_fallback(content.get("mode", "planner"))
        if unsplash_url:
            content["image_url"] = unsplash_url
            print("Foto vertical obtenida desde Unsplash fallback en GitHub.")
        else:
            print("Aviso: sin image_url ni UNSPLASH_ACCESS_KEY; se usara fondo oscuro editorial.")

    return content


def load_background_image(image_url: str) -> Image.Image:
    """Descarga la foto vertical (Unsplash) y la recorta a 1080x1920 sin deformar."""
    if image_url:
        for attempt in range(2):
            try:
                r = requests.get(image_url, timeout=25, headers=HTTP_HEADERS)
                if r.ok:
                    img = Image.open(io.BytesIO(r.content)).convert("RGB")
                    return ImageOps.fit(img, (W, H), method=Image.Resampling.LANCZOS)
                print(f"Aviso: image_url respondio HTTP {r.status_code} (intento {attempt + 1}).")
            except Exception as e:
                print(f"Aviso: no se pudo bajar image_url (intento {attempt + 1}): {e}")
            time.sleep(2)

    bg = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(28 - 12 * t), int(28 - 12 * t), int(34 - 14 * t)))
    return bg


def apply_editorial_gradient(bg: Image.Image, start_ratio: float = 0.38, max_alpha: int = 232) -> Image.Image:
    base = bg.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    start_y = int(H * start_ratio)
    for y in range(start_y, H):
        t = (y - start_y) / (H - start_y)
        alpha = int(max_alpha * (t ** 1.35))
        d.line([(0, y), (W, y)], fill=(12, 12, 16, alpha))
    return Image.alpha_composite(base, overlay)


def wrap_text(draw, text: str, font, max_w: int):
    words = (text or "").split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_shadowed_text(draw, xy, text: str, font, fill=(255, 255, 255, 255), offset=(3, 3)):
    x, y = xy
    draw.text((x + offset[0], y + offset[1]), text, font=font, fill=(0, 0, 0, 165))
    draw.text((x, y), text, font=font, fill=fill)


def draw_footer(draw, handle: str, cta: str, margin_x: int = 78):
    # Zona segura elevada para no chocar con controles ni descripcion inferior de Reels
    footer_y = H - 290
    f_footer = load_font(32, serif=False, bold=True)
    draw.line([(margin_x, footer_y), (W - margin_x, footer_y)], fill=(255, 255, 255, 110), width=2)
    draw_shadowed_text(draw, (margin_x, footer_y + 26), handle, f_footer, (255, 255, 255, 240), offset=(2, 2))
    cta_bbox = draw.textbbox((0, 0), cta, font=f_footer)
    cta_w = cta_bbox[2] - cta_bbox[0]
    draw_shadowed_text(draw, (W - margin_x - cta_w, footer_y + 26), cta, f_footer, (255, 255, 255, 240), offset=(2, 2))


def draw_editorial_header(draw, badge: str, cursor_y: int, margin_x: int = 78):
    line_y = cursor_y - 36
    draw.rectangle([(margin_x, line_y), (margin_x + 96, line_y + 8)], fill=TERRACOTA)

    f_badge = load_font(28, serif=False, bold=True)
    badge_text = badge.upper().strip()
    bbox = draw.textbbox((0, 0), badge_text, font=f_badge)
    bw = bbox[2] - bbox[0]
    bh = bbox[3] - bbox[1]
    pad_x, pad_y = 28, 16
    pill_h = bh + pad_y * 2
    pill_y = line_y - pill_h - 24
    draw.rounded_rectangle(
        [(margin_x, pill_y), (margin_x + bw + pad_x * 2, pill_y + pill_h)],
        radius=pill_h // 2,
        fill=TERRACOTA,
    )
    draw.text((margin_x + pad_x, pill_y + pad_y - bbox[1]), badge_text, font=f_badge, fill=(255, 255, 255, 255))


def make_slides(content: dict):
    bg = load_background_image(content.get("image_url", ""))
    handle = content.get("handle") or HANDLE
    cta = content.get("cta") or "Planner gratis →"
    badge = content.get("badge") or "GUÍA DE BODA"
    title = content.get("title", "")
    subtitle = content.get("subtitle", "")
    bullets = content.get("bullets") or []
    url_text = content.get("url_text") or "datosmatrimonios.cl"

    margin_x = 78
    max_w = W - margin_x * 2

    f_title = load_font(74, serif=True, bold=True)
    f_sub = load_font(40, serif=False, bold=False)
    f_cta_big = load_font(68, serif=True, bold=True)
    f_url = load_font(44, serif=False, bold=True)

    # --- Slide 1 (0-3s): Portada editorial ---
    s1 = apply_editorial_gradient(bg, start_ratio=0.38, max_alpha=232)
    d1 = ImageDraw.Draw(s1)
    draw_footer(d1, handle, cta, margin_x)

    y = H - 365
    title_lines = wrap_text(d1, title, f_title, max_w)[:4]
    for line in reversed(title_lines):
        y -= 92
        draw_shadowed_text(d1, (margin_x, y), line, f_title)
    draw_editorial_header(d1, badge, y, margin_x)

    p1 = os.path.join(OUT_DIR, "slide1.png")
    s1.convert("RGB").save(p1)

    # --- Slide 2 (3-9s): Detalle real del contenido ---
    s2 = apply_editorial_gradient(bg, start_ratio=0.28, max_alpha=240)
    d2 = ImageDraw.Draw(s2)
    draw_footer(d2, handle, cta, margin_x)

    y = H - 370
    detail_lines = []
    if bullets:
        for b in bullets[:3]:
            detail_lines.extend(wrap_text(d2, f"• {b}", f_sub, max_w)[:2])
            detail_lines.append("")
    elif subtitle:
        detail_lines = wrap_text(d2, subtitle, f_sub, max_w)[:5]

    for line in reversed(detail_lines):
        if line == "":
            y -= 20
            continue
        y -= 56
        draw_shadowed_text(d2, (margin_x, y), line, f_sub, (241, 245, 249, 250), offset=(2, 2))

    y -= 26
    f_mini_title = load_font(52, serif=True, bold=True)
    for line in reversed(wrap_text(d2, title, f_mini_title, max_w)[:2]):
        y -= 68
        draw_shadowed_text(d2, (margin_x, y), line, f_mini_title)
    draw_editorial_header(d2, badge, y, margin_x)

    p2 = os.path.join(OUT_DIR, "slide2.png")
    s2.convert("RGB").save(p2)

    # --- Slide 3 (9-12s): Cierre limpio con CTA y URL ---
    s3 = apply_editorial_gradient(bg, start_ratio=0.30, max_alpha=242)
    d3 = ImageDraw.Draw(s3)
    draw_footer(d3, handle, cta, margin_x)

    y = H - 410
    draw_shadowed_text(d3, (margin_x, y), url_text, f_url, (245, 208, 178, 255), offset=(2, 2))
    y -= 95
    for line in reversed(wrap_text(d3, "Guarda este Reel y planifica gratis en", f_cta_big, max_w)[:3]):
        y -= 86
        draw_shadowed_text(d3, (margin_x, y), line, f_cta_big)
    draw_editorial_header(d3, "LINK EN LA BIO", y, margin_x)

    p3 = os.path.join(OUT_DIR, "slide3.png")
    s3.convert("RGB").save(p3)

    return p1, p2, p3


def render_mp4(p1: str, p2: str, p3: str, mp4_filename: str) -> str:
    out_mp4 = os.path.join(OUT_DIR, mp4_filename)
    has_music = os.path.exists("musica.mp3")

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-t", "3", "-i", p1,
        "-loop", "1", "-t", "6", "-i", p2,
        "-loop", "1", "-t", "3", "-i", p3,
    ]
    if has_music:
        cmd += ["-i", "musica.mp3"]
    else:
        cmd += ["-f", "lavfi", "-t", "12", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    filter_complex = (
        "[0:v]scale=1080:1920,setsar=1,fade=t=out:st=2.6:d=0.4[v0];"
        "[1:v]scale=1080:1920,setsar=1,fade=t=in:st=0:d=0.4,fade=t=out:st=5.6:d=0.4[v1];"
        "[2:v]scale=1080:1920,setsar=1,fade=t=in:st=0:d=0.4[v2];"
        "[v0][v1][v2]concat=n=3:v=1:a=0,format=yuv420p[v]"
    )

    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", "3:a",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        out_mp4,
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


def cmd_render():
    content = get_content(REEL_MODE)
    mode = content.get("mode", REEL_MODE)
    slug = re.sub(r"[^a-z0-9]+", "-", str(content.get("slug") or f"dm-{mode}").lower()).strip("-") or "dm-reel"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    # Timestamp al inicio para poder ordenar/limpiar los MP4 mas antiguos de forma fiable en gh-pages
    mp4_filename = f"{stamp}-{slug}.mp4"

    print(f"Building editorial Reel for mode={mode} | title={content.get('title')}")
    p1, p2, p3 = make_slides(content)
    out_mp4 = render_mp4(p1, p2, p3, mp4_filename)
    size_kb = os.path.getsize(out_mp4) // 1024
    print(f"Rendered MP4: {out_mp4} ({size_kb} KB)")

    meta = {
        "mp4_filename": mp4_filename,
        "mode": mode,
        "slug": slug,
        "title": str(content.get("title") or "Reel — Datos Matrimonios"),
        "caption": str(content.get("caption") or content.get("title") or ""),
        "hashtags": str(content.get("hashtags") or "#MatrimoniosChile #BodasChile #DatosMatrimonios"),
        "cta_url": str(content.get("cta_url") or "https://datosmatrimonios.cl/planner-landing"),
        "image_url": str(content.get("image_url") or ""),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    with open(META_PATH, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)

    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as fh:
            fh.write(f"mp4_filename={mp4_filename}\n")


def wait_for_pages_url(url: str, max_attempts: int = 36, delay_seconds: int = 6) -> None:
    """Espera a que GitHub Pages publique el MP4 antes de enviar la URL a Make.com."""
    print(f"Esperando disponibilidad publica en GitHub Pages: {url}")
    for attempt in range(1, max_attempts + 1):
        try:
            r = requests.head(url, timeout=15, allow_redirects=True)
            if r.status_code == 405:
                r = requests.get(url, headers={"Range": "bytes=0-1023"}, timeout=15, allow_redirects=True)

            ctype = (r.headers.get("Content-Type") or "").lower()
            if r.status_code in (200, 206) and ("video" in ctype or "mp4" in ctype or "octet-stream" in ctype):
                print(f"OK en intento {attempt}: HTTP {r.status_code} | Content-Type: {ctype}")
                return
            print(f"Intento {attempt}/{max_attempts}: HTTP {r.status_code} | Content-Type: {ctype}")
        except Exception as e:
            print(f"Intento {attempt}/{max_attempts}: esperando ({e})")
        time.sleep(delay_seconds)

    raise RuntimeError(
        f"GitHub Pages no publico {url} tras {max_attempts * delay_seconds}s. "
        "Verifica Settings -> Pages (Source: Deploy from branch -> gh-pages / root) "
        "y que el repositorio sea publico en plan gratuito."
    )


def cmd_notify():
    if not VIDEO_URL:
        raise RuntimeError("Falta variable de entorno VIDEO_URL.")
    if not MAKE_REEL_WEBHOOK_URL:
        raise RuntimeError("Falta secret MAKE_REEL_WEBHOOK_URL en GitHub Actions.")
    if not os.path.exists(META_PATH):
        raise RuntimeError(f"No se encontro {META_PATH} generado en el paso render.")

    with open(META_PATH, "r", encoding="utf-8") as fh:
        meta = json.load(fh)

    wait_for_pages_url(VIDEO_URL)

    caption = str(meta.get("caption") or meta.get("title") or "").strip()
    payload = {
        "site": "datosmatrimonios.cl",
        "media_type": "reel",
        "mode": meta.get("mode", REEL_MODE),
        "title": meta.get("title", "Reel — Datos Matrimonios"),
        "caption": caption,
        "ig_caption": caption,
        "fb_caption": caption,
        "hashtags": meta.get("hashtags", ""),
        "video_url": VIDEO_URL,
        "media_url": VIDEO_URL,
        "cta_url": meta.get("cta_url", "https://datosmatrimonios.cl/planner-landing"),
        "source_type": "reel",
        "generated_at": meta.get("generated_at", datetime.now(timezone.utc).isoformat()),
    }

    r = requests.post(MAKE_REEL_WEBHOOK_URL, json=payload, timeout=30)
    if not r.ok:
        raise RuntimeError(f"Make.com respondio HTTP {r.status_code}: {r.text[:300]!r}")

    print(f"Make.com disparado correctamente (HTTP {r.status_code}) | video_url={VIDEO_URL}")


def main():
    action = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "render"
    if action == "render":
        cmd_render()
    elif action == "notify":
        cmd_notify()
    else:
        raise SystemExit(f"Accion no reconocida: {action}. Usa 'render' o 'notify'.")


if __name__ == "__main__":
    main()

