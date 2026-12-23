"""Kart çizimi: post.json -> 1080x1350 PNG kartlar (Instagram kaydırmalı, 4:5).

Kart türleri: kapak, hata, hareket, foto, sema, anatomi, sayi, madde, kapanis (alanlar ORNEK ve metin.py SEMA'da).
Metin sığmazsa önce küçülür; en küçük boyda da sığmazsa SigmadiHatasi verir (taşmış kart asla çıkmaz).
"""
from __future__ import annotations

import base64
import io
import re
from functools import lru_cache
from html import escape
from pathlib import Path

import numpy as np
import resvg_py
import yaml
from PIL import Image, ImageFilter, ImageFont

KOK = Path(__file__).resolve().parent
W, H, KENAR = 1080, 1350, 72
ACC, SKY, TXT, SUB, ACIK, KART = "#F97316", "#38BDF8", "#F8FAFC", "#94A3B8", "#CBD5E1", "#0F1A2C"
FONT = {"black": ("Inter-Black.otf", 900), "bold": ("Inter-Bold.otf", 700), "normal": ("Inter-Regular.otf", 400)}
GORSELLER = yaml.safe_load((KOK / "gorseller" / "gorseller.yaml").read_text(encoding="utf-8"))


RENK = {"turuncu": ACC, "mavi": SKY, "yesil": "#34D399", "sari": "#FACC15", "kirmizi": "#F87171"}
OLCEK = {"buyuk": 1.18, "normal": 1.0, "kucuk": 0.86}
STIL = {"olcek": 1.0, "kalin": False}                      # o an çizilen kartın yazı ayarı (kart_svg kurar)


class SigmadiHatasi(ValueError):
    pass


# ---------------------------------------------------------------- yazı
@lru_cache(None)
def _font(agir: str, boy: int):
    return ImageFont.truetype(str(KOK / "fontlar" / FONT[agir][0]), boy)


def genislik(s: str, boy: int, agir: str) -> float:
    return _font(agir, boy).getlength(s)


def buyuk(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def satirla(metin: str, boy: int, agir: str, en: float) -> list[str]:
    out = []
    for p in metin.split("\n"):
        satir = ""
        for k in p.split():
            dene = f"{satir} {k}".strip()
            if satir and genislik(dene, boy, agir) > en:
                out.append(satir)
                satir = k
            else:
                satir = dene
        out.append(satir)
    return out


def yaz(x, y, s, boy, renk=TXT, agir="bold", hiza="start", aralik=0) -> str:
    ls = f' letter-spacing="{aralik}"' if aralik else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="Inter" font-weight="{FONT[agir][1]}" font-size="{boy}" '
            f'fill="{renk}" text-anchor="{hiza}"{ls}>{escape(s)}</text>')


def blok(x, y, en, yuk, metin, boy, enaz, renk=TXT, agir="normal", ara=1.32, hiza="start") -> tuple[str, float]:
    """Metni (en x yuk) kutusuna sığdırır. y = kutunun üstü. Döner: svg, kullanılan yükseklik."""
    if STIL["kalin"] and agir == "normal":
        agir = "bold"
    for b in range(round(boy * STIL["olcek"]), int(enaz * min(STIL["olcek"], 1)) - 1, -2):
        s = satirla(metin, b, agir, en)
        for dar in range(1, 8):                            # son satırda tek kelime kalmasın
            if len(s) < 2 or " " in s[-1]:
                break
            dene = satirla(metin, b, agir, en * (1 - dar * 0.05))
            if len(dene) > len(s):
                break
            s = dene
        if len(s) * b * ara <= yuk and all(genislik(q, b, agir) <= en for q in s):
            return "".join(yaz(x, y + b * 0.95 + i * b * ara, q, b, renk, agir, hiza) for i, q in enumerate(s)), len(s) * b * ara
    raise SigmadiHatasi(f"Metin sığmadı: {metin[:60]!r}")


# ---------------------------------------------------------------- parçalar
def ikon(ad, x, y, b, renk, k=2.2) -> str:
    ham = re.sub(r"<!--.*?-->", "", (KOK / "ikonlar" / f"{ad}.svg").read_text(encoding="utf-8"), flags=re.S)
    ic = re.search(r"<svg[^>]*>(.*)</svg>", ham, re.S).group(1)
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({b / 24:.4f})" fill="none" stroke="{renk}" stroke-width="{k}" '
            f'stroke-linecap="round" stroke-linejoin="round">{ic}</g>')


