"""Fotoğrafların anlatamadığı şey için Claude'a şema çizdirir: istek -> SVG -> güvenlik + sayı denetimi -> resmi Claude'a gösterip kontrol -> gerekirse 1 düzeltme.
Bilgisayar kapalıyken GitHub'da çalışır. Çizim çıkmazsa post durmaz: kart düz bilgi kartına döner, sebebi Telegram'da görünür."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cizim
from ortak import AYAR

EN, BOY = 936, 600
IZINLI = {"svg", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "title", "desc",
          "linearGradient", "radialGradient", "stop", "clipPath", "mask", "marker"}
KURAL = f"""Türkçe bir spor bilimi hesabının Instagram kartı için tek bir eğitim şeması çiziyorsun. Telefonda 3 saniyede anlaşılmalı.
Yalnız <svg> ... </svg> döndür; viewBox="0 0 {EN} {BOY}".
- Zemin {cizim.KART}. Ana renk turuncu {cizim.ACC}, ikinci renk mavi {cizim.SKY}, gövde ve nesne gri #94A3B8 / #64748B, yazı {cizim.TXT}.
- Çizim ayrıntılı ve özenli olsun: degrade, ışık-gölge ve ince çizgiyle hacim ver. Anatomi çiziyorsan yapıların yeri ve oranı doğru olsun. Tam insan figürü çizme.
- Yazı: font-family="Inter", font-weight 400, 700 ya da 900, en az 26 punto, en çok 8 kısa etiket. Etiketler birbirine, çizime ve kenara (en az 24 birim) değmesin.
- Yazılar doğru Türkçe olsun. Yalnız istekte ve kart metninde geçen bilgiyi yaz; yeni sayı, oran ya da iddia ekleme.
- Yasak: image, use, style, script, foreignObject, filter, dış bağlantı, emoji, filigran."""


class CizilemediHatasi(RuntimeError):
    pass


def acik() -> bool:
    return bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")) and AYAR.get("claude_cizim", {}).get("acik", False)


def _sor(istem: str, png: bytes | None = None) -> str:
    """Claude Code'u kullanıcının aboneliğiyle çalıştırır (ücretli API yok). Boş klasörde, yalnız dosya okuma izniyle; öbür anahtarları görmez."""
    if not shutil.which("claude"):
        subprocess.run("npm install -g @anthropic-ai/claude-code", shell=True, timeout=300, capture_output=True)
    komut = shutil.which("claude")
    if not komut:
        raise CizilemediHatasi("Claude komutu kurulamadı")
    gizli = ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "IG_USER_ID", "IG_ACCESS_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
    with tempfile.TemporaryDirectory() as kl:
        if png:
            (Path(kl) / "sema.png").write_bytes(png)
        try:
            r = subprocess.run([komut, "-p", "--model", AYAR["claude_cizim"]["model"], "--max-turns", "4", "--allowedTools", "Read", "--output-format", "json"],
                               input=istem, capture_output=True, text=True, encoding="utf-8", timeout=600, cwd=kl,
                               env={k: v for k, v in os.environ.items() if k not in gizli})
            d = json.loads(r.stdout)
        except subprocess.TimeoutExpired as e:
            raise CizilemediHatasi("Claude 10 dakikada bitiremedi") from e
        except ValueError as e:
            raise CizilemediHatasi(f"Claude cevap vermedi (çıkış {r.returncode}): {(r.stderr or r.stdout)[:150]}") from e
    if d.get("is_error") or not d.get("result"):           # abonelik limiti dolduysa da buraya düşer
        raise CizilemediHatasi(f"Claude: {str(d.get('result') or d.get('subtype'))[:150]}")
    return d["result"]


