import os
import re
import subprocess
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

SITE_URL = os.environ.get("SITE_URL", "https://datosmatrimonios.cl").rstrip("/")
REEL_API_TOKEN = os.environ["REEL_API_TOKEN"]
MAKE_REEL_WEBHOOK_URL = os.environ.get("MAKE_REEL_WEBHOOK_URL", "").strip()
REEL_MODE = os.environ.get("REEL_MODE", "planner").strip() or "planner"
HANDLE = os.environ.get("HANDLE", "@datosmatrimonios.cl").strip() or "@datosmatrimonios.cl"

W, H = 1080, 1920
OUT_DIR = "build_reel"
os.makedirs(OUT_DIR, exist_ok=True)


def load_font(size: int, bold: bool = True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def get_content(mode: str) -> dict:
    texts = {
        "planner": {
            "badge": "PLANIFICADOR DE BODAS",
            "title": "Organiza tu matrimonio sin estrés",
            "subtitle": "Checklist • Presupuesto • Invitados • Timeline",
            "cta": "Empieza gratis hoy",
            "url_text": "datosmatrimonios.cl",
            "caption": (
                "Organiza tu matrimonio sin estrés 💍✨\n\n"
                "Checklist • Presupuesto • Invitados • Timeline\n"
                "👉 Empieza gratis en datosmatrimonios.cl\n\n"
                "#MatrimoniosChile #BodasChile #DatosMatrimonios"
            ),
        },
        "blog": {
            "badge": "GUÍA PARA PAREJAS",
            "title": "3 errores al planificar tu boda",
            "subtitle": "Consejos reales para novios en Chile",
            "cta": "Lee la guía completa",
            "url_text": "datosmatrimonios.cl/blog",
            "caption": (
                "3 errores comunes al planificar tu boda 💒\n\n"
                "Evítalos con nuestras guías reales para parejas en Chile.\n"
                "👉 Lee más en datosmatrimonios.cl/blog\n\n"
                "#MatrimoniosChile #BodasChile #DatosMatrimonios"
            ),
        },
        "commerce": {
            "badge": "PROVEEDORES VERIFICADOS",
            "title": "Encuentra proveedores para tu boda",
            "subtitle": "Fotografía, banquetería, locales y más",
            "cta": "Explora opciones aquí",
            "url_text": "datosmatrimonios.cl",
            "caption": (
                "Encuentra los mejores proveedores para tu matrimonio en Chile 📸🥂\n\n"
                "Fotografía, banquetería, locales y más en un solo lugar.\n"
                "👉 Explora en datosmatrimonios.cl\n\n"
                "#MatrimoniosChile #BodasChile #DatosMatrimonios"
            ),
        },
    }
    return texts.get(mode, texts["planner"])


def build_background() -> Image.Image:
    # Fondo elegante en gradiente azul marino a azul profundo
    bg = Image.new("RGB", (W, H), (11, 61, 110))
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        color = (
            int(11 + (7 - 11) * t),
            int(61 + (26 - 61) * t),
            int(110 + (48 - 110) * t),
        )
        d.line([(0, y), (W, y)], fill=color)
    return bg


def apply_dark_overlay(bg: Image.Image, alpha: int = 120) -> Image.Image:
    base = bg.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (7, 26, 48, alpha))
    return Image.alpha_composite(base, overlay)


def draw_centered(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill=(255, 255, 255)):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, y), text, font=font, fill=fill)


def draw_pill(draw: ImageDraw.ImageDraw, text: str, y: int, font, bg_color, text_color=(255, 255, 255), pad_x=42, pad_y=20):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x1 = (W - tw) / 2 - pad_x
    x2 = (W + tw) / 2 + pad_x
    y1 = y
    y2 = y + th + pad_y * 2
    draw.rounded_rectangle([x1, y1, x2, y2], radius=45, fill=bg_color)
    draw.text(((W - tw) / 2, y1 + pad_y - bbox[1]), text, font=font, fill=text_color)


def wrap_text(draw, text: str, font, max_w: int):
    words = text.split()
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