def foto(ad, x, y, w, h, rx=0, alt=0.0) -> str:
    """Adamın bütünü kutuya sığar; fotoğrafın yetmediği yan boşluk kenar rengi uzatılarak dolar. alt: altta boş kalacak pay."""
    im = Image.open(KOK / "gorseller" / f"{ad}.jpg").convert("RGB")
    a, b, c, d = (v * s for v, s in zip(GORSELLER[ad]["kadraj"], im.size * 2))
    d += (d - b) * alt
    en, boy = max(c - a, (d - b) * w / h), max(d - b, (c - a) * h / w)
    a, b = int((a + c - en) / 2), int((b + d - boy) / 2)
    en, boy = int(en), int(boy)
    p = [max(0, -b), max(0, b + boy - im.height), max(0, -a), max(0, a + en - im.width)]
    v = np.pad(np.asarray(im, float), ((p[0], p[1]), (p[2], p[3]), (0, 0)), mode="edge")
    k0, _, k2, _ = (int(q * im.width) for q in GORSELLER[ad]["kadraj"])
    for bosluk, sag, pay in ((p[2], False, k0), (p[3], True, im.width - k2)):   # ek yeri belli olmasın: kenar rengi yumuşatılıp fotoğrafa karıştırılır
        if not bosluk:
            continue
        s = v[:, ::-1] if sag else v
        renk = np.asarray(Image.fromarray(s[:, bosluk + 2:bosluk + 14].mean(1)[:, None].repeat(8, 1).clip(0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(30)), float)[:, :1]
        g = max(4, min(120, pay))
        s[:, :bosluk] = renk
        o = np.linspace(0, 1, g)[None, :, None]
        s[:, bosluk:bosluk + g] = renk * (1 - o) + s[:, bosluk:bosluk + g] * o
    v = v.clip(0, 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(v[b + p[0]:b + p[0] + boy, a + p[2]:a + p[2] + en]).save(buf, "JPEG", quality=95)
    kod = f"f{int(x)}_{int(y)}"
    return (f'<clipPath id="{kod}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/></clipPath><image x="{x}" y="{y}" width="{w}" height="{h}" '
            f'preserveAspectRatio="none" clip-path="url(#{kod})" href="data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"/>')


def cizim(ad, x, y, w, h, rx=0, tam_en=False, etiketli=True) -> str:
    """Detaylı çizim (jpg): kutuyu doldurur, gorseller.yaml'daki kadraj (sol, üst, sağ, alt; 0-1) içinden kırpılır, kas etiketi eklenir."""
    g = GORSELLER[ad]
    if g.get("foto"):
        return foto(ad, x, y, w, h, rx, 0.1 if tam_en else 0)
    im = Image.open(KOK / "gorseller" / f"{ad}.jpg").convert("RGB")
    a, b, c, d = (v * s for v, s in zip(g.get("kadraj", [0, 0, 1, 1]), im.size * 2))
    if tam_en:                                             # kapak: çizimin bütün eni, kadrajın üstünden başlayarak
        a, c = 0, im.width; d = b + im.width * h / w
    elif (c - a) / (d - b) > w / h:                          # kadraj kutudan genişse yükseklik, darsa genişlik büyür
        o = (c - a) * h / w; m = (b + d) / 2; b, d = m - o / 2, m + o / 2
    else:
        o = (d - b) * w / h; m = (a + c) / 2; a, c = m - o / 2, m + o / 2
    tuval = Image.new("RGB", (int(c - a), int(d - b)), im.getpixel((4, 4)))   # taşan kenar çizimin kendi zemin rengi
    tuval.paste(im, (int(-a), int(-b)))
    buf = io.BytesIO()
    tuval.save(buf, "JPEG", quality=95)
    kod = f"k{int(x)}_{int(y)}"
    out = (f'<clipPath id="{kod}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/></clipPath><image x="{x}" y="{y}" width="{w}" height="{h}" '
           f'preserveAspectRatio="none" clip-path="url(#{kod})" href="data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"/>')
    e = g.get("etiket") if etiketli else None
    if e:                                                  # {yazi, nokta: [x, y], yer: [x, y]} çizimin tamamına göre 0-1
        nx, ny = x + (e["nokta"][0] * im.width - a) / (c - a) * w, y + (e["nokta"][1] * im.height - b) / (d - b) * h
        ex, ey = x + (e["yer"][0] * im.width - a) / (c - a) * w, y + (e["yer"][1] * im.height - b) / (d - b) * h
        en = genislik(e["yazi"], 28, "bold") + 36
        ex = min(max(ex, x + en / 2 + 10), x + w - en / 2 - 10)
        out += (f'<line x1="{ex:.0f}" y1="{ey:.0f}" x2="{nx:.0f}" y2="{ny:.0f}" stroke="{TXT}" stroke-width="4"/><circle cx="{nx:.0f}" cy="{ny:.0f}" r="8" fill="{TXT}"/>'
                f'<rect x="{ex - en / 2:.0f}" y="{ey - 25:.0f}" width="{en:.0f}" height="50" rx="12" fill="{TXT}"/>' + yaz(ex, ey + 10, e["yazi"], 28, "#0B1220", "bold", "middle"))
    return out


def detayli(ad) -> bool:
    if ad not in GORSELLER:
        raise KeyError(f"Görsel listede yok: {ad}")
    return (KOK / "gorseller" / f"{ad}.jpg").exists()


def resim(ad, x, y, w, h) -> str:
    """Görseli kutuya oranını bozmadan ortalar."""
    if detayli(ad):
        return cizim(ad, x, y, w, h, 28)
    p = KOK / "gorseller" / f"{ad}.png"
    iw, ih = Image.open(p).size
    o = min(w / iw, h / ih)
    gw, gh = iw * o, ih * o
    veri = base64.b64encode(p.read_bytes()).decode()
    return (f'<image x="{x + (w - gw) / 2:.1f}" y="{y + (h - gh) / 2:.1f}" width="{gw:.1f}" height="{gh:.1f}" '
            f'href="data:image/png;base64,{veri}"/>')


def kutu(x, y, w, h, kenar="#1E293B", dolgu=KART, rx=28, kalin=3) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{dolgu}" stroke="{kenar}" stroke-width="{kalin}"/>'


def hap(cx, y, s, ik, dolu=True, boy=34) -> str:
    while genislik(s, boy, "bold") > W - 2 * KENAR - 130:
        boy -= 2
        if boy < 24:
            raise SigmadiHatasi(f"Düğme yazısı uzun: {s!r}")
    w = genislik(s, boy, "bold") + 130
    x, h = cx - w / 2, 80
    yr = "#0B1220" if dolu else TXT
    return (f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="40" fill="{ACC if dolu else KART}" '
            f'stroke="{ACC if dolu else "#475569"}" stroke-width="3"/>'
            + ikon(ik, x + 34, y + 21, 38, yr) + yaz(x + 88, y + 40 + boy * 0.36, s, boy, yr))


def inis_oku(x, y, hizli: bool) -> str:
    """hizli: üst üste üç ok (bırakma); değilse tek uzun ok (kontrollü iniş)."""
    r = ACC if hizli else SKY
    yol = ("".join(f"M{x} {y + i * 62} m-24 0 l24 26 l24 -26 " for i in range(4)) if hizli
           else f"M{x} {y} v210 m-22 -24 l22 24 l22 -24")
    return f'<path d="{yol}" fill="none" stroke="{r}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'


def iskelet(no, toplam, etiket, *ic) -> str:
    alt = "" if no == toplam else (yaz(W - 118, H - 54, "KAYDIR", 26, ACC, "bold", "end", 2)
                                   + ikon("arrow-right", W - 106, H - 80, 36, ACC, 2.6))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0B1220"/><stop offset="1" stop-color="#131F33"/></linearGradient>
<radialGradient id="isik" cx="0.85" cy="0.1" r="0.9"><stop offset="0" stop-color="{ACC}" stop-opacity="0.12"/><stop offset="1" stop-color="{ACC}" stop-opacity="0"/></radialGradient>
</defs><rect width="{W}" height="{H}" fill="url(#bg)"/><rect width="{W}" height="{H}" fill="url(#isik)"/>
<rect x="{KENAR}" y="66" width="8" height="32" rx="4" fill="{ACC}"/>{yaz(KENAR + 24, 92, buyuk(etiket), 26, SUB, "bold", aralik=2)}
{yaz(W - KENAR, 92, f"{no}/{toplam}", 26, SUB, "normal", "end")}{yaz(KENAR, H - 54, "@trainlabtr", 28, SUB)}{alt}{"".join(ic)}</svg>"""


# ---------------------------------------------------------------- kart türleri
EN = W - 2 * KENAR


def kapak(k):
    a, h1 = blok(KENAR, 150, EN, 150, k["ust"], 120, 64, TXT, "black", 1.08)
    b, h2 = blok(KENAR, 150 + h1, EN, 150, k["vurgu"], 120, 64, ACC, "black", 1.08)
    y = 150 + h1 + h2 + 20
    c, h3 = blok(KENAR, y, EN, 120, k["alt"], 40, 32, ACIK)
    y += h3 + 30
    if detayli(k["gorsel"]):                               # büyük çizim kenardan kenara
        return a + b + c + cizim(k["gorsel"], 0, y, W, 1210 - y, tam_en=True, etiketli=False) + (
            f'<defs><linearGradient id="ust" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1B1A24"/><stop offset="1" stop-color="#1B1A24" stop-opacity="0"/></linearGradient>'
            f'<linearGradient id="alt" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#121D30" stop-opacity="0"/><stop offset="1" stop-color="#121D30"/></linearGradient></defs>'
            f'<rect x="0" y="{y - 1}" width="{W}" height="90" fill="url(#ust)"/><rect x="0" y="1040" width="{W}" height="171" fill="url(#alt)"/>') + hap(W / 2, 1165, k["dugme"], "send")
    return a + b + c + resim(k["gorsel"], KENAR, y, EN, 1140 - y) + hap(W / 2, 1165, k["dugme"], "send")


def _kutu_yazi(s):
    h = blok(0, 0, EN - 72, 108, s, 38, 28, TXT, "bold")[1]
    return blok(KENAR + 36, 1160 - h / 2, EN - 72, 108, s, 38, 28, TXT, "bold")[0]


def hata(k):
    """Solda olan, sağda denenecek; hüküm damgası yok."""
    no = yaz(KENAR, 285, str(k["no"]), 170, ACC, "black")
    a, _ = blok(KENAR + 130, 150, EN - 130, 150, k["baslik"], 66, 44, TXT, "black", 1.12)
    w = (EN - 32) / 2
    out = no + a
    for i, (g, et, renk) in enumerate(((k["gorsel_olan"], "Böyle oluyor", ACC), (k["gorsel_dene"], "Bunu dene", SKY))):
        x = KENAR + i * (w + 32)
        if detayli(g):
            out += kutu(x, 340, w, 540, renk) + cizim(g, x + 3, 410, w - 6, 467, 25, etiketli=not k.get("inis"))
        else:
            out += kutu(x, 340, w, 540, renk) + resim(g, x + 24, 416, w - 48, 444)
        out += yaz(x + w / 2, 392, et, 32, renk, "bold", "middle")
        if k.get("inis"):
            out += inis_oku(x + 52, 632, i == 0)
    b, h = blok(KENAR, 915, EN, 150, k["neden"], 38, 30, ACIK)
    return out + b + kutu(KENAR, 1085, EN, 150, "#334155") + _kutu_yazi(k["dene"])


def hareket(k):
    """Hareketin başı ve sonu yan yana; hata iddiası yok."""
    a, _ = blok(KENAR, 150, EN, 160, k["baslik"], 66, 44, TXT, "black", 1.12)
    w = (EN - 32) / 2
    for i, (g, et) in enumerate(((k["gorsel_1"], "Başlangıç"), (k["gorsel_2"], "Bitiş"))):
        x = KENAR + i * (w + 32)
        a += kutu(x, 340, w, 540, "#334155") + cizim(g, x + 3, 410, w - 6, 467, 25) + yaz(x + w / 2, 392, et, 32, ACIK, "bold", "middle")
    return a + blok(KENAR, 915, EN, 150, k["metin"], 38, 30, ACIK)[0] + kutu(KENAR, 1085, EN, 150, ACC) + _kutu_yazi(k["puf"])


def svg_png(svg: str, en: int) -> bytes:
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=en, font_files=[str(KOK / "fontlar" / f) for f, _ in FONT.values()], skip_system_fonts=True))


def sema(k):
    """Claude'un çizdiği şema (sema.py). Çizim ayrı resme çevrilir ki kimlikleri kartınkilerle karışmasın."""
    a = blok(KENAR, 150, EN, 170, k["baslik"], 72, 48, TXT, "black", 1.12)[0] + kutu(KENAR, 340, EN, 600, "#334155")
    if k.get("svg"):
        veri = base64.b64encode(svg_png(k["svg"], EN * 2)).decode()
        a += (f'<clipPath id="sk"><rect x="{KENAR + 2}" y="342" width="{EN - 4}" height="596" rx="26"/></clipPath>'
              f'<image x="{KENAR}" y="340" width="{EN}" height="600" clip-path="url(#sk)" href="data:image/png;base64,{veri}"/>')
    return a + blok(KENAR, 975, EN, 250, k["metin"], 42, 30, ACIK)[0]


def foto_kart(k):
    return anatomi(k)


def anatomi(k):
    a, h = blok(KENAR, 150, EN, 170, k["baslik"], 72, 48, TXT, "black", 1.12)
    return a + resim(k["gorsel"], KENAR, 340, EN, 600) + blok(KENAR, 975, EN, 250, k["metin"], 42, 30, ACIK)[0]


def sayi(k):
    a, _ = blok(KENAR, 170, EN, 170, k["baslik"], 66, 44, TXT, "black", 1.12)
    b, h = blok(KENAR, 420, EN, 280, k["sayi"], 230, 90, ACC, "black", 1.1)
    c = blok(KENAR, 420 + h + 34, EN, 84, k["birim"], 56, 34, TXT, "bold")[0] if k.get("birim") else ""   # sayının neyin sayısı olduğu
    return a + b + c + blok(KENAR, 830, EN, 360, k["metin"], 48, 32, ACIK, ara=1.4)[0]


def madde(k):
    a, _ = blok(KENAR, 150, EN, 170, k["baslik"], 72, 48, TXT, "black", 1.12)
    m = k["maddeler"]
    yuk = (900 - 28 * (len(m) - 1)) / len(m)
    out = a
    for i, q in enumerate(m):
        y = 340 + i * (yuk + 28)
        out += kutu(KENAR, y, EN, yuk, (ACC, SKY, "#A78BFA", "#34D399")[i])
        cx = KENAR + 130
        if q.get("gorsel"):
            out += resim(q["gorsel"], KENAR + 30, y + 20, 200, yuk - 40)
        else:
            out += yaz(cx, y + yuk / 2 + 44, str(i + 1), 120, (ACC, SKY, "#A78BFA", "#34D399")[i], "black", "middle")
        t, h1 = blok(0, 0, EN - 300, 110, q["ad"], 48, 34, TXT, "black", 1.12)
        d, h2 = blok(0, 0, EN - 300, yuk - h1 - 50, q["metin"], 36, 28, ACIK)
        ust = y + (yuk - h1 - h2 - 10) / 2
        out += f'<g transform="translate({KENAR + 260},{ust:.1f})">{t}</g><g transform="translate({KENAR + 260},{ust + h1 + 10:.1f})">{d}</g>'
    return out


def kapanis(k):
    if k.get("baslik"):                                    # özet: açık başlık + tam cümleler
        out, y = blok(KENAR, 150, EN, 170, k["baslik"], 72, 48, TXT, "black", 1.12)[0], 350
        for i, s in enumerate(k["satirlar"]):
            t, h = blok(0, 0, EN - 170, 130, s, 44, 32, TXT, "bold", 1.25)
            yuk = max(130, h + 40)
            out += kutu(KENAR, y, EN, yuk, (ACC, SKY, "#A78BFA")[i % 3]) + yaz(KENAR + 70, y + yuk / 2 + 24, str(i + 1), 68, (ACC, SKY, "#A78BFA")[i % 3], "black", "middle")
            out += f'<g transform="translate({KENAR + 140},{y + (yuk - h) / 2:.1f})">{t}</g>'
            y += yuk + 20
        return out + blok(KENAR, y + 14, EN, 1000 - y, k["metin"], 40, 30, ACIK)[0] + hap(W / 2, 1040, k["gonder"], "send") + hap(W / 2, 1148, k["kaydet"], "calendar-days", False)
    out, y = "", 300                                       # eski postların biçimi
    for i, s in enumerate(k["satirlar"]):
        b, h = blok(W / 2, y, EN, 130, s, 92, 54, ACC if i == len(k["satirlar"]) - 1 else TXT, "black", 1.1, "middle")
        out, y = out + b, y + h + 14
    b, _ = blok(W / 2, y + 40, EN - 60, 180, k["metin"], 42, 32, ACIK, hiza="middle")
    return out + b + hap(W / 2, 960, k["gonder"], "send") + hap(W / 2, 1070, k["kaydet"], "calendar-days", False)


TURLER = {"kapak": kapak, "hata": hata, "hareket": hareket, "foto": foto_kart, "sema": sema, "anatomi": anatomi, "sayi": sayi, "madde": madde, "kapanis": kapanis}


def stil_temizle(s) -> dict:
    """Yalnız tanınan yazı ayarları kalır: {"hepsi" ya da kart no: {"renk", "yazi", "kalin"}}"""
    out = {}
    for no, v in (s.items() if isinstance(s, dict) else ()):
        if isinstance(v, dict) and (str(no) == "hepsi" or str(no).isdigit()):
            t = {a: v[a] for a, izin in (("renk", RENK), ("yazi", OLCEK)) if isinstance(v.get(a), str) and v[a] in izin}
            if isinstance(v.get("kalin"), bool):
                t["kalin"] = v["kalin"]
            if t:
                out[str(no)] = t
    return out


def kart_svg(post: dict, i: int) -> str:
    """i. kart (1'den başlar), kullanıcının istediği yazı ayarıyla."""
    k, s = post["kartlar"][i - 1], stil_temizle(post.get("stil"))
    s = {**s.get("hepsi", {}), **s.get(str(i), {})}
    STIL.update(olcek=OLCEK[s.get("yazi", "normal")], kalin=s.get("kalin", False))
    try:
        svg = iskelet(i, len(post["kartlar"]), k["etiket"], TURLER[k["tur"]](k))
    finally:
        STIL.update(olcek=1.0, kalin=False)
    renk = RENK[s.get("renk", "turuncu")]
    if renk != ACC:                                        # mavide ikinci renk turuncu olur, iki yan karışmasın
        svg = svg.replace(ACC, "#@@") .replace(SKY, ACC if renk == SKY else SKY).replace("#@@", renk)
    return svg


def ciz(post: dict, hedef: Path) -> list[Path]:
    hedef.mkdir(parents=True, exist_ok=True)
    for p in hedef.glob("kart_*.jpg"):
        p.unlink()
    out = []
    fontlar = [str(KOK / "fontlar" / f) for f, _ in FONT.values()]
    for i in range(1, len(post["kartlar"]) + 1):
        svg = kart_svg(post, i)
        png = hedef / "_gecici.png"
        png.write_bytes(bytes(resvg_py.svg_to_bytes(svg_string=svg, width=W, font_files=fontlar, skip_system_fonts=True)))
        p = hedef / f"kart_{i:02d}.jpg"                    # Instagram API yalnız JPEG kabul eder
        Image.open(png).convert("RGB").save(p, quality=95, subsampling=0)
        png.unlink()
        out.append(p)
    return out


def izgara(yollar: list[Path], hedef: Path, en: int = 432) -> Path:
    boy = int(en * H / W)
    sut = min(4, len(yollar))
    g = Image.new("RGB", (en * sut, boy * -(-len(yollar) // sut)), "#000")
    for i, p in enumerate(yollar):
        g.paste(Image.open(p).resize((en, boy)), ((i % sut) * en, i // sut * boy))
    g.save(hedef, quality=90)
    return hedef
