"""Tarama: konular buradan çıkar. Dört kaynak:
1) YouTube hesapları: kanalın normalinin kat kat üstüne çıkan Shorts'lar
2) Instagram hesapları: bütün arşiv bir kez, sonra her hafta yeniler (resmi Business Discovery; Instagram anahtarı gelince açılır)
3) Popülerler: YouTube Shorts araması + Instagram etiketleri (etiket için Meta'nın ek izni gerekir)
4) PubMed: son ayların spor makaleleri
Her bulgu: {no, tur, baslik, kim, olcu, adres}. Konu önerisi bu numaralara dayanmak zorunda (metin.konu_oner denetler).
"""
from __future__ import annotations

import datetime
import json
import os
import re
import statistics
import time
import urllib.parse

import requests

import metin
from ortak import AYAR

T = AYAR["tarama"]
CARPAN = {None: 1, "thousand": 1e3, "million": 1e6, "K": 1e3, "M": 1e6}


def gunun(liste: list, adet: int) -> list:
    """Havuzdan o günün payı; sırayla döner, birkaç günde bütün havuz taranır."""
    b = datetime.date.today().toordinal() * adet
    return [liste[(b + i) % len(liste)] for i in range(min(adet, len(liste)))]


def _hata(ad: str, e: Exception) -> str:
    """Anahtar içerebilecek adresleri yazdırmadan kısa hata."""
    print(f"  ! tarama {ad}: {type(e).__name__}")
    return ad


# ---------------------------------------------------------------- YouTube
def _shorts(yol: str) -> list[dict]:
    s = requests.get(f"https://www.youtube.com/{yol}&hl=en&gl=US", timeout=30, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    s.raise_for_status()
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", s.text, re.S)
    if not m:
        raise RuntimeError("sayfa okunamadı")
    kutular: list = []

    def gez(x):
        if isinstance(x, dict):
            if "shortsLockupViewModel" in x:
                kutular.append(x["shortsLockupViewModel"])
            for v in x.values():
                gez(v)
        elif isinstance(x, list):
            for v in x:
                gez(v)
    gez(json.loads(m.group(1)))
    out = []
    for k in kutular:
        a = re.match(r"(.*), ([\d.,]+)\s*(thousand|million|K|M)? views?", k.get("accessibilityText", ""), re.S)
        vid = k.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {}).get("videoId")
        if a and vid:
            out.append({"id": vid, "baslik": a.group(1), "izlenme": int(float(a.group(2).replace(",", "")) * CARPAN[a.group(3)])})
    return out


def _dagit(v: list[dict], hesap_basina: int = 3) -> list[dict]:
    """Tek hesap listeyi doldurmasın."""
    say: dict = {}
    out = []
    for x in v:
        say[x["kim"]] = say.get(x["kim"], 0) + 1
        if say[x["kim"]] <= hesap_basina:
            out.append(x)
    return out


def youtube(gorulen: dict) -> tuple[list[dict], list[str]]:
    out, bozuk = [], []
    for kanal in T["youtube"]:
        try:
            v = _shorts(f"{kanal}/shorts?")[:30]
            if len(v) < 5:
                raise RuntimeError("az video")
            orta = statistics.median(x["izlenme"] for x in v) or 1
            for x in v[:15]:
                kat = x["izlenme"] / orta
                if kat >= T["patlama_esik"] and f"yt:{x['id']}" not in gorulen:
                    out.append({"kimlik": f"yt:{x['id']}", "tur": "video", "baslik": x["baslik"][:150], "kim": kanal, "kat": kat,
                                "olcu": f"{x['izlenme']:,} izlenme, normalinin {kat:.1f} katı".replace(",", "."),
                                "adres": f"https://youtube.com/shorts/{x['id']}"})
        except Exception as e:  # noqa: BLE001
            bozuk.append(_hata(kanal, e))
        time.sleep(1.5)
    return _dagit(sorted(out, key=lambda x: -x["kat"])), bozuk


