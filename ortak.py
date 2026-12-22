"""Ortak: ayar, Gemini, kalıcı durum. Durum ve görseller deponun 'veri' dalında durur (GitHub API); yerelde yerel/ klasöründe."""
from __future__ import annotations

import base64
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


GUNLUK_BITTI: set[str] = set()                              # bu çalışmada günlük kotası dolduğu görülen modeller


class GeminiYok(RuntimeError):
    """Günlük hak dolu ya da servis yoğun: konu suçlu değil, sonra yeniden denenir."""


def gemini(istem: str, hafif: bool = False) -> dict:
    key = os.environ["GEMINI_API_KEY"]
    son = ""
    for tur in range(3):
        for m in AYAR["modeller_hafif" if hafif else "modeller"]:
            if m in GUNLUK_BITTI:
                continue
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                  headers={"x-goog-api-key": key}, timeout=75,
                                  json={"contents": [{"parts": [{"text": istem}]}],
                                        "generationConfig": {"temperature": 0.6, "responseMimeType": "application/json"}})
                if r.ok:
                    d = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                    if isinstance(d, dict):
                        return d
                    son = "beklenen biçim gelmedi"
                else:
                    son = f"{m} HTTP {r.status_code}"
                    if r.status_code == 429 and "PerDay" in r.text:
                        GUNLUK_BITTI.add(m)
            except (requests.RequestException, KeyError, IndexError, ValueError) as e:
                son = f"{m} {type(e).__name__}"
            print("  ! Gemini:", son)
        time.sleep(20 * (tur + 1))
    raise GeminiYok(f"Gemini cevap vermedi ({son}). 2 saat sonra kendim yeniden denerim.")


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
    return json.loads(v) if v else {"sayac": 0, "offset": 0, "postlar": {}, "oneriler": {}, "konular": [], "son_konu": "", "son_paylasim": ""}


def havuz_oku() -> dict:
    v = dosya_oku("havuz.json")
    return json.loads(v) if v else {"hesap": {}, "gonderi": {}}


def havuz_yaz(h: dict) -> None:
    dosya_yaz("havuz.json", json.dumps(h, ensure_ascii=False, indent=0).encode())


def durum_yaz(d: dict) -> None:
    dosya_yaz("durum.json", json.dumps(d, ensure_ascii=False, indent=1).encode())
