# trainlab-post
@trainlabtr için kaydırmalı post botu. Haber botundan ayrıdır.

Akış: tarama (Instagram arşivi + YouTube + popülerler + PubMed) -> makale dayanağı olmayan konu elenir -> Telegram'da konu seçimi
-> kart metni + alıntı denetimi -> Telegram onayı -> teslim ya da paylaşım (her gün 1 post, 19:00). Onaysız paylaşım yok.

- `ayar.yaml`: odak, hesaplar, aramalar, günler. `paylasim_acik: true`: yalnız Telegram'da onaylanan post paylaşılır. `false`: onaylanan post da dosya olarak Telegram'a gelir.
- Test: `python test_bot.py` (ağa çıkmaz)
- Gizli anahtarlar (GitHub Secrets, kullanıcı girer): GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, IG_USER_ID, IG_ACCESS_TOKEN
- Telegram: `/tara` yeni öneri, `/konu <konu>` kendi konun, `/durum` bekleyenler
- Yeni çizim: spor-reels'te Flow ile üretilir, `araclar\post_gorselleri.py` DETAY listesine eklenir, çalıştırılır. Bot çizim üretmez.
- Anatomi görselleri: Z-Anatomy (CC BY-SA 4.0). İkonlar: Lucide (ISC).
