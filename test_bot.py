"""Ağa çıkmadan akış testi: python test_bot.py"""
import copy, datetime as dt, json, os, sys, tempfile
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
os.environ.update(TELEGRAM_BOT_TOKEN="x", TELEGRAM_CHAT_ID="1", IG_USER_ID="9", IG_ACCESS_TOKEN="x", YEREL_VERI=tempfile.mkdtemp())
os.environ.pop("GH_TOKEN", None); os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)   # test gerçek Claude'a gitmesin
import bot, metin, ortak, tara
ortak.AYAR["konu_adet"] = 3; ortak.AYAR["paylasim_acik"] = False                      # önce teslim yolu, aşağıda paylaşım yolu sınanır
bot.CIKTI = Path(tempfile.mkdtemp())
AN = [dt.datetime(2026, 12, 28, 10)]                       # pazartesi
bot.simdi = lambda: AN[0]
ORNEK = json.loads((ortak.KOK / "postlar/ornek-barfiks/post.json").read_text(encoding="utf-8"))
ORNEK["aciklama"] = "deneme"
ORNEK["kartlar"][-1].update(baslik="Barfikse omzunu indirerek başla", satirlar=["Önce omuzlarını aşağı indir.", "Sonra dirseklerini beline doğru çek.", "İnerken kendini bırakma, yavaş in."])
BUL = [{"no": i, "kimlik": f"pm:{i}", "tur": "makale", "baslik": "b", "kim": "k", "olcu": "2026", "kat": 0, "adres": f"https://ornek/{i}"} for i in (1, 2, 3)]
HEPSI = tara.hepsi
ARSIV = tara.arsiv_adim
tara.arsiv_adim = lambda h: []
tara.hepsi = lambda g, h: ([b for b in BUL if b["kimlik"] not in g], ["@bozuk"])
metin.gemini = lambda s, hafif=False: {"konular": [{"konu": "uydurma", "puf": "p", "bulgular": [99]}, {"konu": "uydurma", "puf": "", "bulgular": [1]}, {"konu": "uydurma", "puf": "p", "bulgular": [1], "benzer": "barfiks"}] + [{"konu": "uydurma2" if i == 0 else f"konu{i}", "neden": "n", "puf": "p", "bulgular": [i or 1]} for i in (0, 1, 2, 3)]}
YAZILAN, PM = [], []
GERCEK_YAZ = metin.yaz
GERCEK_DAYANAK = metin.dayanak_bul
metin.dayanak_bul = lambda k, p, i: None if k == "uydurma2" else {"pmid": i[0], "kaynak": "Y (2026)", "adres": "https://ornek/pm"}
metin.yaz = lambda k, n="", e=None, pmidler=None: PM.append(pmidler) or YAZILAN.append((k, n, bool(e))) or copy.deepcopy(ORNEK)
KUYRUK, GIDEN, IG, HATA, uid = [], [], [], {}, [0]
def tg(method, dosyalar=None, **v):
    if method in HATA: HATA.pop(method); raise RuntimeError("yapay hata")
    GIDEN.append((method, v))
    if method == "getUpdates": return {"result": [u for u in KUYRUK if u["update_id"] >= v["offset"]]}
    return {}
def ig(m, yol, **v):
    IG.append((m, yol, v))
    if yol.endswith("media_publish") and "yayin" in HATA: raise KeyboardInterrupt
    return {"username": HESAP[0], "id": str(len(IG)), "status_code": "FINISHED"}
GERCEK_TG = bot.tg
HESAP = ["trainlabtr"]; bot.tg, bot.ig = tg, ig
def gelen(data=None, text=None, chat=1):
    uid[0] += 1; m = {"chat": {"id": chat}}
    KUYRUK.append({"update_id": uid[0], **({"callback_query": {"id": "q", "data": data, "message": m}} if data else {"message": {**m, "text": text}})})
D = ortak.durum_oku
def yayin(): return sum(y.endswith("media_publish") for _, y, _ in IG)
def kontrol(ad, ok): print(("GEÇTİ " if ok else "KALDI ") + ad); assert ok, ad