def populer_youtube(gorulen: dict) -> tuple[list[dict], list[str]]:
    """Hesaptan bağımsız: bu ay en çok izlenen spor Shorts'ları."""
    out, bozuk = {}, []
    for q in T["populer_sabit"] + gunun(T["populer_aramalar"], T["gunluk_arama"]):
        try:
            adres = f"results?search_query={urllib.parse.quote(q)}"
            ay = [{**x, "ne": "bu ay"} for x in _shorts(adres + "&sp=EgQIBBAJ")[:20] if x["izlenme"] >= T["populer_en_az_ay"]]
            time.sleep(1.5)
            hep = [{**x, "ne": "tüm zamanlar"} for x in _shorts(adres)[:20] if x["izlenme"] >= T["populer_en_az"]]
            for x in sorted(ay, key=lambda x: -x["izlenme"])[:2] + sorted(hep, key=lambda x: -x["izlenme"])[:2]:
                if f"yt:{x['id']}" not in gorulen:
                    out[x["id"]] = {"kimlik": f"yt:{x['id']}", "tur": "popüler video", "baslik": x["baslik"][:150], "kim": f"arama: {q}", "kat": 0,
                                    "olcu": f"{x['ne']}, {x['izlenme']:,} izlenme".replace(",", "."), "adres": f"https://youtube.com/shorts/{x['id']}"}
        except Exception as e:  # noqa: BLE001
            bozuk.append(_hata(f"arama {q}", e))
        time.sleep(1.5)
    return list(out.values()), bozuk


