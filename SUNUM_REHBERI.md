# 🎤 Final Sunum Rehberi

Bu sunumda proje **kullanıma ve yayına hazır** haliyle gösterilir:
önce **web sitesi** (frontend), ardından gerekirse **Swagger** (backend API).

## Hazırlık (sunumdan hemen önce, 1 dk)

```bash
cd ~/Desktop/PocketPulse
./run.sh reset      # demo verilerini bugünün tarihine göre yeniden oluşturur
./run.sh            # siteyi başlatır
```

| Adres | Ne açılır |
|---|---|
| **http://127.0.0.1:8001** | Web sitesi |
| **http://127.0.0.1:8001/docs** | Swagger (API dokümantasyonu) |

> ⚠️ **8000 değil 8001** kullanın (8000 portunda bilgisayardaki başka bir proje çalışıyor).
> Terminal penceresini kapatmayın; site orada çalışıyor. Durdurmak için **Ctrl + C**.

Demo hesabı: `demo@pocketpulse.com` / `password123`. Yönetici: `admin@pocketpulse.com` / `admin123`

---

## A) Web sitesi üzerinden sunum (5–7 dk)

| # | Ne yapılır | Ne gösterilir / söylenir | Kriter |
|---|---|---|---|
| 1 | **Kayıt olun**'a tıkla, şifreye `123` yaz → Hesap oluştur | Alan altında "En az 6 karakter" hatası | Hata mesajlarının arayüzde gösterilmesi |
| 2 | Geçerli şifreyle kayıt ol | Otomatik giriş, boş hesap ekranı. "Örnek veri yükle" butonu | Kayıt + oturum |
| 3 | Sağ üstteki **baş harfli yuvarlak → Çıkış yap**, ardından giriş ekranında **Demo hesabıyla dene** | **Özet** sayfası: net varlık, son 6 ayın nakit akışı çizgisi, bu ay, bütçeler, hedefler, yatırım dağılımı | Giriş, API'den veri okuma |
| 4 | Üst çubuktaki Dolar / Euro / Gram altın / Bitcoin fiyatlarına dikkat çek (giriş ekranının sağında da var) | "Fiyatlar Binance ve Yahoo Finance'ten **gerçek zamanlı** geliyor, sunucu arka planda 30–90 sn'de bir yeniliyor" | Gerçek veri |
| 5 | Üstteki **Gelir / gider** butonu (veya **İşlemler → Yeni işlem**): Gider, 750 TL, kategori **Market** → Kaydet | Yeşil "kaydedildi" + sarı **bütçe uyarısı** bildirimi | Create + iş kuralı |
| 6 | Eklenen satırda kalem simgesi → tutarı 820 yap → Kaydet | Tablo güncellenir | Update |
| 7 | Çöp kutusu simgesi → Sil | Kayıt kalkar, hesap bakiyesi geri gelir | Delete |
| 8 | Yeni işlem: hesap **Nakit Cüzdan**, tutar 50.000 | Formun üstünde **"Yetersiz bakiye…"** hatası | Backend iş kuralı + hata gösterimi |
| 9 | **Hesaplar → Transfer**: Garanti → Nakit Cüzdan, 2.000 TL | İki hesabın bakiyesi anında değişir | İş mantığı |
| 10 | **Yatırımlar → Varlık al**: `THYAO.IS` yaz | Canlı fiyat önizlemesi; 10 adet al → tabloda değer ve kâr/zarar | Gerçek piyasa verisi |
| 11 | **Piyasa** sayfası | Döviz, altın, hisse, kripto; "Canlı" turuncu yanıp sönen nokta ve son güncelleme zamanı; döviz çevirici | Canlı veri |
| 11b | Piyasa'da bir fiyata (ör. **Bitcoin**) tıkla → **1Y** sekmesi | Sağdan açılan panelde 1 yıllık grafik, imleçle gezilebilir; altta **"Ne olurdu?"**: "1 yıl önce 10.000 TL ile alsaydınız bugün …" | Gerçek geçmiş veri, iş mantığı |
| 11c | Piyasa sayfasının altında **Hangisi kazandırırdı?** | Dolar, euro, altın, Bitcoin ve hisseler yarışıyor; kazanan 1. sırada | Problem çözümü |
| 11d | Aynı bölümde **Tarih seç** → takvimden bir gün (ör. doğum gününüz) | "O gün 10.000 TL yatırsaydınız bugün … olurdu; yani +… TL kazanırdınız." Detay panelindeki "Ne olurdu?" kutusunda da tarih seçilebilir | İş kuralı: bugün/gelecek ya da 2 yıldan eski tarih → 400 |
| 11d | Klavyede **Ctrl + K** (Mac: ⌘ + K) → "gider" yaz → Enter | Hızlı arama ile gelir/gider formu doğrudan açılır | Kullanılabilirlik |
| 11e | Üstteki **ay/güneş** düğmesi | Tüm site koyu temaya geçer | Arayüz |
| 11f | **Alarmlar → Yeni alarm**: `GRAMALTIN`, **−%5** düğmesi → Alarmı kur. Sonra **+%5** ile "Altına inince" dene | İlki kurulur; ikincisinde "hedef güncel fiyattan düşük olmalıdır" hatası | Create + iş kuralı (400) |
| 12 | **Raporlar** → "Paranız nereye gitti?" diyagramı, sonra **PDF rapor** ve **Excel indir** | Gelirden giderlere akan bantlar; PDF ve Excel dosyası iner (Excel'in Özet sayfası formüllü) | Problem çözümü, dışa aktarma |
| 12b | **Bütçeler** | Taralı çubuk: "bu hızla ay sonunda"; bütçenin biteceği gün | Backend iş mantığı (tahmin) |
| 12c | **Hedefler** | Dolan halkalar ve "bu hızla X tarihinde ulaşırsınız" | Backend iş mantığı (tahmin) |
| 12d | **Raporlar** (aşağı kaydır) | Kategori dağılımı, son 6 ay grafiği, tasarruf oranı | Problem çözümü (CRUD'un ötesi) |
| 13 | Çıkış → **admin** ile giriş → sağ üstteki menüden **Yönetim paneli** | Kullanıcı listesi, askıya alma, yedek alma | Rol tabanlı yetkilendirme |

**Ekstra (soru gelirse):** Tarayıcı adres çubuğuna `127.0.0.1:8001/yonetim` yazıp normal kullanıcıyla girmeyi deneyin →
ana sayfaya yönlendirilir (yetki yok). Sayfayı yenileyin → oturum korunur (token saklanır).

---

## B) Swagger üzerinden hızlı kontrol (2 dk)

**http://127.0.0.1:8001/docs** → her adımda uç noktayı aç → **Execute** → **Server response → Code**'a bak.

| # | Uç nokta | Ne yapılır | Beklenen |
|---|---|---|---|
| 1 | `POST /api/auth/register` | Hazır gövdeyle Execute | **201** |
| 2 | Aynı uç nokta | Tekrar Execute | **409** e-posta zaten mevcut |
| 3 | `GET /api/accounts` | Giriş yapmadan Execute | **401** |
| 4 | `POST /api/auth/login` → yanıttaki `access_token`'ı kopyala → sağ üst **Authorize** → **Value** kutusuna yapıştır → Authorize → Close | Kilitler kapanır 🔒 | JWT ile giriş |
| 5 | `GET /api/accounts` | Execute | **200** |
| 6 | `POST /api/transactions` | Hazır gövdeyle Execute, yanıttaki **id**'yi not al | **201** + `warnings` (bütçe uyarısı) |
| 7 | `PATCH /api/transactions/{tx_id}` | id'yi yaz, gövde `{"amount": 820}` | **200** |
| 8 | `DELETE /api/transactions/{tx_id}` | Aynı id | **204** |
| 9 | `POST /api/transactions` | `{"transaction_type":"EXPENSE","account_id":2,"category_id":7,"amount":50000}` | **400** Yetersiz bakiye |
| 10 | `GET /api/admin/users` | Execute | **403** |
| 11 | `POST /api/alerts` | `{"symbol":"BTC","condition":"ABOVE","target_price":1000}` | **400** (hedef güncel fiyatın altında) |
| 12 | `GET /api/dashboard/insights` | Execute | **200** + otomatik içgörüler |

> Bu gece Swagger'da giriş yaptıysanız 3. adımdan önce **Authorize → Logout** yapın.

---

## Sık sorulabilecek sorular

**Fiyatlar gerçek mi, ne sıklıkla güncelleniyor?**
Evet. Kriptolar Binance'ten tek toplu istekle **30 sn'de bir**, döviz/altın/hisseler Yahoo Finance'ten **90 sn'de bir**
sunucu tarafında çekiliyor. Kullanıcı ekranları bu değerleri sunucudan okur (piyasa sayfası 30 sn, diğerleri 60 sn);
sekme arka plandayken yenileme durur. Böylece dış servisler ve sunucu gereksiz yere yorulmaz.
BIST hisseleri borsa kuralı gereği ~15 dk gecikmelidir.

**Veri kaybı nasıl önleniyor?**
- Her kayıt diske yazıldıktan sonra onaylanır (SQLite WAL + synchronous=FULL).
- Çekilen piyasa fiyatları da veritabanına yazılır; sunucu yeniden başlasa bile son gerçek fiyatlar kaybolmaz.
- Her gün otomatik veritabanı yedeği alınır (son 7 yedek saklanır); yönetici panelinden anında yedek de alınabilir.

**İnternet giderse ne olur?**
Site çalışmaya devam eder; son bilinen gerçek fiyatlar gösterilir ve "Canlı" yerine "Gecikmeli" etiketi çıkar.
Kaynak 60 sn boyunca tekrar denenmez, böylece site yavaşlamaz.

**Neden bakiye tabloda tutulmuyor?** Bakiye her seferinde işlemlerden hesaplanır; bir işlem silinse veya
düzenlense bile bakiye ile geçmiş asla tutarsız olamaz.

**Başka kullanıcının kaydına neden 403 değil 404?** 403, o numarada bir kayıt olduğunu ele verir. 404 ile
başka kullanıcıların verilerinin varlığı bile gizlenir.

**Nasıl yayına alınır?** README'deki "Yayına alma" bölümü: `docker compose up -d --build` ile tek komutta
web sitesi + API aynı adreste çalışır; veritabanı kalıcı bir diskte (volume) saklanır.

---

## C) "Site yayında mı?" sorusu gelirse

Proje yayına hazır: `render.yaml` ile Render'da tek tıkla (web servisi + PostgreSQL), `docker compose up -d --build`
ile kendi sunucunuzda çalışır. Canlıda veritabanı PostgreSQL'dir, JWT anahtarı zorunludur. Ayrıntılar README'nin
"Yayına Alma" bölümünde.