bot.main(); o = list(D()["oneriler"]); kontrol("sabah 3 konu önerildi", len(o) == 3)
kontrol("kaynaksız öneri elendi", all(not x["konu"].startswith("uydurma") for x in D()["oneriler"].values()))
kontrol("mesajda kaynak bağlantısı ve okunamayan hesap var", any("https://ornek/1" in v.get("text", "") and "@bozuk" in v["text"] for _, v in GIDEN))
gelen(f"konu:{o[0]}", chat=666); bot.main(); kontrol("yabancı sohbet yok sayıldı", not D()["konular"])
for x in o: gelen(f"konu:{x}")
HATA["sendMediaGroup"] = 1; bot.main(); d = D()
kontrol("günde en çok 2 konu", len(d["konular"]) == 2)
p1 = list(d["postlar"])[0]; kontrol("Telegram hatasında onay kaybolmadı", not d["postlar"][p1]["gosterildi"])
bot.main(); d = D(); p2 = list(d["postlar"])[1]; kontrol("taranan makale metne gitti", PM[0] == ["1"]); kontrol("sonraki çalışmada gösterildi", d["postlar"][p1]["gosterildi"])
kontrol("onaysız paylaşım yok", yayin() == 0)
gelen(f"onay:{p1}"); bot.main(); kontrol("paylaşım kapalıyken dosya teslimi", D()["postlar"][p1]["durum"] == "teslim" and yayin() == 0)
gelen(f"duzelt:{p2}"); gelen(text="kapağı kısalt"); bot.main(); d = D(); p3 = list(d["postlar"])[-1]
kontrol("düzeltme notu + eski sürüm gitti", YAZILAN[-1][1:] == ("kapağı kısalt", True) and d["postlar"][p2]["durum"] == "gecildi")
gelen(f"onay:{p2}"); bot.main(); kontrol("eski sürüm onaylanamaz", D()["postlar"][p2]["durum"] == "gecildi")
ortak.AYAR["paylasim_acik"] = True
gelen(f"onay:{p3}"); bot.main(); kontrol("20:30 öncesi paylaşmadı", yayin() == 0)
AN[0] = dt.datetime(2026, 12, 29, 20, 35); HESAP[0] = "baskahesap"; kod = bot.main()
kontrol("yanlış hesapta durdu", yayin() == 0 and kod == 1 and D()["postlar"][p3]["durum"] == "onayli")
HESAP[0] = "trainlabtr"; bot.main(); bot.main(); kontrol("salı 20:30 bir kez paylaştı", yayin() == 1 and D()["postlar"][p3]["durum"] == "paylasildi")
gelen(text="/konu x"); bot.main(); p4 = list(D()["postlar"])[-1]; gelen(f"onay:{p4}"); AN[0] = dt.datetime(2027, 1, 1, 20, 35); HATA["yayin"] = 1
try: bot.main()
except KeyboardInterrupt: pass
HATA.clear(); n = yayin(); bot.main(); kontrol("yarıda kesilen paylaşım tekrar denenmedi", yayin() == n and D()["postlar"][p4]["durum"] == "belirsiz")
K = {"1": {"ozet": "Kipping pull-ups showed 25% lower muscle activity than strict pull-ups in trained men."}}
i = {"iddia": "a", "pmid": "1", "alinti": K["1"]["ozet"]}; P = copy.deepcopy(ORNEK); P["iddialar"] = [i]
kontrol("doğru alıntı geçti", metin.denetle(P, K) == [])
P["iddialar"] = [{**i, "alinti": "Kipping pull-ups doubled the muscle growth of trained men."}]; kontrol("uydurma alıntı yakalandı", metin.denetle(P, K) != [])
P["iddialar"] = [i]; P["aciklama"] = "Kaslar %40 daha az çalışıyor"; kontrol("uydurma yüzde yakalandı", metin.denetle(P, K) != [])
P["aciklama"] = "x"; P["kartlar"][1]["neden"] = "çok uzun metin " * 60; kontrol("taşan kart yakalandı", metin.denetle(P, K) != [])
gelen(text="/tara"); bot.main(); kontrol("aynı bulgu ikinci kez önerilmedi", "konu çıkmadı" in GIDEN[-1][1].get("text", ""))
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; del P["kartlar"][2]["etiket"]; kontrol("eksik alan yakalandı", metin.denetle(P, K) != [])
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; P["aciklama"] = "Kaslar yaslanınca"; kontrol("kaslar kelimesi yasaklı sayılmadı", metin.denetle(P, K) == [])
P["aciklama"] = "Bunu asla yapma"; kontrol("asla yakalandı", metin.denetle(P, K) != [])
P["aciklama"] = "Setler arası 3-5 dakika dinlen"; kontrol("kaynaksız süre önerisi yakalandı", metin.denetle(P, K) != [])
P["aciklama"] = "x"; kontrol("ana makale şartı", metin.denetle(P, K, ["77"]) != [] and metin.denetle(P, K, ["1"]) == [])
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; P["kartlar"][1]["gorsel_dene"] = P["kartlar"][1]["gorsel_olan"]; kontrol("iki tarafta aynı çizim yakalandı", any("aynı görsel" in x for x in metin.denetle(P, K)))
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; P["kartlar"][0]["gorsel"] = "simge_uyku"; kontrol("kapakta simge geçti", metin.denetle(P, K) == [])
P["kartlar"][1]["gorsel_dene"] = "simge_uyku"; kontrol("kartta simge yakalandı", any("SİMGE" in x for x in metin.denetle(P, K)))
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; P["kartlar"][1].update(gorsel_olan="bench_press_yan_1_yukari", gorsel_dene="leg_extension_yan_2_acik"); kontrol("farklı hareket yakalandı", any("farklı hareket" in x for x in metin.denetle(P, K)))
P["kartlar"][1].update(gorsel_olan="lunge_yan_1_bas", gorsel_dene="lunge_yan_2_son"); kontrol("hareketin başı hata diye gösterilemedi", any("gerçek bir hata değil" in x for x in metin.denetle(P, K)))
def kart(**k): P["kartlar"][1] = {"etiket": "a", "baslik": "Aşağıda bekle", "metin": "Kalçanı geriye iterek in.", **k}; return metin.denetle(P, K)
kontrol("hareket kartı geçti", kart(tur="hareket", puf="Topuğun yerde kalsın.", gorsel_1="squat_yan_1_bas", gorsel_2="squat_yan_3_derin") == [])
kontrol("hareket kartında farklı açı yakalandı", kart(tur="hareket", puf="x", gorsel_1="squat_yan_1_bas", gorsel_2="squat_on_3_derin") != [])
metin.gorsel_onar(P); kontrol("bozuk hareket kartı metni koruyup onarıldı", metin.denetle(P, K) == [] and P["kartlar"][1]["tur"] == "madde")
kontrol("foto kartı geçti, simge yakalandı", kart(tur="foto", gorsel="uyku_yan_yatarak") == [] and kart(tur="foto", gorsel="simge_uyku") != [])
for ad, g in bot.cizim.GORSELLER.items():                  # her fotoğraf her kutuya çizilebiliyor
    assert (ortak.KOK / "gorseller" / f"{ad}.jpg").exists() or (ortak.KOK / "gorseller" / f"{ad}.png").exists(), ad
    if g.get("foto"): bot.cizim.foto(ad, 0, 0, 450, 467) if len(ad) % 2 else bot.cizim.foto(ad, 0, 0, 1080, 700, alt=.1)
    assert all(b in bot.cizim.GORSELLER for b in g.get("dene", [])), ad
kontrol("bütün görseller yerinde", True)
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; P["kartlar"][2] = {"tur": "anatomi", "etiket": "a", "baslik": "Sinir", "gorsel": "anatomi_lat", "metin": "beyin"}; kontrol("ilgisiz anatomi yakalandı", any("ilgisiz" in x for x in metin.denetle(P, K)))
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]
for ad, g in bot.cizim.GORSELLER.items():                  # her kas çizimi kendi adıyla kabul edilir, karta sığar
    if ad.startswith("anatomi_"):
        x = kart(tur="anatomi", etiket="a", baslik=g["etiket"]["yazi"], gorsel=ad, metin="Turuncu yer.")
        assert x == [], (ad, x)
kontrol("bütün kas çizimleri kendi kasıyla geçti", sum(a.startswith("anatomi_") for a in bot.cizim.GORSELLER) >= 29)
kontrol("yanlış kas çizimi yakalandı", any("ilgisiz" in x for x in kart(tur="anatomi", etiket="a", baslik="Baldır", gorsel="anatomi_gogus", metin="Koşarken iter.")))
import datetime as _dt
class G(_dt.date):
    n = 0
    @classmethod
    def today(c): return c(2027, 1, 1) + _dt.timedelta(G.n)
