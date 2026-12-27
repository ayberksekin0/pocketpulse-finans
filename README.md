# PocketPulse – Kişisel Finans Yönetimi

> Web Tabanlı Teknolojiler – Dönem Sonu Projesi
> **Backend:** Python, FastAPI, SQLAlchemy, PostgreSQL (canlı) veya SQLite (yerel), JWT. **Frontend:** React, Vite, Tailwind CSS, Recharts.

PocketPulse; banka/nakit/kredi kartı hesaplarınızı, gelir-giderlerinizi, aylık bütçelerinizi,
birikim hedeflerinizi ve **gerçek piyasa fiyatlarıyla** yatırımlarınızı tek yerden yönetmenizi sağlar.

**Çözdüğü problem:** Parası birden fazla hesapta, kartta ve yatırım aracında dağınık duran bir kişinin
"toplam ne kadar param var, bu ay nereye harcadım, bütçemi aştım mı, hedefime ne zaman ulaşırım,
yatırımlarım ne durumda?" sorularına tek bir yerden, güncel verilerle cevap alabilmesi.

---

## Çalıştırma

```bash
./run.sh            # Web sitesi + API → http://127.0.0.1:8001   (Swagger: /docs)
```

İlk çalıştırmada Python ortamı otomatik kurulur. Derlenmiş web sitesi (`frontend/dist`) projeyle birlikte
geldiği için **Node.js gerekmez**.

