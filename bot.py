"""TrainLab post botu. Her çalışmada: Telegram'ı oku -> (pazartesi) konu öner -> seçilen konudan 1 post hazırla -> sırası gelen onaylıyı paylaş.

Post durumları: bekliyor -> onayli -> paylasiliyor -> paylasildi | teslim (elle paylaşım) | gecildi | belirsiz
Onaysız hiçbir şey paylaşılmaz. 'paylasiliyor'da kalan post tekrar DENENMEZ (çift paylaşım olmasın), kullanıcıya haber verilir.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import cizim
import metin
import sema
import tara
import ortak
from ortak import GeminiYok, AYAR, KOK, dosya_oku, dosya_yaz, durum_oku, durum_yaz, havuz_oku, havuz_yaz

CIKTI = KOK / "yerel" / "cikti"


def simdi() -> dt.datetime:
    return dt.datetime.now(ZoneInfo("Europe/Istanbul"))


# ---------------------------------------------------------------- Telegram
def tg(method: str, dosyalar=None, **veri) -> dict:
    for bekle in (5, 20, 60, None):                        # bağlantı koparsa yeniden dene (24.12.2026: tek kopmada konu listesi kayboldu)
        try:
            r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}", timeout=90, files=dosyalar,
                              data={k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in veri.items()})
            break
        except requests.ConnectionError:
            if bekle is None:                              # asıl hata metninde jeton olabilir, aktarılmaz
                raise RuntimeError(f"Telegram {method}: bağlantı kurulamadı") from None
            time.sleep(bekle)
    if not r.ok:
        raise RuntimeError(f"Telegram {method} {r.status_code}: {r.text[:200]}")   # adres (jeton) yazdırılmaz
    return r.json()


def soyle(s: str, dugmeler: list | None = None, cevap: str = "") -> None:
    parcalar = [s[i:i + 3900] for i in range(0, len(s), 3900)] or [""]
    for i, p in enumerate(parcalar):
        ek = {"reply_markup": {"inline_keyboard": dugmeler}} if dugmeler and i == len(parcalar) - 1 else {}
        if cevap:                                          # Telegram'da cevap kutusunu açar
            ek = {"reply_markup": {"force_reply": True, "input_field_placeholder": cevap}}
        tg("sendMessage", chat_id=os.environ["TELEGRAM_CHAT_ID"], text=p, disable_web_page_preview="true", **ek)


def album(yollar: list[Path], belge: bool = False) -> None:
    tur = "document" if belge else "photo"
    tg("sendMediaGroup", {f"f{i}": (p.name, p.read_bytes()) for i, p in enumerate(yollar)}, chat_id=os.environ["TELEGRAM_CHAT_ID"],
       media=[{"type": tur, "media": f"attach://f{i}"} for i in range(len(yollar))])


def onaya_gonder(pid: str, p: dict, yollar: list[Path]) -> None:
    album(yollar)
    soyle(f"Post {pid}: {p['konu']}\n\n"
          + (f"✏️ Post {p['eski']} yerine yeni hali. Değişen: {p.get('degisiklik') or 'istediğin yer'}\n\n" if p.get("eski") else "")
          + (f"⚠️ Yapamadığım: {p['yapilamadi']}\n\n" if p.get("yapilamadi") else "") + p["post"]["aciklama"]
          + (f"\n\n🎨 Görsel lazım ({p['gorsel_no']}): {p['gorsel_istek']}\nPost bu haliyle de paylaşılabilir. Görselli olsun istersen onaylama; müsait olunca bilgisayarda Claude'a \"görsel {p['gorsel_no']}\" de." if p.get("gorsel_no") else ""),
          [[{"text": "✅ Onayla", "callback_data": f"onay:{pid}"}, {"text": "❌ Reddet", "callback_data": f"gec:{pid}"}],
           [{"text": "✏️ Değiştir", "callback_data": f"duzelt:{pid}"}]])


def bekleyen_gorseller(d: dict) -> dict:
    return {n: i for n, i in d.get("gorsel_istekleri", {}).items() if n not in AYAR["uretilen_gorseller"]}


def telegram_oku(d: dict) -> None:
    for u in tg("getUpdates", offset=d["offset"], timeout=0, allowed_updates=["message", "callback_query"])["result"]:
        try:
            isle(d, u)
        except Exception as e:  # noqa: BLE001
            print("  ! güncelleme işlenemedi:", type(e).__name__, e)
        d["offset"] = u["update_id"] + 1
        durum_yaz(d)


def isle(d: dict, u: dict) -> None:
    q = u.get("callback_query")
    m = u.get("message") or (q or {}).get("message") or {}
    if str(m.get("chat", {}).get("id")) != str(os.environ["TELEGRAM_CHAT_ID"]):
        return                                             # yalnız kullanıcının kendi sohbeti
    if q:
        try:
            tg("answerCallbackQuery", callback_query_id=q["id"])
        except RuntimeError:
            pass                                           # geç kalmış düğme cevabı işi durdurmasın
        komut, _, no = q.get("data", "").partition(":")
        if komut == "tara":
            d["tara_simdi"] = True
            return soyle("Yeni konular arıyorum, birazdan gönderirim.")
        if komut == "konu" and no not in d["oneriler"]:
            return soyle("Bu konu artık listede değil; ya seçildi ya da liste yenilendi. En son gönderdiğim listeden seç ya da /tara yaz.")
        if komut == "konu":
            gun = simdi().date().isoformat()
            if sum(k.get("gun") == gun and k["durum"] != "olmadi" and d["postlar"].get(k.get("post"), {}).get("durum") != "gecildi" for k in d["konular"]) >= AYAR["gunluk_secim"]:
                return soyle(f"Bugün {AYAR['gunluk_secim']} konu seçildi. Fazlası için /konu yazabilirsin.")
            o = d["oneriler"].pop(no)
            konu = o["konu"]
            d["konular"].append({"konu": konu, "pmid": o["pmid"], "gun": gun, "durum": "sirada", "deneme": 0})
            return soyle(f"Sıraya aldım, hazırlıyorum: {konu}")
        p = d["postlar"].get(no)
        if p and p["durum"] == "duzeltiliyor":
            return soyle(f"Post {no} üzerinde istediğin değişikliği yapıyorum, yeni halini göndereceğim.")
        if not p or p["durum"] not in (("bekliyor",) if komut == "onay" else ("bekliyor", "onayli")):   # onaylanan post paylaşılana kadar geri alınabilir
            return soyle("Bu post artık onay beklemiyor.")
        if komut == "onay":
            p["durum"] = "onayli"
            if not AYAR["paylasim_acik"]:
                return                                     # paylas() adımı bu çalışmada teslim eder
            return soyle(f"Post {no} onaylandı. " + (f"Saat {AYAR['paylasim_saati']} gibi paylaşacağım." if d["son_paylasim"] != simdi().date().isoformat() and f"{simdi():%H:%M}" < AYAR["paylasim_saati"] else "Sırası gelince paylaşacağım."))
        if komut == "gec":
            p["durum"] = "gecildi"
            if not any(x["durum"] in ("bekliyor", "onayli", "duzeltiliyor") for x in d["postlar"].values()) and not any(k["durum"] == "sirada" for k in d["konular"]):
                d["sectir"] = "Yerine yeni bir konu seçelim. "
            return soyle(f"Post {no} reddedildi, paylaşılmayacak.")
        if komut == "duzelt":
            d["duzelt_bekleyen"] = no
            return soyle(f"Post {no} için ne değişsin? Tek mesajda yaz. Örnek:\n• Kapak yazısı daha kısa olsun\n• 3. karttaki görsel şınav olsun\n• 3. kartın görselini beğenmedim, Claude daha detaylı çizsin\n• 2. kartın yazısı büyük ve kalın olsun\n• Rengi mavi yap\n"
                         "Söylemediğin yerler aynı kalır.", cevap="Ne değişsin?")
        return
    yazi = (m.get("text") or "").strip()
    yanit = re.match(r"Post (\d+)\b", (m.get("reply_to_message") or {}).get("text") or "")   # posta yanıt yazmak da değişiklik isteğidir
    if yanit and yazi and not yazi.startswith("/"):
        d["duzelt_bekleyen"] = yanit[1]
    if yazi.startswith("/konu "):
        d["konular"].append({"konu": yazi[6:].strip()[:200], "gun": "", "durum": "sirada", "deneme": 0})
        soyle("Sıraya aldım.")
    elif yazi == "/tara":
        d["tara_simdi"] = True
        soyle("Tarıyorum.")
    elif yazi.startswith("/sema "):
        if not sema.acik():
            return soyle("Claude aboneliği bağlı değil: GitHub'da CLAUDE_CODE_OAUTH_TOKEN yok.")
        soyle("Claude çiziyor, birkaç dakika sürebilir.")
        istek = yazi[6:].strip()[:600]
        try:
            svg = sema.ciz({"baslik": "Şema", "metin": istek, "istek": istek})
        except (sema.CizilemediHatasi, ValueError) as e:
            return soyle(f"Çizemedi: {str(e)[:300]}")
        tg("sendPhoto", {"photo": ("sema.png", cizim.svg_png(svg, sema.EN * 2))}, chat_id=os.environ["TELEGRAM_CHAT_ID"])
    elif yazi == "/gorseller":
        soyle("\n\n".join(f"🎨 {n} ({i['konu']}): {i['istek']}" for n, i in bekleyen_gorseller(d).items()) or "Bekleyen görsel isteği yok.")
    elif yazi == "/durum":
        satir = [f"{i}: {p['konu']} ({p['durum']})" for i, p in d["postlar"].items() if p["durum"] in ("bekliyor", "onayli", "belirsiz", "duzeltiliyor")]
        satir += [f"Sırada: {k['konu']}" for k in d["konular"] if k["durum"] == "sirada"]
        soyle("\n".join(satir) or "Bekleyen iş yok.")
    elif yazi and not yazi.startswith("/") and d.get("duzelt_bekleyen"):
        no = d.pop("duzelt_bekleyen")
        durum = d["postlar"].get(no, {}).get("durum")
        if durum not in ("bekliyor", "onayli"):
            soyle(f"Post {no} artık değiştirilemiyor.")
        else:
            d["postlar"][no]["durum"] = "duzeltiliyor"     # yeni hali gelene kadar onaylanamaz; olmazsa geri döner
            d["konular"].insert(0, {"konu": d["postlar"][no]["konu"], "pmid": d["postlar"][no].get("pmid", []), "gun": "", "durum": "sirada", "deneme": 0, "not": yazi[:1000], "eski": no, "eski_durum": durum})
            mola = d.get("gemini_bekle", "")
            soyle("Tamam, yalnız istediğin yeri değiştiriyorum. " + (f"Gemini şu an molada, {mola[11:16]} gibi başlarım." if simdi().isoformat() < mola else "Birkaç dakika sürebilir."))
    elif yazi in ("/start", "/yardim"):
        soyle("Her sabah konu öneririm, seçtiğini hazırlayıp onayına gönderirim. Yazamazsam sebebini söyler, başka konu seçtiririm. Onayladığın postlardan her gün 1 tanesini " + AYAR["paylasim_saati"] + "'da paylaşırım. Kendi konun için: /konu <konu>. Yeni tarama: /tara. Bekleyenler: /durum. Değiştirmek için ✏️ Değiştir'e bas ya da posta yanıt yaz. Bilgisayarda üretilecek görseller: /gorseller. Claude'a şema çizdir: /sema <ne çizilsin>")


# ---------------------------------------------------------------- adımlar
def arsiv(d: dict) -> None:
    if d.get("arsiv_bitti") == AYAR["tarama"]["instagram"]:
        return
    havuz = havuz_oku()
    once = json.dumps(havuz)
    biten = tara.arsiv_adim(havuz)
    if json.dumps(havuz) != once:
        havuz_yaz(havuz)
    if biten:
        soyle("📚 Arşiv taraması bitti. " + "; ".join(biten) + f". Havuzda {len(havuz['gonderi'])} gönderi var.")
    if all(havuz["hesap"].get(a, {}).get("bitti") for a in AYAR["tarama"]["instagram"]):
        d["arsiv_bitti"] = list(AYAR["tarama"]["instagram"])


def konu_oner(d: dict) -> None:
    bugun = simdi()
    gun = bugun.date().isoformat()
    stok = sum(p["durum"] in ("bekliyor", "onayli") for p in d["postlar"].values()) + sum(k["durum"] == "sirada" for k in d["konular"])
    if not d.pop("tara_simdi", False) and (d["son_konu"] == gun or bugun.hour < AYAR["konu_saati"] or stok >= AYAR["stok_siniri"]):
        return
    d["gorulen"] = {k: v for k, v in d.get("gorulen", {}).items() if v >= (bugun - dt.timedelta(days=180)).date().isoformat()}
    havuz = havuz_oku()
    bulgular, bozuk = tara.hepsi(d["gorulen"], havuz)
    havuz_yaz(havuz)
    yapilan = AYAR["yapilan_videolar"] + AYAR["yapilan_postlar"] + [p["konu"] for p in d["postlar"].values()] + [k["konu"] for k in d["konular"]]
    konular = metin.konu_oner(list(dict.fromkeys(yapilan)), bulgular, AYAR["konu_adet"])
    if not konular:
        d["son_konu"] = gun
        return soyle(f"Bugün taramadan konu çıkmadı ({len(bulgular)} bulgu" + (f"; okunamayan: {', '.join(bozuk)}" if bozuk else "") + "). Tekrar denemek için /tara")
    d["oneriler"] = {}
    for k in konular:
        d["sayac"] += 1
        d["oneriler"][str(d["sayac"])] = {"konu": k["konu"][:200], "pmid": [k["makale"]["pmid"]]}
        for b in k["dayanak"]:
            d["gorulen"][b["kimlik"]] = bugun.date().isoformat()
    d["son_konu"] = gun
    durum_yaz(d)
    soyle(f"💪 Bugünün post konuları. En çok {AYAR['gunluk_secim']} tanesini seç:\n\n" + "\n\n".join(
        f"{i}. {k['konu']}\n{k['neden']}\n" + (f"↪️ Daha önce: {k['benzer']}. Bunun farkı: {k['farki']}\n" if k.get("benzer") else "") + f"Püf noktası: {k['puf']}\n🔬 {k['makale']['kaynak']}\n  {k['makale']['adres']}\n" + "\n".join(f"• {b['tur']}, {b['kim']} ({b['olcu']})\n  {b['adres']}" for b in k["dayanak"])
        for i, k in enumerate(konular, 1)) + (f"\n\nOkunamayan: {', '.join(bozuk)}" if bozuk else ""),
          [[{"text": f"{i}. konu", "callback_data": f"konu:{no}"}] for i, no in enumerate(d["oneriler"], 1)])
    d["sectir_gun"] = gun                                  # liste gerçekten gidince; gitmediyse konu_sectir düğmeleri yollar


def oto_iptal(d: dict) -> None:
    """Botun kullanıcıya sormadan seçtiği konu (23.12.2026'daki kısa deneme) düşer; yerine konu seçtirilir."""
    for k in [k for k in d["konular"] if k.pop("oto", None) and k["durum"] in ("sirada", "hazir")]:
        k["durum"] = "olmadi"
        for p in d["postlar"].values():
            if p["konu"] == k["konu"] and p["durum"] == "bekliyor":
                p["durum"] = "gecildi"
        d["sectir"] = f"Kendi seçtiğim konuyu iptal ettim: {k['konu']}. "


def kapanis_onar(d: dict) -> None:
    """Onay bekleyen postun son kartı eski yarım laflı biçimdeyse (kullanıcı 23.12.2026: anlaşılmıyor) bot onu kendisi yeniden yazar."""
    for no, p in d["postlar"].items():
        son = (p.get("post", {}).get("kartlar") or [{}])[-1]
        if p["durum"] == "bekliyor" and not p.get("eski") and son.get("tur") == "kapanis" and not son.get("baslik"):
            p["durum"] = "duzeltiliyor"
            d["konular"].insert(0, {"konu": p["konu"], "pmid": p.get("pmid", []), "gun": "", "durum": "sirada", "deneme": 0, "eski": no, "eski_durum": "bekliyor",
                                    "not": f"Yalnız son kartı ({len(p['post']['kartlar'])}. kart) değiştir: baslik alanını doldur (postun sorusunun cevabı), satirlar yarım laf yerine 3 tam cümle olsun; öbür kartlardaki bilgiyi özetlesin, yeni bilgi ekleme."})
            return soyle(f"Post {no}'in son sayfası anlaşılmıyordu, tam cümlelerle yeniden yazıyorum. Yeni halini göndereceğim.")


def konu_sectir(d: dict) -> None:
    """Konuyu kullanıcı seçer. Elde iş yokken ya da seçilen konu yazılamayınca kalan konuları düğmeyle yollar; konu kalmadıysa yeniden tarar."""
    t, gun = simdi(), simdi().date().isoformat()
    sebep = d.get("sectir", "")
    bos = not (any(p["durum"] in ("bekliyor", "onayli", "duzeltiliyor") for p in d["postlar"].values()) or any(k["durum"] == "sirada" for k in d["konular"]))
    hatirlat = f"{t:%H:%M}" >= AYAR["konu_hatirlat"] and d.get("sectir_hatirlat") != gun
    if not sebep and not (bos and AYAR["konu_saati"] <= t.hour < 22 and d["son_paylasim"] != gun and (d.get("sectir_gun") != gun or hatirlat)):
        return
    if not d["oneriler"]:
        n = d["ek_tarama"][1] if d.get("ek_tarama", ["", 0])[0] == gun else 0
        if n >= AYAR["ek_tarama"]:
            d.pop("sectir", None)
            if sebep:
                soyle(sebep + "Bugünlük yeni konu kalmadı. Kendi konunu /konu <konu> yazarak verebilir ya da /tara diyebilirsin.")
            return
        if sebep:
            soyle(sebep + "Listede başka konu kalmadı, yeniden tarıyorum. Bulduklarımı birazdan gönderirim.")
        d.pop("sectir", None)
        d["ek_tarama"], d["tara_simdi"] = [gun, n + 1], True
        durum_yaz(d)
        konu_oner(d)
        return
    soyle((sebep or "🗓️ Sıradaki post için konu seçmedin. ") + "Hangi konuyu hazırlayayım?",
          [[{"text": o["konu"][:60], "callback_data": f"konu:{no}"}] for no, o in d["oneriler"].items()] + [[{"text": "🔄 Yeni konular bul", "callback_data": "tara:1"}]])
    d.pop("sectir", None)
    d["sectir_gun"] = gun
    if f"{t:%H:%M}" >= AYAR["konu_hatirlat"]:
        d["sectir_hatirlat"] = gun
    durum_yaz(d)


def aksam_kontrol(d: dict) -> None:
    """Son hazırlık saatinde günde bir kez: onay bekleyen var mı, hiç post yoksa neden yok."""
    t, gun = simdi(), simdi().date().isoformat()
    if f"{t:%H:%M}" < AYAR["son_hazirlik"] or t.weekday() not in AYAR["paylasim_gunleri"] or d.get("hatirlatma") == gun or d["son_paylasim"] == gun:
        return
    if any(p["durum"] == "onayli" for p in d["postlar"].values()):
        return
    d["hatirlatma"] = gun
    bek = [i for i, p in d["postlar"].items() if p["durum"] == "bekliyor"]
    if bek:
        return soyle(f"⏰ Post {bek[0]} onayını bekliyor: {d['postlar'][bek[0]]['konu']}\nOnaylarsan {AYAR['paylasim_saati']}'da paylaşırım; daha geç onaylarsan onaydan hemen sonra.")
    son = next((k for k in reversed(d["konular"]) if k["durum"] in ("sirada", "olmadi")), None)
    soyle("⏰ Bugünkü post henüz hazır değil. " + (f"Üzerinde olduğum konu: {son['konu']}." if son and son["durum"] == "sirada" else f"Son denediğim konu olmadı: {son['konu']}." if son else "Konu seçmeni bekliyorum.") + (" Hazır olunca gönderirim." if son and son["durum"] == "sirada" else " Listeden bir konu seçersen hemen hazırlarım; liste için /tara."))


def post_hazirla(d: dict) -> None:
    k = next((k for k in d["konular"] if k["durum"] == "sirada"), None)
    if not k:
        return
    k["deneme"] += 1
    durum_yaz(d)
    try:
        eski = d["postlar"].get(k.get("eski", ""), {}).get("post")
        post = metin.yaz(k["konu"], k.get("not", ""), eski, k.get("pmid"))
        d["sayac"] += 1
        pid = str(d["sayac"])
        yollar = cizim.ciz(post, CIKTI / pid)
        for y in yollar:
            dosya_yaz(f"postlar/{pid}/{y.name}", y.read_bytes())
    except GeminiYok:
        k["deneme"] -= 1                                   # konu sırada kalsın
        raise
    except Exception as e:  # noqa: BLE001
        print("  ! hazırlanamadı:", e)
        if k.get("eski") and (isinstance(e, metin.Yapilamadi) or k["deneme"] >= 2):
            k["durum"] = "olmadi"
            d["postlar"][k["eski"]]["durum"] = k.get("eski_durum", "bekliyor")
            soyle(f"Post {k['eski']} için bu değişikliği yapamadım: {str(e)[:400]}\nEski hali duruyor" + (", onayı da geçerli." if k.get("eski_durum") == "onayli" else "; yukarıdaki düğmeleri hâlâ çalışıyor.") + " Bu mesaja yanıt yazıp başka türlü isteyebilirsin.")
        elif isinstance(e, metin.KonuOlmaz) or k["deneme"] >= 2:
            k["durum"] = "olmadi"
            d["sectir"] = f"❌ Bu konuyu yazamadım: {k['konu']}\nSebep: {str(e)[:300]}\n\n"   # konu_sectir aynı turda yenisini seçtirir
        durum_yaz(d)
        return
    k["durum"], k["post"] = "hazir", pid
    p = d["postlar"][pid] = {"konu": k["konu"], "pmid": k.get("pmid", []), "durum": "bekliyor", "post": post, "kart": len(yollar), "tarih": simdi().date().isoformat(), "gosterildi": False}
    if k.get("eski"):
        d["postlar"][k["eski"]]["durum"] = "gecildi"       # yeni hali hazır, eskisi artık onaylanamaz
        p.update(eski=k["eski"], degisiklik=str(post.get("degisiklik") or "")[:400], yapilamadi=str(post.get("yapilamadi") or "")[:400])
    s = next((x for x in post["kartlar"] if x.get("tur") == "sema"), None)
    istek = [post["eksik_gorsel"].strip()] if str(post.get("eksik_gorsel") or "").strip() else []
    if post.get("sema_notu"):
        istek.append(f"{post['sema_istek']} (Claude GitHub'da çizemedi: {post['sema_notu']})")
    elif s:
        istek = []                                         # Claude şemayı çizdi, ihtiyaç kapandı
    if istek:
        p["gorsel_no"], p["gorsel_istek"] = f"G{pid}", "; ".join(istek)[:900]
        d.setdefault("gorsel_istekleri", {})[p["gorsel_no"]] = {"post": pid, "konu": k["konu"], "istek": p["gorsel_istek"], "gun": p["tarih"]}
    durum_yaz(d)


def goster(d: dict) -> None:
    """Hazırlanan postu onaya gönderir; Telegram hata verirse sonraki çalışmada yeniden dener."""
    for pid, p in d["postlar"].items():
        if p["durum"] == "bekliyor" and not p.get("gosterildi"):
            onaya_gonder(pid, p, _kartlar(pid, p))
            p["gosterildi"] = True
            durum_yaz(d)


def _kartlar(pid: str, p: dict) -> list[Path]:
    out = []
    for i in range(1, p["kart"] + 1):
        y = CIKTI / pid / f"kart_{i:02d}.jpg"
        if not y.exists():
            v = dosya_oku(f"postlar/{pid}/{y.name}")
            if v is None:
                raise RuntimeError(f"kart dosyası yok: {pid}/{y.name}")
            y.parent.mkdir(parents=True, exist_ok=True)
            y.write_bytes(v)
        out.append(y)
    return out


def teslim(d: dict, pid: str) -> None:
    """Otomatik paylaşım kapalı: tam kalite dosyalar + açıklama, elle paylaşmak için."""
    p = d["postlar"][pid]
    album(_kartlar(pid, p), belge=True)
    soyle("Onaylandı. Kartlar yukarıda, açıklama aşağıda; elle paylaşabilirsin.")
    soyle(p["post"]["aciklama"])
    p["durum"] = "teslim"


def ig(method: str, yol: str, **veri) -> dict:
    r = requests.request(method, f"{AYAR['ig_api']}/{yol}", timeout=90, headers={"Authorization": f"Bearer {os.environ['IG_ACCESS_TOKEN']}"},
                         **({"params": veri} if method == "GET" else {"data": veri}))
    if not r.ok:
        raise RuntimeError(f"Instagram {r.status_code}: {r.text[:250]}")
    return r.json()


def _bekle(cid: str) -> None:
    for _ in range(40):
        s = ig("GET", cid, fields="status_code").get("status_code")
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram görseli işleyemedi ({s})")
        time.sleep(5)
    raise RuntimeError("Instagram görseli zamanında işlemedi")


def paylas(d: dict) -> None:
    for pid, p in d["postlar"].items():
        if p["durum"] == "paylasiliyor":                   # önceki çalışma yayın anında kesilmiş
            p["durum"] = "belirsiz"
            durum_yaz(d)
            soyle(f"⚠️ Post {pid} paylaşılırken iş kesildi. Hesaba bak: çıkmadıysa bana söyle, kendiliğinden tekrar denemem.")
    if not AYAR["paylasim_acik"]:
        for pid, p in d["postlar"].items():
            if p["durum"] == "onayli":
                teslim(d, pid)
                durum_yaz(d)
        return
    t = simdi()
    if (t.weekday() not in AYAR["paylasim_gunleri"] or f"{t:%H:%M}" < AYAR["paylasim_saati"]
            or d["son_paylasim"] == t.date().isoformat()):
        return
    pid = next((i for i, p in d["postlar"].items() if p["durum"] == "onayli"), None)
    if not pid:
        return
    p, uid = d["postlar"][pid], os.environ["IG_USER_ID"]
    ad = ig("GET", uid, fields="username").get("username")
    if ad != AYAR["hesap"]:
        raise RuntimeError(f"Anahtar yanlış hesaba ait: {ad}")
    adresler = [dosya_yaz(f"postlar/{pid}/{y.name}", y.read_bytes()) for y in _kartlar(pid, p)]
    cocuk = [ig("POST", f"{uid}/media", image_url=a, is_carousel_item="true")["id"] for a in adresler]
    for c in cocuk:
        _bekle(c)
    ana = ig("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(cocuk), caption=p["post"]["aciklama"])["id"]
    _bekle(ana)
    p["durum"], d["son_paylasim"] = "paylasiliyor", t.date().isoformat()
    durum_yaz(d)                                           # yayından ÖNCE kaydet: kesilirse ikinci kez paylaşılmaz
    p["ig_id"] = ig("POST", f"{uid}/media_publish", creation_id=ana)["id"]
    p["durum"] = "paylasildi"
    durum_yaz(d)
    soyle(f"✅ Paylaşıldı: {p['konu']}")


def main() -> int:
    d, hata = durum_oku(), 0
    ortak.DOLU.update(d.get("gemini_dolu", {}))
    ortak.SAYAC["kaydir"] = 2 * d.get("gemini_ust_uste", 0)
    bekliyor = simdi().isoformat() < d.get("gemini_bekle", "")
    if d.get("ara") and not bekliyor:                      # yarım kalan işin cevapları: kaldığı yerden sür
        ortak.ARA.update(json.loads(dosya_oku("ara.json") or b"{}"))
        d["ara"] = False
    for ad, f in (("telegram", telegram_oku), ("iptal", oto_iptal), ("kapanış", kapanis_onar), ("arşiv", arsiv), ("konu", konu_oner), ("post", post_hazirla), ("seçim", konu_sectir), ("onay", goster), ("akşam", aksam_kontrol), ("paylaşım", paylas)):
        if (ad in ("konu", "post") or ad == "seçim" and not d["oneriler"]) and simdi().isoformat() < d.get("gemini_bekle", ""):
            continue
        try:
            f(d)
        except Exception as e:  # noqa: BLE001
            hata = 1
            print(f"  ! {ad}: {type(e).__name__}: {e}")
            bugun = simdi().date().isoformat()
            if isinstance(e, GeminiYok):
                if ad in ("konu", "seçim"):
                    d["tara_simdi"] = True                 # yarım kalan tarama unutulmasın
                d["gemini_ust_uste"] = 1 if ortak.SAYAC["cevap"] else d.get("gemini_ust_uste", 0) + 1
                ara = dt.timedelta(minutes=(30, 60, 120)[min(d["gemini_ust_uste"], 3) - 1])      # hata sürdükçe ara uzar
                d["gemini_bekle"] = (dt.datetime.fromisoformat(ortak.hak_acilis()).astimezone(simdi().tzinfo) if e.bitti else simdi() + ara).isoformat()
                dosya_yaz("ara.json", json.dumps(ortak.ARA, ensure_ascii=False).encode())
                d["ara"] = True
            haber = d["hata_haber"] if isinstance(d.get("hata_haber"), dict) else {}
            if haber.get(ad) != bugun:                     # aynı adımın hatası günde bir kez haber verilir
                d["hata_haber"] = {**haber, ad: bugun}
                try:
                    soyle(f"⏳ {str(e)[:200]}. Darlamıyorum: saat {d['gemini_bekle'][11:16]} gibi kaldığım yerden sürerim." if isinstance(e, GeminiYok)
                          else f"⚠️ Bot hatası ({ad}): {str(e)[:300]}")
                except Exception:  # noqa: BLE001
                    pass
    if ortak.SAYAC["cevap"] and not d.get("ara"):
        d["gemini_ust_uste"] = 0
    d["gemini_dolu"] = {m: t for m, t in ortak.DOLU.items() if t > ortak._utc().isoformat()}
    durum_yaz(d)
    return hata


def nobet(sure: float = 300 * 60, ara: float = 15 * 60) -> None:
    """GitHub zamanlayıcısı güvenilmez: iş ~5 saat açık kalır; 15 dakikada bir ya da Telegram'dan mesaj gelince botu çalıştırır.
    Her tur ayrı süreçtir ve güncel kodu çeker. İş bitince post.yml yenisini başlatır."""
    bitis, sonraki = time.time() + sure, 0.0
    while time.time() < bitis:
        try:
            yeni = time.time() < sonraki and tg("getUpdates", offset=durum_oku()["offset"], timeout=50, allowed_updates=["message", "callback_query"])["result"]
        except Exception as e:  # noqa: BLE001
            print("  ! nöbet:", type(e).__name__, flush=True)
            time.sleep(60)
            continue
        if not yeni and time.time() < sonraki:
            continue
        print(f"--- {simdi():%d.%m %H:%M} {'mesaj geldi' if yeni else 'düzenli tur'}", flush=True)
        subprocess.run("git fetch -q origin main && git reset -q --hard origin/main", shell=True, cwd=KOK)
        try:
            subprocess.run([sys.executable, str(KOK / "bot.py")], cwd=KOK, timeout=40 * 60)
        except subprocess.TimeoutExpired:
            print("  ! tur 40 dakikada bitmedi, sıradakine geçildi", flush=True)
        if yeni:
            time.sleep(5)                                  # bot mesajı okuyamadıysa boşa hızlı dönme
        t = simdi()
        sa, dk = map(int, AYAR["paylasim_saati"].split(":"))
        kalan = (t.replace(hour=sa, minute=dk, second=5) - t).total_seconds()
        sonraki = time.time() + (kalan if 0 < kalan < ara else ara)      # paylaşım saatinde tam vaktinde uyan


if __name__ == "__main__":
    raise SystemExit(nobet() if "nobet" in sys.argv[1:] else main())