class M: date = G
eski_dt, tara.datetime = tara.datetime, M
for havuzu, kac in (("makale_sorgulari", 4), ("populer_aramalar", 4)):
    top = set()
    for G.n in range(4): top |= set(tara.gunun(tara.T[havuzu], kac))
    kontrol(f"{havuzu}: 4 günde bütün havuz döndü", top == set(tara.T[havuzu]))
tara.datetime = eski_dt
# arşiv: 2.800 gönderi, sayfa sayfa; eski dönemin yıldızı da havuza girmeli
tara.time.sleep = lambda s: None
def sayfa(ad, imlec=""):
    b = int(imlec or 0); CAGRI.append(b)
    if KES and b == 500: KES.pop(); raise RuntimeError("kota")
    v = [{"id": f"{ad}{n}", "caption": f"yazı {n}", "like_count": (10000 - 3 * n) // (1 if n % 100 else 1) * (5 if n == 2777 or n == 3 else 1),
          "comments_count": 0, "media_type": "CAROUSEL_ALBUM", "permalink": f"https://ornek/{n}", "timestamp": "2019-01-01"} for n in range(b, min(b + 50, 2800))]
    return v, str(b + 50) if b + 50 < 2800 else ""
CAGRI, KES = [], [1]; tara._ig_sayfa = sayfa; ortak.AYAR["tarama"]["instagram"] = ["a"]
h, tur = {"hesap": {}, "gonderi": {}}, 0
while not h["hesap"].get("a", {}).get("bitti"): ARSIV(h); tur += 1
kontrol(f"arşivin 2.800 gönderisi okundu ({tur} çalışmada, kota hatasından sonra kaldığı yerden)", h["hesap"]["a"]["okunan"] == 2800)
kontrol("eski ve yeni yıldızlar havuzda, sıradanlar değil", set(h["gonderi"]) == {"ig:a3", "ig:a2777"})
b, _ = tara.instagram({"ig:a3": "x"}, h); kontrol("önerilen gönderi tekrar gelmiyor, eskisi geliyor", [x["kimlik"] for x in b] == ["ig:a2777"])
metin.pubmed = lambda s, adet=5, ek=None: {"1": {**K["1"], "baslik": "b", "yazar": "Y", "yil": "2026", "dergi": "D"}}
def cevap(**c): metin.gemini = lambda s, hafif=False: {"sorgular": ["x"]} if "sorgusu yaz" in s else c
cevap(destek=True, pmid="1", alinti=K["1"]["ozet"]); kontrol("dayanaklı konu geçti", GERCEK_DAYANAK("k", "p", []) is not None)
cevap(destek=True, pmid="1", alinti="This sentence is not in the abstract at all, invented."); kontrol("uydurma dayanak elendi", GERCEK_DAYANAK("k", "p", []) is None)
cevap(destek=False, pmid="1", alinti=K["1"]["ozet"]); kontrol("desteklenmeyen konu elendi", GERCEK_DAYANAK("k", "p", []) is None)
cevap(vazgec="fark yok")
try: GERCEK_YAZ("k", pmidler=["1"]); kontrol("önerisi olmayan makale durdu", False)
except RuntimeError as e: kontrol("önerisi olmayan makale durdu", "net öneri" in str(e))
O = {"1": {"ozet": "First sentence is here. Heavy loads gave more strength in 21 trials. Last one."}}
Z = {"iddialar": [{"pmid": "1", "cumle": 2}, {"pmid": "1", "cumle": 99}, {"pmid": "9", "cumle": 1, "alinti": "uydurma"}]}
metin.alinti_doldur(Z, O)
kontrol("alıntı numaradan kopyalandı, uydurma silindi", [x["alinti"] for x in Z["iddialar"]] == ["Heavy loads gave more strength in 21 trials.", "", ""])
# her gün 1 post: 3 onaylı post 3 ayrı günde çıkar; onaysız günde yalnız hatırlatma
S = {"sayac": 90, "offset": 10**6, "postlar": {str(n): {"konu": f"k{n}", "durum": "onayli", "post": copy.deepcopy(ORNEK), "kart": len(ORNEK["kartlar"]), "tarih": "", "gosterildi": True} for n in (91, 92, 93)}, "oneriler": {}, "konular": [], "son_konu": "", "son_paylasim": ""}
S["postlar"]["94"] = {**S["postlar"]["93"], "durum": "bekliyor"}
for n in (91, 92, 93, 94, 95):
    bot.cizim.ciz(ORNEK, bot.CIKTI / str(n))
bot.durum_yaz = lambda d: None
once = yayin(); say = []
for g in (4, 5, 6, 7):                                     # pazartesi-perşembe, günde iki çalışma
    for dk in (31, 46):
        AN[0] = dt.datetime(2027, 1, g, 20, dk); bot.paylas(S)
    say.append(yayin() - once)
kontrol("her gün tam 1 post", say == [1, 2, 3, 3])
kontrol("onaysız post çıkmadı", S["postlar"]["94"]["durum"] == "bekliyor")
# akşam düzeni: 18:00'de haber, 20:30'da paylaşım, geç onay aynı akşam çıkar
def haber(s, dk): AN[0] = dt.datetime(2027, 1, 8, s, dk); n = len(GIDEN); bot.aksam_kontrol(S); return [v["text"] for _, v in GIDEN[n:]]
kontrol("18:00 öncesi susuyor", haber(17, 59) == []); kontrol("18:00'de onay hatırlatıldı", "onayını bekliyor" in haber(18, 1)[0]); kontrol("ikinci kez hatırlatmadı", haber(18, 16) == [])
AN[0] = dt.datetime(2027, 1, 8, 20, 31); once = yayin(); bot.paylas(S); S["postlar"]["94"]["durum"] = "onayli"; AN[0] = dt.datetime(2027, 1, 8, 21, 10); bot.paylas(S); kontrol("21:10'da onaylanan aynı akşam çıktı", yayin() == once + 1)
AN[0] = dt.datetime(2027, 1, 9, 20, 29); S["postlar"]["95"] = {**S["postlar"]["93"], "durum": "onayli"}; bot.paylas(S); kontrol("20:29'da paylaşmadı", yayin() == once + 1)
# konuyu kullanıcı seçer; yazılamayan konu haber verilir, yenisi seçtirilir
def oto(**k): return {"sayac": 5, "offset": 0, "postlar": {}, "oneriler": {"4": {"konu": "ilk", "pmid": ["1"]}, "5": {"konu": "ikinci", "pmid": ["2"]}}, "konular": [], "son_konu": "2027-01-09", "son_paylasim": "", **k}
def sec(O, sa=10):
    AN[0] = dt.datetime(2027, 1, 9, sa); n = len(GIDEN); bot.konu_sectir(O); return [v for _, v in GIDEN[n:]]
