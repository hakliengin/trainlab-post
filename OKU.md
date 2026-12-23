# trainlab-post
@trainlabtr için kaydırmalı post botu. Haber botundan ayrıdır.

Akış: tarama (Instagram arşivi + YouTube + popülerler + PubMed) -> makale dayanağı olmayan konu elenir -> Telegram'da konu seçimi (seçim HEP kullanıcıda; 14:00'te bir kez hatırlatılır)
-> kart metni + alıntı denetimi -> Telegram onayı -> teslim ya da paylaşım (her gün 1 post, 20:30; o günün postu en geç 18:00'de onayda, değilse bot sebebini yazar). Onaysız paylaşım yok.

- `ayar.yaml`: odak, hesaplar, aramalar, günler. `paylasim_acik: true`: yalnız Telegram'da onaylanan post paylaşılır. `false`: onaylanan post da dosya olarak Telegram'a gelir.
- Test: `python test_bot.py` (ağa çıkmaz)
- Gizli anahtarlar (GitHub Secrets, kullanıcı girer): GEMINI_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, IG_USER_ID, IG_ACCESS_TOKEN
- Telegram: `/tara` yeni öneri, `/konu <konu>` kendi konun, `/durum` bekleyenler
- Görseller: hep aynı adam (`kaynaklar\hareket_kutuphanesi`). Yeni fotoğraf kütüphaneye konur, `araclar\post_gorselleri.py` FOTO listesine eklenir, çalıştırılır. Fotoğrafın anlatamadığı şemayı `sema.py` Claude'a çizdirir (CLAUDE_CODE_OAUTH_TOKEN: abonelik, ücretli API değil). Claude çizemezse ya da adamın yeni pozu gerekiyorsa bot Telegram'da `Görsel lazım (G12)` yazar; liste `/gorseller` ve `veri` dalındaki durum.json `gorsel_istekleri`. Bilgisayarda üretilir, yüklenir, numarası ayar.yaml `uretilen_gorseller`e yazılır, post Telegram'da Düzelt ile yenilenir.
- Anatomi görselleri: Z-Anatomy (CC BY-SA 4.0). İkonlar: Lucide (ISC).
- Metni Claude aboneliği yazar (`metin.zeka`), cevap vermezse Gemini; küçük arama işleri Gemini'de, olmazsa Claude'da. İkisi de yoksa bekler.
- Konu yazılamazsa ya da post reddedilirse bot sebebini yazar, kalan konuları düğmeyle seçtirir; konu kalmadıysa kendisi yeniden tarar (günde en çok 3). Saatler ve sınır `ayar.yaml`.
- Kas çizimleri `gorseller/anatomi_*.jpg` (29): bilgisayardaki Anatomi Atlası'ndan `araclar/atlas_ciz.py` + `atlas_bota.py`; yeni kas = `atlas_kaslar.py`'ye satır. Kart metni o kası anlatmıyorsa kod reddeder (`kelime`). Kaynak satırı açıklamaya kendiliğinden eklenir.
- Gemini sakin kullanılır (kullanıcı 2026-12-23): soru başına en çok 2 istek, hatadan sonra 1 dk; sonra 30 dk, 1 sa, 2 sa ara. Gelen cevaplar `veri/ara.json`'da durur, kaldığı yerden sürer. Günlük hakkı biten modele yenilenene kadar sorulmaz.
- Çalışma: `bot.py nobet` ~5 saat açık kalır (15 dk'da bir tur + Telegram mesajı gelince hemen), bitince post.yml kendini yeniden başlatır. Kod değişikliği sonraki turda kendiliğinden alınır; anahtar ya da post.yml değişirse çalışan iş durdurulup yeniden başlatılır. Tamamen durdurmak: Actions > Disable workflow + çalışan işi iptal.
- Telegram: ✅ Onayla / ❌ Reddet / ✏️ Değiştir (ya da posta yanıt yaz). Yalnız istenen kart değişir, öbürleri kodla aynen korunur (`metin.degisikligi_uygula`); renk (5), yazı boyu, kalınlık `post["stil"]` ile. Yapılamazsa eski post ve onayı geri gelir. Yazı tipi, yerleşim, logo botta değişmez: bilgisayarda Claude'la.