# ---------------------------------------------------------------- Instagram (resmi yol)
def _ig_get(yol: str, **p) -> dict:
    r = requests.get(f"{AYAR['ig_api']}/{yol}", params=p, headers={"Authorization": f"Bearer {os.environ['IG_ACCESS_TOKEN']}"}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.json()


def populer_instagram(gorulen: dict) -> tuple[list[dict], list[str]]:
    """Etiketlerin en popüler gönderileri (resmi Hashtag Search; Meta'nın ayrı izni gerekir, 7 günde en çok 30 etiket)."""
    uid, out, bozuk = os.environ.get("IG_USER_ID"), {}, []
    if not (uid and os.environ.get("IG_ACCESS_TOKEN") and T["etiket_taramasi"]):
        return [], []
    for e in T["etiketler"][:30]:
        try:
            kod = _ig_get("ig_hashtag_search", user_id=uid, q=e)["data"][0]["id"]
            v = _ig_get(f"{kod}/top_media", user_id=uid, fields="id,caption,like_count,comments_count,media_type,permalink", limit=50)["data"]
            v = [x for x in v if x["media_type"] == "CAROUSEL_ALBUM" and x.get("caption") and f"ig:{x['id']}" not in gorulen]
            for x in sorted(v, key=lambda x: -(x.get("like_count") or 0))[:3]:
                out[x["id"]] = {"kimlik": f"ig:{x['id']}", "tur": "popüler kaydırmalı post", "baslik": " ".join(x["caption"].split())[:250], "kim": f"#{e}",
                                "kat": 0, "olcu": f"{x.get('like_count') or 0} beğeni", "adres": x["permalink"]}
        except Exception as h:  # noqa: BLE001
            bozuk.append(_hata(f"#{e}", h))
    return list(out.values()), bozuk


# havuz.json: {"hesap": {ad: {"imlec", "bitti", "okunan"}}, "gonderi": {kimlik: bulgu}}
# Yalnız hesabın o DÖNEMDEKİ normalini aşanlar tutulur; böylece takipçi azken çıkan eski gönderiler de adil yarışır.
def _ig_sayfa(ad: str, imlec: str = "") -> tuple[list[dict], str]:
    sonra = f".after({imlec})" if imlec else ""
    alan = (f"business_discovery.username({ad}){{media{sonra}.limit(50)"
            "{id,caption,like_count,comments_count,media_type,permalink,timestamp}}")
    r = requests.get(f"{AYAR['ig_api']}/{os.environ['IG_USER_ID']}", params={"fields": alan},
                     headers={"Authorization": f"Bearer {os.environ['IG_ACCESS_TOKEN']}"}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}")
    m = r.json()["business_discovery"].get("media", {})
    return m.get("data", []), m.get("paging", {}).get("cursors", {}).get("after", "")


def _havuza_al(havuz: dict, ad: str, v: list[dict]) -> None:
    puan = [(x.get("like_count") or 0) + 3 * (x.get("comments_count") or 0) for x in v]
    if len(v) < 5:
        return
    orta = statistics.median(puan) or 1                    # aynı döneme ait ~50 gönderinin ortası
    for x, p in zip(v, puan):
        yazi = " ".join((x.get("caption") or "").split())
        if p / orta >= T["patlama_esik"] and yazi:
            havuz["gonderi"][f"ig:{x['id']}"] = {
                "kimlik": f"ig:{x['id']}", "tur": "kaydırmalı post" if x["media_type"] == "CAROUSEL_ALBUM" else "gönderi",
                "baslik": yazi[:250], "kim": "@" + ad, "kat": round(p / orta, 1),
                "olcu": f"{x.get('timestamp', '')[:4]}, döneminin {p / orta:.1f} katı ilgi", "adres": x["permalink"]}


def arsiv_adim(havuz: dict) -> list[str]:
    """Her çalışmada birkaç sayfa okur, kaldığı yerden sürer; arşiv bitince bir daha baştan okumaz. Biten hesapları döndürür."""
    biten = []
    if not (os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN")):
        return biten
    for ad in T["instagram"]:
        h = havuz["hesap"].setdefault(ad, {"imlec": "", "bitti": False, "okunan": 0})
        for _ in range(T["arsiv_sayfa"]):
            if h["bitti"]:
                break
            try:
                v, sonraki = _ig_sayfa(ad, h["imlec"])
            except Exception as e:  # noqa: BLE001
                _hata("@" + ad, e)                         # kota ya da geçici hata: sonraki çalışmada aynı yerden
                break
            _havuza_al(havuz, ad, v)
            h["okunan"] += len(v)
            if not v or not sonraki or sonraki == h["imlec"]:
                h["bitti"] = True
                biten.append(f"@{ad}: {h['okunan']} gönderi okundu")
            h["imlec"] = sonraki or h["imlec"]
            time.sleep(1)
    return biten


def instagram(gorulen: dict, havuz: dict) -> tuple[list[dict], list[str]]:
    """Yeni gönderileri havuza ekler, sonra eski + yeni arasından hiç önerilmemiş en iyileri verir."""
    if not (os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN")):
        return [], []
    bozuk = []
    for ad in T["instagram"]:
        try:
            _havuza_al(havuz, ad, _ig_sayfa(ad)[0])
        except Exception as e:  # noqa: BLE001
            bozuk.append(_hata("@" + ad, e))
    kalan = [b for k, b in havuz["gonderi"].items() if k not in gorulen]
    return _dagit(sorted(kalan, key=lambda x: (x["tur"] != "kaydırmalı post", -x["kat"])), 8)[:16], bozuk


# ---------------------------------------------------------------- makale
def makaleler(gorulen: dict) -> tuple[list[dict], list[str]]:
    def hazir(v):
        return [f"({q}) AND (exercise[tiab] OR training[tiab] OR athletes[tiab] OR sports[tiab] OR walking[tiab]) NOT ({T['makale_haric']}) AND (\"last {T['makale_gun']} days\"[edat])" for q in v]
    try:
        k = {**metin.pubmed(hazir(T["makale_sabit"]), 3), **metin.pubmed(hazir(gunun(T["makale_sorgulari"], 4)), 3)}
    except Exception as e:  # noqa: BLE001
        return [], [_hata("PubMed", e)]
    return [{"kimlik": f"pm:{p}", "tur": "makale", "baslik": x["baslik"][:250], "kim": f"{x['yazar']} ve ark., {x['dergi']}", "kat": 0,
             "olcu": x["yil"], "ozet": x["ozet"] if len(x["ozet"]) < 1100 else x["ozet"][:300] + " … " + x["ozet"][-800:], "adres": f"https://pubmed.ncbi.nlm.nih.gov/{p}/"}
            for p, x in k.items() if f"pm:{p}" not in gorulen], []


def hepsi(gorulen: dict, havuz: dict) -> tuple[list[dict], list[str]]:
    bulgular, bozuk = [], []
    for b, h in (instagram(gorulen, havuz), populer_instagram(gorulen), youtube(gorulen), populer_youtube(gorulen), makaleler(gorulen)):
        var = {x["kimlik"] for x in bulgular}
        bulgular += [x for x in b if x["kimlik"] not in var]
        bozuk += h
    for i, b in enumerate(bulgular, 1):
        b["no"] = i
    return bulgular, bozuk