def dugme(v): return [x[0]["callback_data"] for x in v["reply_markup"]["inline_keyboard"]]
O = oto(); m = sec(O); kontrol("bot konuyu kendisi seçmedi, sordu", not O["konular"] and dugme(m[0]) == ["konu:4", "konu:5", "tara:1"]); kontrol("sabah ikinci kez sormadı", sec(O) == [])
kontrol("14:00'te bir kez hatırlattı", len(sec(O, 14)) == 1 and sec(O, 15) == []); kontrol("gece sormadı", sec(oto(), 23) == [])
for dr in ("sirada", "hazir"):
    O = oto(konular=[{"konu": "oto", "pmid": ["7"], "oto": "2027-01-09", "durum": dr, "deneme": 1}], postlar={"8": {"konu": "oto", "durum": "bekliyor"}} if dr == "hazir" else {}); bot.oto_iptal(O); m = sec(O)
    kontrol(f"botun seçtiği konu iptal oldu ({dr})", O["konular"][0]["durum"] == "olmadi" and all(p["durum"] == "gecildi" for p in O["postlar"].values()) and "iptal" in m[0]["text"] and dugme(m[0]) == ["konu:4", "konu:5", "tara:1"])
kontrol("iş varken sormadı", sec(oto(postlar={"1": {"durum": "bekliyor", "konu": "x"}})) == [])
YAZ = metin.yaz
def olmaz(hata, deneme=0):
    def f(*a, **k): raise hata
    metin.yaz = f; O = oto(konular=[{"konu": "zor", "pmid": [], "gun": "2027-01-09", "durum": "sirada", "deneme": deneme}]); bot.post_hazirla(O); metin.yaz = YAZ; return O, sec(O)
O, m = olmaz(metin.KonuOlmaz("makale net değil")); kontrol("yazılamayan konu hemen haber verildi, yenisi seçtirildi", "yazamadım: zor" in m[0]["text"] and "makale net değil" in m[0]["text"] and dugme(m[0])[0] == "konu:4")
O, m = olmaz(RuntimeError("x")); kontrol("geçici hatada bir kez daha dener", m == [] and O["konular"][0]["durum"] == "sirada")
O, m = olmaz(RuntimeError("x"), 1); kontrol("ikinci hatada haber verdi", "yazamadım" in m[0]["text"])
O = oto(oneriler={}, sectir="❌ olmadı. "); TARA = bot.konu_oner; CAG = []; bot.konu_oner = lambda d: CAG.append(d.pop("tara_simdi")); m = sec(O); kontrol("konu kalmayınca yeniden taradı", len(CAG) == 1 and "yeniden tarıyorum" in m[0]["text"])
for _ in range(5): O["sectir"] = "❌ "; sec(O)
bot.konu_oner = TARA; kontrol("yeniden tarama günde 3 kez", len(CAG) == 3)
def bas(O, veri): n = len(GIDEN); bot.isle(O, {"callback_query": {"id": "q", "data": veri, "message": {"chat": {"id": 1}}}}); return [v.get("text", "") for y, v in GIDEN[n:] if y == "sendMessage"]
O = oto(postlar={"8": {"durum": "bekliyor", "konu": "x"}}); bas(O, "gec:8"); m = sec(O); kontrol("reddedince yenisi seçtirildi", "Yerine" in m[0]["text"] and "konu:4" in dugme(m[0]))
O = oto(konular=[{"konu": "a", "gun": "2027-01-09", "durum": "olmadi"}] * 2 + [{"konu": "b", "gun": "2027-01-09", "durum": "hazir", "post": "8"}], postlar={"8": {"durum": "gecildi", "konu": "x"}}); bas(O, "konu:4"); kontrol("olmayan ve reddedilen konu günlük sınırı yemedi", O["konular"][-1]["konu"] == "ilk" and O["konular"][-1]["durum"] == "sirada")
kontrol("eski listedeki düğme açıklandı", "listede değil" in bas(O, "konu:99")[0]); bas(O, "tara:1"); kontrol("yeni konu düğmesi taratıyor", O["tara_simdi"] is True)
ONCE = len(GIDEN); S["postlar"] = {str(n): {"konu": "k", "durum": "onayli"} for n in range(5)}; AN[0] = dt.datetime(2027, 1, 8, 10); bot.konu_oner(S)
kontrol("stok doluyken konu önermedi", len(GIDEN) == ONCE)
# uymayan görsel kartı düşürmez, metin aynı kalır
P = copy.deepcopy(ORNEK); P["iddialar"] = [i]; e = dict(P["kartlar"][1]); P["kartlar"][1].update(gorsel_olan="bench_press_yan_1_yukari", gorsel_dene="leg_extension_yan_2_acik")
P["kartlar"][0]["gorsel"] = "yok"; P["kartlar"][-1]["gorsel"] = "simge_uyku"; metin.gorsel_onar(P)
kontrol("uymayan görsel onarıldı", metin.denetle(P, K) == [] and [m["metin"] for m in P["kartlar"][1]["maddeler"]] == [e["neden"], e["dene"]])
P = copy.deepcopy(ORNEK); metin.gorsel_onar(P); kontrol("doğru kartlara dokunulmadı", P == ORNEK)
# her öneride en az 1 antrenman konusu
B = [{"no": 1, "kimlik": "pm:1", "tur": "makale", "baslik": "b", "kim": "k", "olcu": "o"}]
def oneri(*v):
    metin.gemini = lambda s, hafif=False: {"konular": [{"konu": k, "kol": kol, "puf": "p", "bulgular": [1]} for k, kol in v]}
    return [x["konu"] for x in metin.konu_oner([], B)]
