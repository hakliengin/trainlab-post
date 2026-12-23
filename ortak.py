"""Ortak: ayar, Gemini, kalıcı durum. Durum ve görseller deponun 'veri' dalında durur (GitHub API); yerelde yerel/ klasöründe."""
from __future__ import annotations

import base64
import copy
import datetime as dt
import hashlib
import json
import os
import time
from pathlib import Path

import requests
import yaml

KOK = Path(__file__).resolve().parent
AYAR = yaml.safe_load((KOK / "ayar.yaml").read_text(encoding="utf-8"))
YEREL = Path(os.environ.get("YEREL_VERI", KOK / "yerel"))
DAL = "veri"


DOLU: dict[str, str] = {}                                   # günlük hakkı biten model -> yeniden açılacağı an (UTC); çalışmalar arasında saklanır
ARA: dict[str, dict] = {}                                   # gelen cevaplar: bekleme sonrası kaldığı yerden sürer, aynı soruyu yeniden sormaz
SAYAC = {"cevap": 0, "kaydir": 0, "son": 0.0}
DENEME, ARALIK, BEKLE = 2, 15, 60                           # soru başına en çok istek; istekler arası en az sn; hatadan sonra sn


class GeminiYok(RuntimeError):
    """Günlük hak dolu ya da servis yoğun: konu suçlu değil, sonra kaldığı yerden sürer."""
    bitti = False                                          # True: bütün modellerin günlük hakkı dolu


def _utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def hak_acilis() -> str:
    """Günlük hak Pasifik gece yarısı yenilenir (07-08 UTC): sonraki 08:05 UTC."""
    t = _utc().replace(hour=8, minute=5, second=0, microsecond=0)
    return (t if t > _utc() else t + dt.timedelta(days=1)).isoformat()


def gemini(istem: str, hafif: bool = False) -> dict:
    """Sakin istek: hata gelince 1 dakika bekler, bir kez başka modelle dener, sonra bırakır (bot.main uzun ara verir)."""
    kimlik = hashlib.sha1(istem.encode()).hexdigest()
    if kimlik in ARA:
        return copy.deepcopy(ARA[kimlik])
    liste = AYAR["modeller_hafif" if hafif else "modeller"]
    k = SAYAC["kaydir"] % len(liste)                        # üst üste hatada hep aynı modeli deneme
    son, istek = "günlük haklar dolu", 0
    for m in liste[k:] + liste[:k]:
        if DOLU.get(m, "") > _utc().isoformat():
            continue
        if istek >= DENEME:
            break
        time.sleep(max(BEKLE if istek else 0, SAYAC["son"] + ARALIK - time.time(), 0))
        istek += 1
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                              headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=180,
                              json={"contents": [{"parts": [{"text": istem}]}],
                                    "generationConfig": {"temperature": 0.6, "responseMimeType": "application/json"}})
            if r.ok:
                d = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                if isinstance(d, dict):
                    ARA[kimlik] = copy.deepcopy(d)
                    SAYAC["cevap"] += 1
                    return d
                son = f"{m} beklenen biçim gelmedi"
            else:
                son = f"{m} HTTP {r.status_code}"
                if r.status_code == 429 and "PerDay" in r.text:
                    DOLU[m] = hak_acilis()
                    istek -= 1                             # hakkı biten model deneme sayılmaz, sıradakine geç
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            son = f"{m} {type(e).__name__}"
        finally:
            SAYAC["son"] = time.time()
        print("  ! Gemini:", son)
    e = GeminiYok(f"Gemini şu an cevap vermiyor ({son})")
    e.bitti = all(DOLU.get(m, "") > _utc().isoformat() for m in liste)
    raise e


# ---------------------------------------------------------------- kalıcı dosya
def _gh(method: str, yol: str, **kw) -> requests.Response:
    return requests.request(method, f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{yol}", timeout=60,
                            headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json"}, **kw)


def _dal_hazirla() -> None:
    if _gh("GET", f"git/ref/heads/{DAL}").status_code == 404:
        ana = _gh("GET", f"git/ref/heads/{os.environ.get('GITHUB_REF_NAME', 'main')}")
        ana.raise_for_status()
        _gh("POST", "git/refs", json={"ref": f"refs/heads/{DAL}", "sha": ana.json()["object"]["sha"]}).raise_for_status()


def dosya_yaz(ad: str, veri: bytes) -> str:
    """Dosyayı saklar; GitHub'da herkese açık adresini döndürür (Instagram görseli buradan çeker)."""
    if not os.environ.get("GH_TOKEN"):
        p = YEREL / ad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(veri)
        return str(p)
    _dal_hazirla()
    var = _gh("GET", f"contents/{ad}?ref={DAL}")
    govde = {"message": f"veri: {ad}", "branch": DAL, "content": base64.b64encode(veri).decode()}
    if var.ok:
        govde["sha"] = var.json()["sha"]
    _gh("PUT", f"contents/{ad}", json=govde).raise_for_status()
    return f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{DAL}/{ad}"


def dosya_oku(ad: str) -> bytes | None:
    if not os.environ.get("GH_TOKEN"):
        p = YEREL / ad
        return p.read_bytes() if p.exists() else None
    r = _gh("GET", f"contents/{ad}?ref={DAL}")
    if r.status_code == 404:
        return None
    r.raise_for_status()                                   # geçici hatada boş durumla devam ETME: aynı post iki kez çıkar
    j = r.json()
    if j.get("content"):
        return base64.b64decode(j["content"])
    r = requests.get(j["download_url"], timeout=60)        # 1 MB üstünü API içerikle vermez
    r.raise_for_status()
    return r.content


def durum_oku() -> dict:
    v = dosya_oku("durum.json")
    SAYAC["durum"] = v or b""
    return json.loads(v) if v else {"sayac": 0, "offset": 0, "postlar": {}, "oneriler": {}, "konular": [], "son_konu": "", "son_paylasim": ""}


def havuz_oku() -> dict:
    v = dosya_oku("havuz.json")
    return json.loads(v) if v else {"hesap": {}, "gonderi": {}}


def havuz_yaz(h: dict) -> None:
    dosya_yaz("havuz.json", json.dumps(h, ensure_ascii=False, indent=0).encode())


def durum_yaz(d: dict) -> None:
    v = json.dumps(d, ensure_ascii=False, indent=1).encode()
    if v != SAYAC.get("durum"):                            # değişmeyen durum için depoya kayıt atma
        dosya_yaz("durum.json", v)
        SAYAC["durum"] = v