| Komut | Ne yapar |
|---|---|
| `./run.sh` | Siteyi başlatır (web + API aynı adreste) |
| `./run.sh dev` | Geliştirme modu: API (8001, otomatik yeniden yükleme) + frontend (http://localhost:5173, anlık güncelleme) |
| `./run.sh build` | Frontend'i yeniden derler (`frontend/dist`) |
| `./run.sh test` | 78 otomatik backend testini çalıştırır |
| `./run.sh reset` | Veritabanını sıfırlar, demo verileri bugünün tarihine göre yükler |

### Hazır hesaplar
| Rol | E-posta | Şifre |
|---|---|---|
| Demo kullanıcı (son 3 ayın örnek verileriyle) | `demo@pocketpulse.com` | `password123` |
| Yönetici (ADMIN) | `admin@pocketpulse.com` | `admin123` |

Sunum adımları için: **[SUNUM_REHBERI.md](SUNUM_REHBERI.md)**

---

## Ödev Kriterlerinin Karşılanması

| Kriter | Nasıl karşılandı |
|---|---|
| Backend REST API, CRUD | 13 modülde **80+ uç nokta**; her ana kaynakta GET / POST / PUT / PATCH / DELETE |
| Veritabanı, kalıcı veri | PostgreSQL (canlı) / SQLite (yerel) + SQLAlchemy ORM; yabancı anahtarlar, benzersizlik kısıtları, WAL modu, günlük otomatik yedek |
| En az 5 entity | **9 iş tablosu:** User, Account, Category, Transaction, Budget, FinancialGoal, Portfolio, Asset, PriceAlert (+ MarketPrice fiyat önbelleği) |
| HTTP metotları ve durum kodları | 200, 201, 204, 400, 401, 403, 404, 405, 409, 422, 429, 500, 503 |
| Hata yönetimi | Tüm hatalar tek formatta, Türkçe ve anlamlı; 422'de alan bazlı hata listesi |
| İş kuralları backend'de | Bakiye/limit kontrolü, bütçe uyarıları ve **ay sonu tahmini**, kategori uyumu, ağırlıklı ortalama maliyet, gerçekleşen kâr/zarar, hedef **tamamlanma tahmini**, fiyat alarmı kuralları, otomatik içgörüler, Excel/PDF raporları… |
| Kayıt ve giriş | `/api/auth/register`, `/api/auth/login` (web sitesinde Kayıt ol / Giriş yap sayfaları) |
| Kimlik doğrulama ve yetkilendirme | **JWT (Bearer)**, **bcrypt** şifre; kaynak sahipliği (başkasının verisi → 404) + **rol** (USER/ADMIN → 403); hatalı giriş sınırı (429) |
| Backend / frontend ayrı | `backend/` (FastAPI) ve `frontend/` (React) bağımsız projeler; yalnızca HTTP/JSON ile haberleşir |
| Frontend: veri okuma, ekleme, güncelleme, silme | Tüm modüllerde liste + form (modal) + düzenleme + silme onayı |
| Frontend: hata/başarı gösterimi | Bildirimler (toast), form üstü hata kutusu, alan altı doğrulama mesajları |
| Frontend: oturum yönetimi | Token saklanır, sayfa yenilense de oturum sürer; süresi dolunca otomatik çıkış ve uyarı; korumalı sayfalar |
| Tüm işlevler çalışır | 78 backend testi + tarayıcıda uçtan uca test (tüm sayfalar, CRUD, hata senaryoları, mobil görünüm) |

---

## Canlı Piyasa Verisi (gerçek fiyatlar)

| Veri | Kaynak | Sunucu yenileme sıklığı |
|---|---|---|
| Kripto (BTC, ETH, SOL…) | Binance (tek toplu istek) | 30 sn |
| Döviz, ons altın, gümüş, petrol, BIST & ABD hisseleri | Yahoo Finance | 90 sn (BIST ~15 dk gecikmeli) |
| Gram altın (TL) | ons altın × USD/TRY ÷ 31,1035 | ikisi güncellendikçe |
| Geçmiş fiyatlar (grafikler, "Ne olurdu?") | Binance klines, Yahoo chart | istek geldikçe; 5 dk – 12 saat önbellek |
| Mini grafikler (son 1 gün) | aynı kaynaklar | 10 dk |

**Sistemi en az yoracak şekilde tasarlandı:**
- Fiyatları **yalnızca sunucu** çeker (arka plan görevi); kullanıcı sayısı artsa da dış servislere giden istek sayısı değişmez.
- API, fiyatları bellekten anında döndürür; sayfalar dış servisi beklemez.
- Web sayfaları sunucudan piyasa ekranında 30 sn, diğer ekranlarda 60 sn'de bir okur; **sekme arka plandayken yenileme durur.**
- Kaynağa ulaşılamazsa 60 sn boyunca tekrar denenmez (devre kesici); site yavaşlamaz.

**Veri kaybı olmaması için:**
- Çekilen her fiyat veritabanına (`market_prices`) yazılır; sunucu yeniden başlasa bile son gerçek fiyatlar korunur.
- Her yanıtta şeffaflık alanları vardır: `source` (BINANCE / YAHOO_FINANCE / DERIVED), `is_live`, `updated_at`.
  Fiyat 10 dk'dan eskiyse arayüzde "Gecikmeli" olarak gösterilir.
- Kullanıcı verileri: SQLite **WAL + synchronous=FULL** (her kayıt diske yazılınca onaylanır) ve **günlük otomatik yedek** (`backend/backups`, son 7 gün).

**Dinamik arayüz özellikleri:**
- **Canlı borsa bandı:** her sayfanın üstünde akan fiyatlar; üzerine gelince durur, tıklayınca detay açılır.
- **Fiyat flaşı:** fiyat değişince rakamlar kayarak yeni değere geçer, yükselişte yeşil, düşüşte kırmızı parlar.
- **Detay paneli:** herhangi bir fiyata tıklayınca 1 gün / 1 hafta / 1 ay / 1 yıl etkileşimli grafik
  (`GET /api/market/history`) ve **"Ne olurdu?"** hesabı (`GET /api/market/what-if`): "1 yıl önce 10.000 TL ile
  alsaydım bugün kaç TL ederdi, ne kadar kazanırdım?" Dolar bazlı varlıklarda o günkü ve bugünkü kur ayrı ayrı kullanılır.
  **Takvimden tarih seçilebilir** (`?date=YYYY-MM-DD`, en fazla 2 yıl öncesi): o günün kapanış fiyatı kullanılır,
  hafta sonu / tatilse önceki işlem günü. Bugün, gelecek ya da 2 yıldan eski tarih → 400.
- **Hangisi kazandırırdı?** Aynı parayı dolar, euro, gram altın, Bitcoin ve hisselere koysaydınız sonuçları yarışan çubuklarla;
  1 hafta / 1 ay / 1 yıl önce ya da **seçilen bir tarihte**. Her satırda bugünkü değer, kâr/zarar tutarı (TL) ve yüzdesi.
- **Portföy haritası:** kutu büyüklüğü varlığın değeri, rengi kazanç/kayıp oranı.
- **Ctrl + K (Mac'te ⌘ + K) hızlı arama:** sayfalar, hızlı işlemler ve fiyatlar.
- **Kutlamalar:** hedef tamamlanınca ve kârla satışta konfeti.
- **Paranız nereye gitti?** (Raporlar): gelirden giderlere ve birikime akan para diyagramı (Sankey) ve
  "Her 100 TL gelirin 35 TL'si kiraya…" cümlesi.
- **Ay sonu tahmini:** her bütçede "bu hızla" ay sonuna kadar harcanacak tutar taralı çubukla gösterilir;
  bütçenin biteceği gün yazılır (`projected_spent`, `exhaust_date`). İlk hafta tahmin şişmesin diye en az 7 günlük ortalama alınır.
- **Akıllı içgörüler** (`GET /api/dashboard/insights`): bütçe riski, geçen aya göre kategori değişimi, tasarruf oranı,
  gecikebilecek hedef, portföy yoğunlaşması, en çok harcanan gün, ayın en büyük harcaması. Kurallarla üretilir.
- **Hedef halkaları:** dolan halka ve "bu hızla X tarihinde ulaşırsınız" tahmini (`projected_completion_date`, `on_track`).
- **Çeyrek, yarım ve tam altın**: gram altından hesaplanır (22 ayar; 1,754 g / 3,508 g / 7,016 g × 0,916 has altın). Gösterilen değer sikkenin içindeki altının değeridir; kuyumcu işçiliği dahil değildir.
- **Yatırım fonları (TEFAS)**: fon kodu ya da adıyla eklenir (ör. `TZL`, `ZBJ`, "başak"). Fiyat TEFAS'ın `api/funds/fonFiyatBilgiGetir` adresinden günde bir kez açıklanan fiyattır; sunucu 30 dakikada bir kontrol eder. Herhangi bir 3 harfli TEFAS fon kodu da çalışır.
- **Sembol arama** (`/api/market/search?q=`): "dolar", "altın", "bitcoin", "thy", "apple" gibi Türkçe/günlük adlar ve `.IS` eki yazılmamış BIST kodları (THYAO → THYAO.IS) tanınır; formlarda yazarken öneri listesi açılır.
- **Fiyat alarmları** (`/api/alerts`): arka plan görevi 15 sn'de bir kontrol eder; gerçekleşince üstteki zil sallanır.
- **Excel ve PDF** (`/api/reports/export/...`): Excel'de özet sayfası gerçek formüllerle (SUMIFS) hesaplanır;
  PDF aylık rapor IBM Plex yazı tipiyle Türkçe karakterleri doğru gösterir.
- **Koyu tema:** sağ üstteki ay/güneş düğmesi; tercih hatırlanır, ilk açılışta işletim sisteminin ayarı kullanılır.
- İnternet yoksa geçmiş fiyat uç noktaları **503** döner ve arayüz bunu açıkça yazar; uydurma veri gösterilmez.
  "Hareketi azalt" ayarı açık olan kullanıcılarda animasyonlar kapanır.

---

## Klasör Yapısı

```
PocketPulse/
├── backend/
│   ├── app/
│   │   ├── main.py            # Uygulama, Swagger, CORS, güvenlik başlıkları, web sitesini sunma
│   │   ├── config.py          # Tüm ayarlar (.env / ortam değişkenleri)
│   │   ├── database.py        # SQLAlchemy bağlantısı, SQLite güvenlik ayarları
│   │   ├── models.py          # Veritabanı tabloları
│   │   ├── schemas.py         # İstek/yanıt modelleri ve doğrulama kuralları
│   │   ├── security.py        # bcrypt, JWT, get_current_user, require_admin
│   │   ├── exceptions.py      # Hata sınıfları + global hata yakalayıcılar
│   │   ├── seed.py            # Sistem kategorileri, yönetici ve demo verileri
│   │   ├── routers/           # HTTP katmanı (her modül bir dosya)
│   │   └── services/          # İş mantığı: bakiye, bütçe, hedef, yatırım, rapor,
│   │                          #   market (canlı fiyat), scheduler (arka plan), backup (yedek)
│   ├── tests/                 # 78 otomatik test
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.js      # Axios, Bearer token, hata mesajı çıkarma
│   │   ├── context/           # Oturum (AuthContext) ve bildirimler (ToastContext)
│   │   ├── hooks/             # useApi (veri + otomatik yenileme), useForm (form + hata)
│   │   ├── components/        # Layout (menü), ortak arayüz bileşenleri
│   │   └── pages/             # Giriş, Kayıt, Genel Bakış, Hesaplar, Gelir & Gider, Bütçeler,
│   │                          #   Hedefler, Yatırımlar, Piyasa, Raporlar, Kategoriler, Profil, Yönetim
│   └── dist/                  # Derlenmiş web sitesi (backend tarafından sunulur)
├── Dockerfile / docker-compose.yml / render.yaml / .env.example   # Yayına alma
├── run.sh
├── README.md
└── SUNUM_REHBERI.md
```

---

## Veri Modeli

```
User ─┬─< Account ◄────────────┐
      ├─< Category ◄───────────┤
      ├─< Transaction ─────────┘  (hesap, hedef hesap, kategori, hedef, portföy ile ilişkili)
      ├─< Budget >─── Category
      ├─< FinancialGoal
      └─< Portfolio ─< Asset
      └─< PriceAlert
MarketPrice  (piyasa fiyatlarının son bilinen değerleri)
```

| Entity | Açıklama |
|---|---|
| **User** | Kullanıcı (rol: USER / ADMIN, aktif/askıda) |
| **Account** | Nakit, banka, birikim, kredi kartı; bakiye işlemlerden hesaplanır |
| **Category** | Gelir/gider kategorisi; `user_id` boşsa herkese açık sistem kategorisi |
| **Transaction** | Tüm para hareketleri: INCOME, EXPENSE, TRANSFER, BUY, SELL |
| **Budget** | Bir gider kategorisi için aylık limit ve uyarı eşiği |
| **FinancialGoal** | Birikim hedefi, hedef tarih, ilerleme |
| **Portfolio / Asset** | Yatırım portföyü ve içindeki varlıklar (ağırlıklı ortalama maliyet) |
| **PriceAlert** | Fiyat alarmı: sembol, koşul (üstüne çıkınca / altına inince), hedef fiyat, tetiklenme zamanı |

---

## Başlıca İş Kuralları

- `bakiye = açılış + gelir + satış + gelen transfer − gider − alış − giden transfer`
- Nakit/banka hesabı 0'ın altına düşemez; kredi kartı en fazla −limit (400)
- Gider kategorisiyle gelir girilemez; gelecek tarihli işlem girilemez (400)
- Transfer: aynı hesaba ve farklı para birimine yapılamaz (400)
- İşlemi olan hesap silinemez, arşivlenir (409); arşivli hesaba işlem girilemez (400)
- Bütçe: kullanım ≥ eşik → WARNING, ≥ %100 → EXCEEDED; gider eklenince uyarı döner
- Hedef: `aylık gereken birikim = kalan tutar / kalan ay`; tamamlanan hedefe para eklenemez
- Yatırım: aynı sembol tekrar alınınca **ağırlıklı ortalama maliyet**; eldekinden fazla satılamaz;
  **gerçekleşen kâr/zarar** = (satış − ort. maliyet) × miktar; USD varlıklar güncel kurla TL'ye çevrilir
- Net değer = hesaplar + yatırımlar + hedef birikimleri (TL)
- 5 dk içinde 8 hatalı giriş → 429 (geçici kilit)

---

## Yayına Alma (Deployment)

Proje tek bir Docker imajı olarak yayına hazırdır: imaj frontend'i derler ve backend ile birlikte
**tek adreste** sunar (`/` web sitesi, `/api` API, `/docs` Swagger). Veritabanı olarak canlıda
**PostgreSQL**, yerelde **SQLite** kullanılır; hangisinin kullanılacağını yalnızca `DATABASE_URL` belirler.

### Seçenek 1: Render (ücretsiz, en kolay yol)
1. Projeyi kendi GitHub hesabınıza yükleyin.
2. [render.com](https://render.com) → **New → Blueprint** → depoyu seçin. `render.yaml` dosyası okunur ve
   web servisi + PostgreSQL veritabanı birlikte oluşturulur.
3. Sorulduğunda `ADMIN_USER_PASSWORD` için güçlü bir şifre girin. `JWT_SECRET_KEY` otomatik üretilir.
4. Birkaç dakika sonra `https://pocketpulse-xxxx.onrender.com` adresinde site, `/docs` adresinde Swagger açılır.

> Render'ın ücretsiz planında servis 15 dk kullanılmazsa uykuya geçer; ilk açılış ~1 dk sürebilir.
> Ücretsiz PostgreSQL bir süre sonra sona erer; kalıcı kullanım için ücretli plana geçin.

### Seçenek 2: Kendi sunucunuzda (VPS) Docker ile
```bash
cp .env.example .env        # JWT_SECRET_KEY, ADMIN_USER_PASSWORD ve POSTGRES_PASSWORD değerlerini değiştirin
docker compose up -d --build
# http://SUNUCU_IP:8001
```
Uygulama ve PostgreSQL birlikte başlar; veriler `pocketpulse-pg` adlı kalıcı diskte (volume) saklanır,
imaj yeniden derlense de kaybolmaz.

### Seçenek 3: Docker destekleyen başka bir platform (Railway, Fly.io vb.)
1. "Dockerfile'dan web servisi" oluşturun, bir PostgreSQL eklentisi ekleyin.
2. Ortam değişkenleri: `ENVIRONMENT=production`, `JWT_SECRET_KEY` (zorunlu), `DATABASE_URL` (PostgreSQL adresi),
   `ADMIN_USER_PASSWORD`.
3. Sağlık kontrolü yolu: `/api/health`. Uygulama platformun verdiği `PORT` değişkenini kullanır.

> Canlı ortamda (`ENVIRONMENT=production`) `JWT_SECRET_KEY` ayarlanmazsa uygulama güvenlik için **başlamaz**;
> `ADMIN_USER_PASSWORD` verilmezse rastgele bir şifre üretilip loglara yazılır.

### Ortam değişkenleri
| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` → güvenlik kontrolleri açılır |
| `JWT_SECRET_KEY` | geliştirme anahtarı | Canlı ortamda zorunlu |
| `DATABASE_URL` | `sqlite:///backend/pocketpulse.db` | Veritabanı (`postgresql://...` de olur) |
| `ADMIN_USER_EMAIL` / `ADMIN_USER_PASSWORD` | admin@… / admin123 (canlıda rastgele) | İlk yönetici |
| `SEED_DEMO_DATA` | `1` | Demo kullanıcı ve örnek veriler |
| `MARKET_FAST_REFRESH_SECONDS` | `30` | Kripto yenileme aralığı |
| `MARKET_SLOW_REFRESH_SECONDS` | `90` | Döviz/altın/hisse yenileme aralığı |
| `BACKUP_INTERVAL_HOURS` / `BACKUP_KEEP` | `24` / `7` | Otomatik yedek (yalnızca SQLite) |
| `CORS_ORIGINS` | localhost adresleri | Frontend başka alan adındaysa |
| `MARKET_OFFLINE` | `0` | `1` → dış servis yok (testler için) |

---

## Testler

```bash
./run.sh test
```
78 test; geçici veritabanıyla çalışır, gerçek verilerinize dokunmaz. Kayıt/giriş, 401/403/404/409/422/429,
bakiye ve limit kuralları, transfer, bütçe uyarıları, hedefler, yatırım hesapları, raporlar, yönetici işlemleri,
yedekleme ve **canlı piyasa servisi** (Binance/Yahoo yanıtları taklit edilerek: toplu istek, kalıcılık,
gram altın hesabı, bağlantı kesintisi) test edilir.