kontrol("antrenman konusu garantili", oneri(("g1", "genel"), ("g2", "genel"), ("g3", "genel"), ("uydurma2", "antrenman"), ("a1", "antrenman")) == ["a1", "g1", "g2"])
kontrol("genel bitince antrenmanla tamamlandı", oneri(("g1", "genel"), ("a1", "antrenman"), ("a2", "antrenman")) == ["a1", "g1", "a2"])
metin.gemini = lambda s, hafif=False: SORU.append(s) or {"konular": [{"konu": k, "kol": "antrenman", "puf": "p", "bulgular": [1], "benzer": b, "farki": f} for k, b, f in (("Buz banyosu", "", ""), ("aynı soru", "buz banyosu", ""), ("ayrı nokta", "buz banyosu", "ne zaman girilir"))]}
SORU = []; r = metin.konu_oner(["buz banyosu"], B); kontrol("yapılmış konu elendi, içindeki ayrı nokta geçti", [(x["konu"], x["farki"]) for x in r] == [("ayrı nokta", "ne zaman girilir")])
kontrol("video listesi bota bağlı", len(ortak.AYAR["yapilan_videolar"]) > 55 and "yapilan_videolar" in Path("bot.py").read_text(encoding="utf-8"))
kontrol("antrenman yoksa genelle devam", oneri(("g1", "genel"), ("g2", "genel")) == ["g1", "g2"])
# Gemini hakkı dolunca: konu silinmez, ara gittikçe uzar (30 dk, 1 sa, 2 sa), tek mesaj gider
S = {"sayac": 200, "offset": 10**6, "postlar": {}, "oneriler": {}, "konular": [{"konu": "z", "pmid": [], "gun": "", "durum": "sirada", "deneme": 0}], "son_konu": "2027-01-09", "son_paylasim": ""}
say = []
def bitti(*a, **k): say.append(1); raise ortak.GeminiYok("dolu")
eski_yaz, eski_oku, metin.yaz, bot.durum_oku = metin.yaz, bot.durum_oku, bitti, lambda: S
once = len(GIDEN)
ortak.SAYAC["cevap"] = 0
for dk in (0, 15, 29):
    AN[0] = dt.datetime(2027, 1, 9, 10, dk); bot.main()
kontrol("Gemini dolunca konu sırada kaldı, bir kez denendi", S["konular"][0]["durum"] == "sirada" and S["konular"][0]["deneme"] == 0 and len(say) == 1)
kontrol("tek hata mesajı", sum(m == "sendMessage" for m, _ in GIDEN[once:]) == 1)
for sa, dk in ((10, 31), (11, 0), (11, 30), (11, 32), (13, 30), (13, 33)):
    AN[0] = dt.datetime(2027, 1, 9, sa, dk); bot.main()
kontrol("ara uzayarak yeniden denedi", len(say) == 4 and S["gemini_ust_uste"] == 4)
# gemini(): soru başına en çok 2 istek, hatadan sonra 1 dk ara, günlük hakkı biten modele bir daha sorulmaz, gelen cevap yeniden sorulmaz
class YN:
    def __init__(s, kod, metin="", govde=None): s.status_code, s.ok, s.text, s.g = kod, kod == 200, metin, govde
    def json(s): return {"candidates": [{"content": {"parts": [{"text": json.dumps(s.g)}]}}]}
class SahteIstek:
    RequestException = OSError
    def post(s, url, **k): SORULAN.append(url.split("/models/")[1].split(":")[0]); return YANIT.pop(0)
eski_req, eski_time, UYKU, SORULAN = ortak.requests, ortak.time, [], []
os.environ["GEMINI_API_KEY"] = "x"; ortak.requests = SahteIstek()
ortak.time = type("T", (), {"sleep": staticmethod(UYKU.append), "time": staticmethod(lambda: 1000.0)}); ortak.DOLU.clear(); ortak.ARA.clear(); ortak.SAYAC.update(cevap=0, kaydir=0, son=0.0)
MD = ortak.AYAR["modeller"]
def dene(s):
    try: return ortak.gemini(s)
    except ortak.GeminiYok as e: return e
YANIT = [YN(503)] * 9; e = dene("a"); kontrol("yoğunken en çok 2 istek, arada 1 dk", SORULAN == MD[:2] and UYKU[1] >= 60 and not e.bitti)
SORULAN.clear(); YANIT = [YN(429, "PerDay"), YN(200, govde={"k": 1})]; kontrol("günlük hak bitince sıradaki model", dene("b") == {"k": 1} and SORULAN == MD[:2])
SORULAN.clear(); YANIT = [YN(200, govde={"k": 2})]; kontrol("hakkı biten modele sorulmadı", dene("c") == {"k": 2} and SORULAN == MD[1:2])
SORULAN.clear(); kontrol("aynı soru yeniden sorulmadı", dene("b") == {"k": 1} and SORULAN == [])
YANIT = [YN(429, "PerDay")] * 9; e = dene("d"); SORULAN.clear(); e2 = dene("e"); kontrol("bütün haklar bitince istek yok", e.bitti and e2.bitti and SORULAN == [])
# yarım iş kaldığı yerden: ilk cevap saklanır, sonraki çalışma yalnız eksik soruyu sorar
ortak.DOLU.clear(); ortak.ARA.clear(); SORULAN.clear(); S.update(gemini_bekle="", gemini_ust_uste=0, gemini_dolu={}, ara=False)
def iki(*a, **k): ortak.gemini("s1"); ortak.gemini("s2"); raise RuntimeError("bitti")
metin.yaz = iki; YANIT = [YN(200, govde={"k": 1}), YN(503), YN(503)]
AN[0] = dt.datetime(2027, 1, 9, 15, 0); bot.main(); ortak.ARA.clear(); ilk = len(SORULAN)
YANIT = [YN(200, govde={"k": 2})]; ortak.SAYAC["cevap"] = 0; AN[0] = dt.datetime(2027, 1, 9, 15, 31); bot.main()
kontrol("yarım iş kaldığı yerden sürdü", ilk == 3 and len(SORULAN) == 4 and S["konular"][0]["deneme"] == 1 and S["gemini_ust_uste"] == 0 and not S["ara"])
ortak.requests, ortak.time = eski_req, eski_time; ortak.DOLU.clear(); ortak.ARA.clear()
metin.yaz, bot.durum_oku = eski_yaz, eski_oku
import sema
# değişiklik isteği: yalnız istenen kart değişir, yazı ayarı çizime işler, olmazsa eski post geri gelir
K1 = {"1": {**K["1"], "yazar": "Y", "yil": "2020", "baslik": "b", "dergi": "d", "doi": "", }}
ESKI = copy.deepcopy(ORNEK); ESKI["iddialar"] = [dict(i)]; ESKI["aciklama"] = "eski açıklama\n\nKaynaklar:\n• x\n\n#a"; ESKI["etiketler"] = ["#a"]
eski_g, eski_p, eski_a = metin.gemini, metin.pubmed, metin.anlam_denetimi
ISTEM = []
def model(cevap):
    def g(s, hafif=False):
        if hafif: return {"sorgular": []}
        ISTEM.append(s); return copy.deepcopy(cevap)
    metin.gemini = g