def make_slides(content: dict):
    bg = build_background()

    f_badge = load_font(38, bold=True)
    f_brand = load_font(42, bold=True)
    f_hook = load_font(84, bold=True)
    f_sub = load_font(46, bold=False)
    f_cta = load_font(76, bold=True)
    f_url = load_font(56, bold=True)

    gold = (200, 138, 101, 255)
    blue_btn = (13, 110, 253, 255)

    # Slide 1: Hook (0-3s)
    s1 = apply_dark_overlay(bg, alpha=110)
    d1 = ImageDraw.Draw(s1)
    d1.rectangle([60, 120, W - 60, H - 120], outline=gold, width=4)
    draw_centered(d1, "DATOSMATRIMONIOS.CL", 180, f_brand, (226, 232, 240))
    draw_pill(d1, content["badge"], 560, f_badge, gold)
    y = 750
    for line in wrap_text(d1, content["title"], f_hook, W - 180):
        draw_centered(d1, line, y, f_hook, (255, 255, 255))
        y += 108
    draw_centered(d1, HANDLE, 1580, f_badge, (203, 213, 225))
    p1 = os.path.join(OUT_DIR, "slide1.png")
    s1.convert("RGB").save(p1)

    # Slide 2: Detalle (3-9s)
    s2 = apply_dark_overlay(bg, alpha=130)
    d2 = ImageDraw.Draw(s2)
    draw_centered(d2, "DATOSMATRIMONIOS.CL", 170, f_brand, (226, 232, 240))
    d2.rounded_rectangle([72, 420, W - 72, 1460], radius=48, fill=(10, 32, 58, 225), outline=gold, width=4)
    draw_pill(d2, content["badge"], 500, f_badge, gold)

    y = 660
    for line in wrap_text(d2, content["title"], f_hook, W - 220):
        draw_centered(d2, line, y, f_hook, (255, 255, 255))
        y += 104

    d2.line([(170, y + 60), (W - 170, y + 60)], fill=(255, 255, 255, 80), width=3)
    y += 120
    for line in wrap_text(d2, content["subtitle"], f_sub, W - 240):
        draw_centered(d2, line, y, f_sub, (226, 232, 240))
        y += 66

    draw_pill(d2, content["cta"].upper(), 1260, f_badge, blue_btn, pad_x=52, pad_y=24)
    draw_centered(d2, HANDLE, 1580, f_badge, (203, 213, 225))
    p2 = os.path.join(OUT_DIR, "slide2.png")
    s2.convert("RGB").save(p2)

    # Slide 3: CTA (9-12s)
    s3 = apply_dark_overlay(bg, alpha=150)
    d3 = ImageDraw.Draw(s3)
    d3.rectangle([60, 120, W - 60, H - 120], outline=gold, width=4)
    draw_centered(d3, "DATOSMATRIMONIOS.CL", 180, f_brand, (226, 232, 240))
    draw_centered(d3, "¿Preparando", 620, f_cta, (255, 255, 255))
    draw_centered(d3, "tu matrimonio?", 720, f_cta, (255, 255, 255))
    draw_pill(d3, "LINK EN LA BIO", 940, f_badge, blue_btn, pad_x=56, pad_y=26)
    draw_centered(d3, content["url_text"], 1140, f_url, (253, 230, 138))
    draw_centered(d3, "Guarda este Reel para tu boda", 1320, f_sub, (226, 232, 240))
    draw_centered(d3, HANDLE, 1580, f_badge, (203, 213, 225))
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


def upload_video(mp4_path: str, mode: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", f"dm-{mode}".lower()).strip("-")
    with open(mp4_path, "rb") as f:
        r = requests.post(
            f"{SITE_URL}/api/reel-upload",
            headers={"X-Reel-Token": REEL_API_TOKEN},
            data={"slug": slug},
            files={"video": ("reel.mp4", f, "video/mp4")},
            timeout=90,
        )
    r.raise_for_status()
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Upload failed: {data}")
    return data["video_url"]


def trigger_make(video_url: str, content: dict):
    if not MAKE_REEL_WEBHOOK_URL:
        print("MAKE_REEL_WEBHOOK_URL not set; skipping Make webhook.")
        print("Generated video URL:", video_url)
        return
    payload = {
        "site": "datosmatrimonios.cl",
        "media_type": "reel",
        "mode": REEL_MODE,
        "video_url": video_url,
        "caption": content["caption"],
        "title": content["title"],
    }
    r = requests.post(MAKE_REEL_WEBHOOK_URL, json=payload, timeout=30)
    r.raise_for_status()
    print("Make webhook triggered:", r.status_code)


def main():
    content = get_content(REEL_MODE)
    print(f"Building Reel for mode: {REEL_MODE}")
    p1, p2, p3 = make_slides(content)
    mp4 = render_mp4(p1, p2, p3)
    video_url = upload_video(mp4, REEL_MODE)
    print("Uploaded:", video_url)
    trigger_make(video_url, content)


if __name__ == "__main__":
    main()