def temizle(ham: str, metin: str) -> str:
    """SVG'yi ayıklar; izinsiz öğe, dış bağlantı ya da metinde olmayan sayı varsa ValueError."""
    m = re.search(r"<svg\b.*</svg>", ham, re.S)
    if not m or "<!" in re.sub(r"<!--.*?-->", "", m.group(0), flags=re.S):
        raise ValueError("geçerli SVG gelmedi")
    svg = re.sub(r"<!--.*?-->", "", m.group(0), flags=re.S)
    try:
        kok = ET.fromstring(svg)
    except ET.ParseError as e:
        raise ValueError(f"SVG bozuk: {e}") from e
    if kok.get("viewBox") != f"0 0 {EN} {BOY}":
        raise ValueError(f'viewBox "0 0 {EN} {BOY}" olmalı')
    for e in kok.iter():
        ad = e.tag.split("}")[-1]
        if ad not in IZINLI:
            raise ValueError(f"izinsiz öğe: {ad}")
        for k, v in e.attrib.items():
            if k.split("}")[-1].lower() in ("href", "src", "style") or k.lower().startswith("on") or re.search(r"url\((?!\s*['\"]?#)", v):
                raise ValueError(f"izinsiz özellik: {k}")
        if ad in ("text", "tspan") and e.get("font-size") and float(re.sub(r"[^\d.]", "", e.get("font-size")) or 0) < 24:
            raise ValueError("26 puntodan küçük yazı var")
    sayi = lambda s: set(re.findall(r"\d+(?:[.,]\d+)?", s))
    fazla = sayi(" ".join("".join(e.itertext()) for e in kok.iter() if e.tag.split("}")[-1] == "text")) - sayi(metin)
    if fazla:
        raise ValueError("metinde olmayan sayı: " + ", ".join(sorted(fazla)))
    return svg


def denetle(png: bytes, istek: str) -> list[str]:
    ham = _sor("Bu klasördeki sema.png bitmiş bir eğitim şeması. Read ile aç, bak ve yayını durduracak sorunları yaz: üst üste binen ya da kesilen yazı, okunmayan etiket, yanlış yeri "
               "gösteren çizgi, anatomik ya da bilimsel yanlış, bozuk Türkçe, istekle uyuşmayan çizim, ne olduğu anlaşılmayan şekil. Zevk meselesini yazma; sorun yoksa boş liste.\n"
               'Yalnız JSON döndür: {"sorunlar": ["..."]}\n\n' + istek, png)
    m = re.search(r"\{.*\}", ham, re.S)
    d = json.loads(m.group(0)) if m else {}
    if not isinstance(d.get("sorunlar"), list):
        raise CizilemediHatasi("çizim denetimi okunamadı")   # okunamayan denetim geçti sayılmaz
    return [str(x) for x in d["sorunlar"]]


def ciz(k: dict) -> str:
    metin = f"{k['baslik']}\n{k['metin']}\n{k['istek']}"
    istek = f"KART BAŞLIĞI: {k['baslik']}\nKART METNİ: {k['metin']}\nÇİZİLECEK: {k['istek']}"
    svg, sorun = "", []
    for _ in range(AYAR["claude_cizim"]["deneme"]):
        ham = _sor(KURAL + "\n\n" + istek + (f"\n\nÖNCEKİ ÇİZİM:\n{svg}\n\nDÜZELTİLECEK SORUNLAR:\n- " + "\n- ".join(sorun) if sorun else ""))
        try:
            svg = temizle(ham, metin)
            png = cizim.svg_png(svg, EN)
        except ValueError as e:                            # resvg de bozuk SVG'de ValueError verir
            svg, sorun = ham[:60000], [str(e)]
            print("  çizim reddedildi:", e)
            continue
        sorun = denetle(png, istek)
        if not sorun:
            return svg
        print("  çizim düzeltilecek:", sorun)
    raise CizilemediHatasi("çizim kontrolden geçmedi: " + "; ".join(sorun)[:200])


def tamamla(post: dict) -> None:
    """Metni denetimden geçmiş posttaki şema kartlarını çizer."""
    kartlar = []
    for k in post["kartlar"]:
        if k.get("tur") != "sema" or k.get("svg"):         # değişmeyen şema yeniden çizilmez
            kartlar.append(k)
            continue
        try:
            if not acik():
                raise CizilemediHatasi("Claude çizimi kapalı ya da anahtarı yok")
            k["svg"] = ciz(k)
            kartlar.append(k)
        except (CizilemediHatasi, json.JSONDecodeError, KeyError) as e:
            print("  ! şema:", e)
            post["sema_notu"], post["sema_istek"] = str(e)[:250], str(k.get("istek"))[:500]
            c = [x for x in re.split(r"(?<=[.!?])\s+", k["metin"].strip()) if x]
            if len(c) >= 2:
                kartlar.append({"tur": "madde", "etiket": k["etiket"], "baslik": k["baslik"],
                                "maddeler": [{"ad": "Ne oluyor?", "metin": c[0]}, {"ad": "Bunun anlamı", "metin": " ".join(c[1:])}]})
    post["kartlar"] = kartlar