metin.pubmed = lambda q, adet=5, ek=None: K1; metin.anlam_denetimi = lambda p, k: []; OKUR = metin.okur_denetimi; metin.okur_denetimi = lambda p: []
Y = copy.deepcopy(ESKI); Y["kartlar"][0]["alt"] = "Yeni alt yazı"; Y["kartlar"][-1]["metin"] = "izinsiz değişti"; Y["aciklama"] = "izinsiz"; Y.update(degisen=[1], degisiklik="Kapak yazısı değişti")
model(Y); S1 = GERCEK_YAZ("k", "kapağı değiştir", ESKI, ["1"])
kontrol("yalnız istenen kart değişti", S1["kartlar"][0]["alt"] == "Yeni alt yazı" and S1["kartlar"][1:] == ESKI["kartlar"][1:] and S1["aciklama"].startswith("eski açıklama\n\nKaynaklar") and S1["aciklama"].count("Kaynaklar:") == 1 and "İSTEK: kapağı değiştir" in ISTEM[-1])
Y = copy.deepcopy(ESKI); Y.update(degisen=[], stil={"hepsi": {"renk": "yesil", "yazi": "dev"}, "2": {"yazi": "buyuk", "kalin": True}, "x": 1})
model(Y); S2 = GERCEK_YAZ("k", "rengi yeşil yap", ESKI, ["1"]); import cizim
kontrol("yazı ayarı yalnız istenen karta işledi", S2["stil"] == {"hepsi": {"renk": "yesil"}, "2": {"yazi": "buyuk", "kalin": True}} and cizim.ACC not in cizim.kart_svg(S2, 1) and S2["kartlar"] == ESKI["kartlar"] and cizim.STIL == {"olcek": 1.0, "kalin": False})
bot.cizim.ciz(S2, bot.CIKTI / "stil"); bot.cizim.ciz({**ESKI, "stil": {"hepsi": {"renk": "mavi", "yazi": "kucuk"}}}, bot.CIKTI / "stil2"); print("stil klasörü:", bot.CIKTI)
Y = copy.deepcopy(ESKI); Y.update(degisen=[], yapilamadi="Yazı tipi değiştirilemiyor."); model(Y)
try: GERCEK_YAZ("k", "yazı tipini değiştir", ESKI, ["1"]); kontrol("yapılamayan istek söylendi", False)
except metin.Yapilamadi as e: kontrol("yapılamayan istek söylendi", "Yazı tipi" in str(e))
# "Claude çizsin": yalnız o kart şemaya döner; çizemezse eski post bozulmaz
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "x"; tamam, CIZILEN = sema.ciz, []
sema.ciz = lambda k: CIZILEN.append(k["istek"]) or "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 936 600'></svg>"
Y = copy.deepcopy(ESKI); Y["kartlar"][2] = {"tur": "sema", "etiket": "a", "baslik": "Kas nasıl çeker", "metin": "Kas kısalır. Kemik döner.", "istek": "pazı kası ve ön kol"}; Y.update(degisen=[3], degisiklik="3. kartı Claude çizdi")
model(Y); S3 = GERCEK_YAZ("k", "3. kartı Claude çizsin", ESKI, ["1"])
kontrol("istenen kartı Claude çizdi", CIZILEN == ["pazı kası ve ön kol"] and S3["kartlar"][2]["svg"] and S3["kartlar"][3:] == ESKI["kartlar"][3:])
Y = copy.deepcopy(S3); Y["kartlar"][2].pop("svg"); Y["kartlar"][2]["istek"] = "daha detaylı pazı"; Y["kartlar"][3] = {**Y["kartlar"][2], "istek": "dirsek"}; Y.update(degisen=[3, 4])
model(Y); GERCEK_YAZ("k", "3 ve 4 daha detaylı", S3, ["1"]); kontrol("beğenilmeyen şema yeniden çizildi", CIZILEN[1:] == ["daha detaylı pazı", "dirsek"])
def cizemez(k): raise sema.CizilemediHatasi("limit dolu")
sema.ciz = cizemez
try: GERCEK_YAZ("k", "3 daha detaylı", S3, ["1"]); kontrol("çizemeyince eski post bozulmadı", False)
except metin.Yapilamadi as e: kontrol("çizemeyince eski post bozulmadı", "limit dolu" in str(e))
sema.ciz = tamam; os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN")
Y = copy.deepcopy(ESKI); Y.update(degisen=[], yapilamadi="Yazı tipi değiştirilemiyor."); model(Y)
def ds(**k): return {"sayac": 300, "offset": 0, "oneriler": {}, "konular": [], "son_konu": "", "son_paylasim": "", "postlar": {"9": {"konu": "z", "pmid": [], "durum": k.get("durum", "bekliyor"), "post": copy.deepcopy(ESKI), "kart": 5, "gosterildi": True}}}
def mesaj(d, **m): bot.isle(d, {"message": {"chat": {"id": 1}, **m}})
def dugme(d, v): bot.isle(d, {"callback_query": {"id": "q", "data": v, "message": {"chat": {"id": 1}}}})
yy, metin.yaz = metin.yaz, GERCEK_YAZ
d = ds(durum="onayli"); dugme(d, "duzelt:9"); kontrol("Değiştir cevap kutusu açtı", GIDEN[-1][1]["reply_markup"]["force_reply"])
mesaj(d, text="yazı tipini değiştir"); kontrol("değişirken onaylanamaz", d["postlar"]["9"]["durum"] == "duzeltiliyor" and (dugme(d, "onay:9") or d["postlar"]["9"]["durum"] == "duzeltiliyor"))
bot.post_hazirla(d); kontrol("yapamayınca eski post ve onayı geri geldi", d["postlar"]["9"]["durum"] == "onayli" and len(d["postlar"]) == 1 and d["konular"][0]["durum"] == "olmadi" and "Yazı tipi" in GIDEN[-1][1]["text"])
Y = copy.deepcopy(ESKI); Y["kartlar"][0]["alt"] = "Yeni alt yazı"; Y.update(degisen=[1], degisiklik="Kapak yazısı değişti"); model(Y)
d = ds(); mesaj(d, text="kapak kısa olsun", reply_to_message={"text": "Post 9: z\n\n..."}); bot.post_hazirla(d); bot.goster(d)
kontrol("posta yanıt yazınca yeni hali geldi", d["postlar"]["9"]["durum"] == "gecildi" and d["postlar"]["301"]["durum"] == "bekliyor" and "Kapak yazısı değişti" in GIDEN[-1][1]["text"])
dugme(d, "gec:301"); kontrol("Reddet çalıştı", d["postlar"]["301"]["durum"] == "gecildi" and "reddedildi" in GIDEN[-1][1]["text"])
metin.yaz, metin.gemini, metin.pubmed, metin.anlam_denetimi = yy, eski_g, eski_p, eski_a; metin.okur_denetimi = OKUR
# nöbet: başta 1 tur, mesaj yokken bekler, mesaj gelince ve 15 dk dolunca yeniden çalışır
SAAT, TUR, GELEN = [0.0], [], {3: ["m"]}
eski = bot.time, bot.subprocess, bot.tg, bot.durum_oku
def sahte_tg(yontem, *a, **k): SAAT[0] += 50; TUR.append("sor"); return {"result": GELEN.pop(TUR.count("sor"), [])}
bot.time = type("T", (), {"time": staticmethod(lambda: SAAT[0]), "sleep": staticmethod(lambda s: SAAT.__setitem__(0, SAAT[0] + s))})
bot.subprocess = type("S", (), {"run": staticmethod(lambda k, **a: TUR.append("tur") if isinstance(k, list) else None), "TimeoutExpired": TimeoutError})
bot.tg, bot.durum_oku = sahte_tg, lambda: {"offset": 0}
bot.nobet(sure=1200)
kontrol("nöbet: ilk tur, mesajla tur, 15 dk'da tur", [i for i, x in enumerate(TUR) if x == "tur"][:2] == [0, 4] and TUR.count("tur") == 3)
bot.time, bot.subprocess, bot.tg, bot.durum_oku = eski
# Claude şeması: temiz SVG geçer, izinsiz öğe ve uydurma sayı geçmez, olmazsa kart düz bilgiye döner
import sema
IYI = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 936 600"><rect width="936" height="600" fill="#0F1A2C"/><text x="60" y="90" font-family="Inter" font-size="40" fill="#fff">%8 artış</text></svg>'
kontrol("temiz şema geçti", sema.temizle("işte: " + IYI, "kuvvet %8 arttı") == IYI)
for ad, kotu in (("uydurma sayı", IYI.replace("%8", "%80")), ("dış görsel", IYI.replace("<text", '<image href="https://x"/><text')), ("dış bağlantı", IYI.replace('fill="#fff"', 'fill="url(https://x)"')), ("bozuk svg", IYI.replace("</text>", ""))):
    try: sema.temizle(kotu, "kuvvet %8 arttı"); kontrol(ad + " yakalandı", False)
    except ValueError: kontrol(ad + " yakalandı", True)
