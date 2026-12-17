# Yazılım Gereksinim Şartnamesi (v1.0)

**Proje:** Reinforcement Learning ile Otomatik Test Case Hazırlama
**Ekip:** Kişi A (RL, ölçüm, deneyler), Kişi B (metrik, arayüz, kalite, dokümantasyon)
**Teslim tarihi:** 17 Aralık 2026 · **Feature freeze:** 10 Aralık 2026
**Sürüm tarihi:** 25 Kasım 2026 (taslak v0.1: 22 Ekim 2026)

## 1. Amaç
Python kaynak kodu için pekiştirmeli öğrenme (RL) ajanı ile otomatik birim testi üreten,
üretilen testlerin kalitesini (kapsam, mutation score, süre, derleme oranı) ölçen ve sonuçları
masaüstü arayüzünde gösteren bir araç geliştirmek.

## 2. Kapsam
- Girdi: Tek bir `.py` dosyası veya 4 veri setinden biri (TestGenEvalLite, TestGenEval,
  HumanEval, 67_Python_Code_Small).
- Üretilen testler modül düzeyindeki fonksiyonları hedefler; yalnızca sınıf içeren modüller (sınıf metotları) test üretimi için desteklenmez (bkz. bölüm 8).
- Çıktı: Çağrı grafiği, kod metrikleri, RL ile üretilmiş testler ve ölçüm sonuçları.
- Kapsam dışı: Python dışındaki diller, web arayüzü.

## 3. Fonksiyonel Gereksinimler

| Kod | Gereksinim | Kabul kriteri |
|-----|-----------|---------------|
| US1 | Sistem, seçilen kodun çağrı grafiğini çıkarıp görselleştirmelidir. | Fonksiyonlar düğüm, çağrılar yönlü kenar olarak gösterilir; sınıf metotları ve özyineleme desteklenir. |
| US2 | Sistem, kod için en az 10 metrik hesaplamalıdır. | LOC, LLOC, SLOC, yorum, boş satır, CC (toplam/ort./maks.), MI ve Halstead metrikleri gösterilir. |
| US3 | Sistem, RL ajanı ile test üretmeli ve cover rate'i hesaplamalıdır. | Ajan eğitilebilir; üretilen testlerin satır ve dal kapsamı raporlanır; rastgele üretim baseline'ı ile karşılaştırılır. Kabul ölçütü karşılaştırmanın yapılmasıdır; RL'nin baseline'dan üstün olması gereksinim değildir. |
| US4 | Sistem, cover rate ve test sayısını göstermelidir. | Dashboard'da satır/dal kapsamı ve üretilen/geçen test sayısı görünür. |
| US5 | Sistem, mutation score, test süresi ve derleme oranını ölçmelidir. | Üç değer her çalıştırma için hesaplanır ve arayüzde gösterilir. |
| US6 | Sistem, 4 veri seti üzerinde toplu test yapabilmelidir. | "Deney Raporu" ekranı veri seti bazlı özeti (import, rastgele, RL; seed'ler arası sapmayla) gösterir; HumanEval ve 67_Python_Code_Small dış test olarak kullanılır. TestGenEval'de yalnızca çalıştırılabilir alt küme (101/1420 örnek) kullanılır. |

## 4. Fonksiyonel Olmayan Gereksinimler
- **Platform:** Windows 10/11, Python 3.11; teslimde PyInstaller ile `.exe`.
- **Arayüz:** PySide6 + qt-material; uzun işlemler (eğitim, ölçüm) QThread'de çalışır, arayüz donmaz.
- **Mimari:** MVC (models / views / controllers), ConfigManager ve Logger Singleton.
- **Performans:** Mutation testi zaman aşımı ile sınırlanır (çalıştırma başına en çok 30 mutant); tek dosya için metrik ve graf < 2 sn.
- **Kalite:** SonarQube ve Source Monitor (Python desteklemediği için lizard) raporları; en az 3 white box, en az 5 STD test case'i (`docs/std_test_dokumani.md`: 10 case).

## 5. Kullanılan Teknolojiler
PySide6, qt-material, radon, ast, networkx, matplotlib, pytest, pytest-qt, coverage.py,
kendi `ast` tabanlı mutation modülü (`app/models/mutation.py`), PyTorch, Gymnasium, Stable-Baselines3, PyInstaller, GitHub Projects.

## 6. Kısıtlar ve Riskler
| Risk | Önlem |
|------|-------|
| RL yakınsamıyor | **Gerçekleşti:** DQN eğitiliyor ve geçerli testler üretiyor, ancak rastgele üretimi geçemiyor. TestGenEval test setinde (73 örnek, 3 seed) satır kapsamı ikisinde de %32.0, mutation %4.3; HumanEval dış testinde (163 örnek, 3 seed) DQN %92.9, rastgele %93.5. Sonuç baseline karşılaştırmasıyla olduğu gibi raporlanır (`docs/kisi_a_notlar.md`). |
| Mutation testi yavaş / mutmut Windows'ta çalışmıyor | **Çözüldü:** mutmut'un temel operatörleri `ast` ile uygulandı (`app/models/mutation.py`), mutant sayısı ve zaman aşımı sınırlı. Büyük modüllerde yine de örnek başına ortalama 45 sn sürer; TestGenEval deneyi bu yüzden ~6.5 saat. |
| Source Monitor Python'u desteklemiyor | **Gerçekleşti:** Python desteği yok; lizard ile alternatif rapor üretildi (docs/kalite_araclari.md). |
| SonarQube Java 17+ istiyor (makinede Java 8 var) | **Çözüldü:** 26.x sürümü Java 21 istiyor; taşınabilir JDK 21 ile kuruldu (docs/kalite_araclari.md). |
| TestGenEval örneklerinin çoğu çalıştırılamıyor | **Gerçekleşti:** 1420 örneğin 101'i kullanılabilir (412'si yalnızca sınıf içeriyor, kalanı eksik paket, göreli import veya sürüm uyumsuzluğu). Paket kurmak yerine çalıştırılabilir alt küme kullanıldı; elenme nedenleri `usable_TestGenEval.json` içinde. |
| 67_Python_Code_Small'un herkese açık kaynağı yok | **Açık:** Dosyalar elle `data/raw/` altına konulursa yüklenir; bulunamazsa rapor bunu açıkça belirtir ve dış test HumanEval ile yapılır. |

