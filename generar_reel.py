import io
import os
import re
import subprocess
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

SITE_URL = os.environ.get("SITE_URL", "https://datosmatrimonios.cl").rstrip("/")
REEL_API_TOKEN = os.environ["REEL_API_TOKEN"]
REEL_MODE = os.environ.get("REEL_MODE", "planner").strip() or "planner"
HANDLE = os.environ.get("HANDLE", "@datosmatrimonios.cl").strip() or "@datosmatrimonios.cl"

W, H = 1080, 1920
OUT_DIR = "build_reel"
os.makedirs(OUT_DIR, exist_ok=True)

TERRACOTA = (200, 138, 101, 255)  # #C88A65

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "X-Reel-Token": REEL_API_TOKEN,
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


def fetch_content_from_site(mode: str) -> dict:
    """Obtiene contenido real (blog, commerce o planner) + imagen limpia desde Laravel."""
    fallback = {
        "mode": mode,
        "badge": "GUÍA DE BODA" if mode == "blog" else ("PROVEEDORES" if mode == "commerce" else "PLANNER DE BODAS"),
        "title": "Organiza tu matrimonio paso a paso",
        "subtitle": "Checklist, presupuesto, invitados y proveedores en un solo lugar.",
        "bullets": [],
        "cta": "Planner gratis →",
        "url_text": "datosmatrimonios.cl",
        "handle": HANDLE,
        "image_url": "",
        "caption": (
            "Organiza tu matrimonio paso a paso 💍✨\n\n"
            "👉 Empieza gratis en datosmatrimonios.cl\n\n"
            "#MatrimoniosChile #BodasChile #DatosMatrimonios"
        ),
    }

    try:
        r = requests.get(
            f"{SITE_URL}/api/reel-content",
            params={"mode": mode},
            headers=DEFAULT_HEADERS,
            timeout=25,
        )
        if r.ok:
            try:
                data = r.json()
                if isinstance(data, dict) and data.get("title"):
                    return {**fallback, **data}
            except ValueError:
                print(
                    f"Aviso: /api/reel-content no devolvió JSON (HTTP {r.status_code}). "
                    f"Inicio respuesta: {r.text[:250]!r}"
                )
        else:
            print(
                f"Aviso: /api/reel-content respondió HTTP {r.status_code}. "
                f"Inicio respuesta: {r.text[:250]!r}"
            )
    except Exception as e:
        print(f"Aviso: no se pudo consultar /api/reel-content ({e}), usando respaldo.")

    return fallback


def load_background_image(image_url: str) -> Image.Image:
    """Descarga la foto de fondo real y la recorta a 1080x1920 sin deformar."""
    if image_url:
        try:
            r = requests.get(
                image_url,
                timeout=25,
                headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]},
            )
            if r.ok:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                return ImageOps.fit(img, (W, H), method=Image.Resampling.LANCZOS)
        except Exception as e:
            print(f"Aviso: no se pudo bajar image_url ({e}).")

    # Respaldo minimalista si falla la descarga de foto
    bg = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(28 - 12 * t), int(28 - 12 * t), int(34 - 14 * t)))
    return bg


def apply_editorial_gradient(bg: Image.Image, start_ratio: float = 0.40, max_alpha: int = 230) -> Image.Image:
    """Mismo degradado inferior de los posts: nítido arriba, oscuro suave abajo."""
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
    footer_y = H - 180  # zona segura de Instagram Reels
    f_footer = load_font(32, serif=False, bold=True)
    draw.line([(margin_x, footer_y), (W - margin_x, footer_y)], fill=(255, 255, 255, 110), width=2)
    draw_shadowed_text(draw, (margin_x, footer_y + 26), handle, f_footer, (255, 255, 255, 240), offset=(2, 2))
    cta_bbox = draw.textbbox((0, 0), cta, font=f_footer)
    cta_w = cta_bbox[2] - cta_bbox[0]
    draw_shadowed_text(draw, (W - margin_x - cta_w, footer_y + 26), cta, f_footer, (255, 255, 255, 240), offset=(2, 2))


def draw_editorial_header(draw, badge: str, cursor_y: int, margin_x: int = 78):
    """Dibuja la pastilla terracota y la línea acento corta arriba del bloque de texto."""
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
    s1 = apply_editorial_gradient(bg, start_ratio=0.40, max_alpha=230)
    d1 = ImageDraw.Draw(s1)
    draw_footer(d1, handle, cta, margin_x)

    y = H - 255
    title_lines = wrap_text(d1, title, f_title, max_w)[:4]
    for line in reversed(title_lines):
        y -= 92
        draw_shadowed_text(d1, (margin_x, y), line, f_title)
    draw_editorial_header(d1, badge, y, margin_x)

    p1 = os.path.join(OUT_DIR, "slide1.png")
    s1.convert("RGB").save(p1)

    # --- Slide 2 (3-9s): Detalle real del contenido ---
    s2 = apply_editorial_gradient(bg, start_ratio=0.30, max_alpha=240)
    d2 = ImageDraw.Draw(s2)
    draw_footer(d2, handle, cta, margin_x)

    y = H - 260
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
    s3 = apply_editorial_gradient(bg, start_ratio=0.32, max_alpha=242)
    d3 = ImageDraw.Draw(s3)
    draw_footer(d3, handle, cta, margin_x)

    y = H - 300
    draw_shadowed_text(d3, (margin_x, y), url_text, f_url, (245, 208, 178, 255), offset=(2, 2))
    y -= 95
    for line in reversed(wrap_text(d3, "Guarda este Reel y planifica gratis en", f_cta_big, max_w)[:3]):
        y -= 86
        draw_shadowed_text(d3, (margin_x, y), line, f_cta_big)
    draw_editorial_header(d3, "LINK EN LA BIO", y, margin_x)

    p3 = os.path.join(OUT_DIR, "slide3.png")
    s3.convert("RGB").save(p3)

    return p1, p2, p3


def render_mp4(p1: str, p2: str, p3: str) -> str:
    out_mp4 = os.path.join(OUT_DIR, "reel.mp4")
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


def upload_video(mp4_path: str, content: dict) -> str:
    mode = content.get("mode", REEL_MODE)
    slug = re.sub(r"[^a-z0-9]+", "-", f"dm-{mode}".lower()).strip("-")

    with open(mp4_path, "rb") as f:
        r = requests.post(
            f"{SITE_URL}/api/reel-upload",
            headers=DEFAULT_HEADERS,
            data={
                "slug": slug,
                "mode": mode,
                "title": content.get("title", "Reel — Datos Matrimonios"),
                "caption": content.get("caption", ""),
            },
            files={"video": ("reel.mp4", f, "video/mp4")},
            timeout=90,
        )

    if not r.ok:
        raise RuntimeError(
            f"POST /api/reel-upload falló (HTTP {r.status_code}). "
            f"Respuesta: {r.text[:400]!r}"
        )

    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(
            f"POST /api/reel-upload no devolvió JSON válido (HTTP {r.status_code}). "
            f"Respuesta: {r.text[:400]!r}"
        )

    if not data.get("ok"):
        raise RuntimeError(f"Upload failed: {data}")

    if data.get("scheduled_at"):
        print("Programado en cola para:", data["scheduled_at"])

    return data["video_url"]


def main():
    content = fetch_content_from_site(REEL_MODE)
    print(f"Building editorial Reel for mode={content.get('mode')} | title={content.get('title')}")
    p1, p2, p3 = make_slides(content)
    mp4 = render_mp4(p1, p2, p3)
    video_url = upload_video(mp4, content)
    print("Queued in Laravel:", video_url)


if __name__ == "__main__":
    main()