SK = {"tur": "sema", "etiket": "a", "baslik": "Kas nasıl büyür", "metin": "Kas gerilir. Sonra %8 kalınlaşır.", "istek": "kas lifi"}
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "x"; CEVAP = [IYI, '{"sorunlar": ["yazı kesik"]}', IYI, '{"sorunlar": []}']; sema._sor = lambda *a, **k: CEVAP.pop(0)
P = {"kartlar": [dict(SK)]}; sema.tamamla(P); kontrol("şema bir düzeltmeyle çizildi", P["kartlar"][0]["svg"] == IYI and not CEVAP)
bot.cizim.ciz(P, bot.CIKTI / "sema"); kontrol("çizim metin denetimine karışmıyor", "svg" not in metin._kart_metinleri({**P, "aciklama": ""}))
CEVAP = [IYI, '{"sorunlar": ["kötü"]}'] * 2; P = {"kartlar": [dict(SK)]}; sema.tamamla(P); kontrol("geçmeyen şema düz karta döndü", P["kartlar"][0]["tur"] == "madde" and "kötü" in P["sema_notu"])
os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN"); P = {"kartlar": [dict(SK)]}; sema.tamamla(P); kontrol("anahtar yoksa post durmadı", P["kartlar"][0]["tur"] == "madde")
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "x"; CEVAP = [IYI, '{"sorunlar": []}']
bot.isle({}, {"message": {"chat": {"id": 1}, "text": "/sema kuvvet %8 arttı"}}); kontrol("/sema çizimi Telegram'a gitti", GIDEN[-1][0] == "sendPhoto")
os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN"); bot.isle({}, {"message": {"chat": {"id": 1}, "text": "/sema x"}}); kontrol("anahtarsız /sema açıkça söyledi", "bağlı değil" in GIDEN[-1][1]["text"])
# metni Claude yazar; olmazsa Gemini, ikisi de yoksa bekler
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "x"; GEM = metin.gemini; ortak.ARA.clear(); metin.CLAUDE["hata"] = 0
def yok(*a, **k): raise ortak.GeminiYok("yok")
def bozuk(*a, **k): raise sema.CizilemediHatasi("limit")
metin.gemini = yok; sema._sor = lambda *a, **k: 'İşte:\n```json\n{"a": 1}\n```'
kontrol("metni Claude yazdı", metin.zeka("i1") == {"a": 1}); kontrol("Gemini yokken küçük işi de Claude yaptı", metin.zeka("i2", hafif=True) == {"a": 1})
sema._sor = bozuk; metin.gemini = lambda *a, **k: {"g": 1}; kontrol("Claude yokken Gemini yazdı", metin.zeka("i3") == {"g": 1}); kontrol("yarım işin cevabı saklandı", metin.zeka("i1") == {"a": 1})
metin.gemini = yok
try: metin.zeka("i4"); kontrol("ikisi de yokken bekledi", False)
except ortak.GeminiYok: kontrol("ikisi de yokken bekledi", True)
metin.gemini = GEM; metin.CLAUDE["hata"] = 0; os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN")
# anlaşılırlık: post 4'teki hatalar (kullanıcı 23.12.2026) bir daha geçmesin
P = {"kartlar": [{"tur": "sayi", "etiket": "a", "baslik": "Denemede kullanılan saatlik miktar", "sayi": "100 g", "metin": "x"}, {"tur": "madde", "etiket": "a", "baslik": "Uzun turda ne yemeli?", "maddeler": [{"ad": "1. Önceki gün", "metin": "x"}]}]}
h = metin.okunur_kod(P); kontrol("post 4'ün başlığı ve birimsiz sayısı yakalandı", len(h) == 2 and all("kart 1" in x for x in h)); kontrol("çift numara temizlendi", P["kartlar"][1]["maddeler"][0]["ad"] == "Önceki gün")
P["kartlar"][0].update(baslik="Uzun turda saatte 100 gram karbonhidrat", birim="saatte karbonhidrat"); kontrol("anlaşılır başlık geçti", metin.okunur_kod(P) == [])
bot.cizim.kart_svg(P, 1); GEM = metin.gemini; SOR = []; metin.gemini = lambda s, hafif=False: SOR.append(s) or {"sorunlar": ["kart 1: anlaşılmıyor"]}
kontrol("okur denetimi yalnız kart yazısını görüyor", metin.okur_denetimi(P) == ["kart 1: anlaşılmıyor"] and "saatte karbonhidrat" in SOR[0] and "PMID" not in SOR[0]); metin.gemini = GEM
# son sayfa: yarım laf yok (kullanıcı 23.12.2026, post 8)
E8 = {"tur": "kapanis", "etiket": "Özet", "satirlar": ["GÜÇ HEDEFİ BAŞA", "KALANLAR SONRA", "KASTA SIRA ESNEK"], "metin": "x", "gonder": "a", "kaydet": "b"}
kontrol("son sayfadaki yarım laflar yakalandı", len(metin.okunur_kod({"kartlar": [E8]})) == 2)
Y8 = {**E8, "baslik": "Güçlenmek istediğin hareketle başla", "satirlar": ["Güçlenmek istediğin hareketi antrenmanda ilk yap.", "Diğer hareketleri önem sırasına göre arkasına diz.", "Amacın yalnız kas büyütmekse sıra pek fark etmez."]}
kontrol("tam cümleli son sayfa geçti", metin.okunur_kod({"kartlar": [Y8]}) == []); [bot.cizim.kart_svg({"kartlar": [x]}, 1) for x in (E8, Y8)]
SOYLE, bot.soyle, MSJ = bot.soyle, (lambda s, *a, **k: MSJ.append(s)), []
D8 = {"postlar": {"8": {"konu": "k", "durum": "bekliyor", "post": {"kartlar": [Y8, E8]}}}, "konular": []}
bot.kapanis_onar(D8); bot.kapanis_onar(D8); kontrol("bekleyen postun son sayfası bir kez düzeltmeye alındı", D8["postlar"]["8"]["durum"] == "duzeltiliyor" and len(D8["konular"]) == 1 and D8["konular"][0]["eski"] == "8" and len(MSJ) == 1)
D8["postlar"] = {"9": {"konu": "k", "durum": "bekliyor", "eski": "8", "post": {"kartlar": [E8]}}}; bot.kapanis_onar(D8); kontrol("düzeltilmiş post yeniden düzeltilmiyor", len(D8["konular"]) == 1); bot.soyle = SOYLE
# görsel isteği: Telegram'da numarayla sorulur, üretilince listeden düşer
S = {"sayac": 300, "offset": 0, "postlar": {}, "oneriler": {}, "konular": [{"konu": "z", "pmid": [], "gun": "", "durum": "sirada", "deneme": 0}], "son_konu": "", "son_paylasim": ""}
metin.yaz = lambda *a, **k: {**copy.deepcopy(ORNEK), "eksik_gorsel": "kettlebell swing, yandan"}
bot.post_hazirla(S); bot.goster(S); kontrol("görsel isteği Telegram'a yazıldı", "Görsel lazım (G301): kettlebell" in GIDEN[-1][1]["text"] and list(bot.bekleyen_gorseller(S)) == ["G301"])
ortak.AYAR["uretilen_gorseller"] = ["G301"]; kontrol("üretilen görsel listeden düştü", not bot.bekleyen_gorseller(S))
# Telegram bağlantısı koparsa (24.12.2026): yeniden denenir, jeton hataya sızmaz, gitmeyen liste gitti sayılmaz
from types import SimpleNamespace as NS
ISTEK, KOPUK, POST, ZAMAN = [], [2], bot.requests.post, bot.time
def kopuk_post(adres, **k):
    ISTEK.append(adres)
    if len(ISTEK) <= KOPUK[0]: raise bot.requests.ConnectionError("koptu " + adres)
    return NS(ok=True, json=lambda: {"ok": 1})