## 7. Teslim Edilecekler
Kaynak kod (GitHub), `.exe`, final rapor, STD dokümanı, şartname/sözleşme, Sonar ve Source Monitor
ekran görüntüleri, sunum ve canlı demo.

## 8. Taslaktan Farklar (v0.1 → v1.0)
- **Mutation:** cosmic-ray/mutmut yerine kendi `ast` tabanlı modülümüz kullanılıyor; `requirements.txt`'teki `cosmic-ray` kullanılmıyor.
- **Source Monitor:** Python desteklemediği için lizard raporu teslim edilir (`docs/kalite_araclari.md`).
- **SonarQube:** Java 17 yerine Java 21 (taşınabilir kurulum).
- **US3 beklentisi:** Taslak RL'nin rastgele üretimden iyi olmasını örtük varsayıyordu; ölçümler bunu göstermedi. Kabul ölçütü baseline karşılaştırmasının yapılması olarak netleştirildi.
- **US6 kapsamı:** TestGenEval'de tüm 1420 örnek yerine çalıştırılabilir 101 örnek (eğitim 28, ölçüm 73).
- **Bilinen sınırlar:** sınıf metotları hedef alınmıyor; üretilen testler regresyon testidir (dönüş değerini sabitler), bu yüzden mutation score düşüktür.

## 9. Görev Dağılımı ve Kabul (Sözleşme)
| Rol | Sorumluluk |
|-----|-----------|
| Kişi A | RL ajanı ve ortamı, TestRunner, mutation, deneyler, white box testler, 4 veri setinin hazırlanması |
| Kişi B | Çağrı grafiği ve metrikler, arayüz (tüm ekranlar), kalite araçları, STD, şartname, sunum |
| Ortak | `.exe` paketleme, final rapor, demo |

- Kod değişiklikleri pull request ile `main`'e alınır; ekip arkadaşı gözden geçirir.
- Kapsam değişikliği (yeni özellik) 10 Aralık 2026'dan sonra kabul edilmez; sonrasında yalnızca hata düzeltme, doküman ve paketleme yapılır.
- Şartnamedeki bir gereksinim karşılanamazsa gerekçesiyle bu dokümanın "Taslaktan Farklar" bölümüne yazılır.
- Bir gereksinim, STD'deki ilgili test case geçtiğinde karşılanmış sayılır.
