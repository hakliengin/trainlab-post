"""Fotoğrafların anlatamadığı şey için Claude'a şema çizdirir: istek -> SVG -> güvenlik + sayı denetimi -> resmi Claude'a gösterip kontrol -> gerekirse 1 düzeltme.
Bilgisayar kapalıyken GitHub'da çalışır. Çizim çıkmazsa post durmaz: kart düz bilgi kartına döner, sebebi Telegram'da görünür."""
from __future__ import annotations

import base64
import json
import os
import re
import xml.etree.ElementTree as ET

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
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and AYAR.get("claude_cizim", {}).get("acik", False)


def _sor(icerik, sema: dict | None = None) -> str:
    import anthropic
    a = AYAR["claude_cizim"]
    cikti = {"effort": a["caba"], **({"format": {"type": "json_schema", "schema": sema}} if sema else {})}
    try:
        with anthropic.Anthropic(timeout=600, max_retries=2).beta.messages.stream(
                model=a["model"], max_tokens=32000, system=KURAL, output_config=cikti, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                messages=[{"role": "user", "content": icerik}]) as s:
            y = s.get_final_message()
    except anthropic.AuthenticationError as e:
        raise CizilemediHatasi("Claude anahtarı geçersiz") from e
    except anthropic.APIStatusError as e:
        raise CizilemediHatasi(f"Claude {e.status_code}: {str(e.message)[:150]}") from e
    except anthropic.APIConnectionError as e:
        raise CizilemediHatasi("Claude'a ulaşılamadı") from e
    print(f"  Claude: {y.usage.input_tokens} giriş, {y.usage.output_tokens} çıkış token")
    if y.stop_reason != "end_turn":
        raise CizilemediHatasi(f"Claude yanıtı yarım kaldı ({y.stop_reason})")
    return "".join(b.text for b in y.content if b.type == "text")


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
    d = json.loads(_sor([{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.standard_b64encode(png).decode()}},
                         {"type": "text", "text": "Şimdi çizmiyor, bu bitmiş şemayı denetliyorsun. Yayını durduracak sorunları yaz: üst üste binen ya da kesilen yazı, okunmayan etiket, yanlış yeri gösteren çizgi, "
                          "anatomik ya da bilimsel yanlış, bozuk Türkçe, istekle uyuşmayan çizim, ne olduğu anlaşılmayan şekil. Zevk meselesini yazma; sorun yoksa boş liste.\n\n" + istek}],
                        {"type": "object", "properties": {"sorunlar": {"type": "array", "items": {"type": "string"}}}, "required": ["sorunlar"], "additionalProperties": False}))
    return d["sorunlar"]


def ciz(k: dict) -> str:
    metin = f"{k['baslik']}\n{k['metin']}\n{k['istek']}"
    istek = f"KART BAŞLIĞI: {k['baslik']}\nKART METNİ: {k['metin']}\nÇİZİLECEK: {k['istek']}"
    svg, sorun = "", []
    for _ in range(AYAR["claude_cizim"]["deneme"]):
        ham = _sor(istek + (f"\n\nÖNCEKİ ÇİZİM:\n{svg}\n\nDÜZELTİLECEK SORUNLAR:\n- " + "\n- ".join(sorun) if sorun else ""))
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
        if k.get("tur") != "sema":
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