bot.requests.post, bot.time = kopuk_post, NS(sleep=lambda s: None, time=ZAMAN.time)
try:
    kontrol("kopan bağlantı yeniden denendi", GERCEK_TG("sendMessage", text="a") == {"ok": 1} and len(ISTEK) == 3)
    ISTEK.clear(); KOPUK[0] = 99; h = ""
    try: GERCEK_TG("sendMessage", text="a")
    except RuntimeError as e: h = str(e)
    kontrol("4 denemede bıraktı, adres yazdırmadı", len(ISTEK) == 4 and "bağlantı" in h and "api.telegram" not in h)
finally: bot.requests.post, bot.time = POST, ZAMAN
AN[0] = dt.datetime(2027, 2, 1, 10); GIT = []
def liste_kopuk(s, dugmeler=None, **k):
    if s.startswith("💪"): raise RuntimeError("koptu")
    GIT.append((s, dugmeler))
K9 = {"sayac": 400, "offset": 0, "postlar": {}, "oneriler": {}, "konular": [], "son_konu": "", "son_paylasim": ""}
ESKI9, bot.soyle, metin.konu_oner = (bot.soyle, metin.konu_oner), liste_kopuk, lambda *a, **k: [{"konu": "k9", "neden": "n", "puf": "p", "dayanak": [], "makale": {"pmid": "1", "kaynak": "y", "adres": "a"}}]
try: bot.konu_oner(K9)
except RuntimeError: pass
bot.konu_sectir(K9); bot.soyle, metin.konu_oner = ESKI9
kontrol("liste gitmediyse düğmeleri aynı turda gitti", len(GIT) == 1 and GIT[0][1][0][0]["text"] == "k9")
print("HEPSİ GEÇTİ")
