# Yazılım Gereksinim Şartnamesi (Taslak v0.1)

**Proje:** Reinforcement Learning ile Otomatik Test Case Hazırlama
**Ekip:** Kişi A (RL, ölçüm, deneyler), Kişi B (metrik, arayüz, kalite, dokümantasyon)
**Teslim tarihi:** 17 Aralık 2026 · **Feature freeze:** 10 Aralık 2026

## 1. Amaç
Python kaynak kodu için pekiştirmeli öğrenme (RL) ajanı ile otomatik birim testi üreten,
üretilen testlerin kalitesini (kapsam, mutation score, süre, derleme oranı) ölçen ve sonuçları
masaüstü arayüzünde gösteren bir araç geliştirmek.

## 2. Kapsam
- Girdi: Tek bir `.py` dosyası veya 4 veri setinden biri (TestGenEvalLite, TestGenEval,
  HumanEval, 67_Python_Code_Small).
- Çıktı: Çağrı grafiği, kod metrikleri, RL ile üretilmiş testler ve ölçüm sonuçları.
- Kapsam dışı: Python dışındaki diller, web arayüzü.

## 3. Fonksiyonel Gereksinimler

| Kod | Gereksinim | Kabul kriteri |
|-----|-----------|---------------|
| US1 | Sistem, seçilen kodun çağrı grafiğini çıkarıp görselleştirmelidir. | Fonksiyonlar düğüm, çağrılar yönlü kenar olarak gösterilir; sınıf metotları ve özyineleme desteklenir. |
| US2 | Sistem, kod için en az 10 metrik hesaplamalıdır. | LOC, LLOC, SLOC, yorum, boş satır, CC (toplam/ort./maks.), MI ve Halstead metrikleri gösterilir. |
| US3 | Sistem, RL ajanı ile test üretmeli ve cover rate'i hesaplamalıdır. | Ajan eğitilebilir; üretilen testlerin satır ve dal kapsamı raporlanır; rastgele üretim baseline'ı ile karşılaştırılır. |
| US4 | Sistem, cover rate ve test sayısını göstermelidir. | Dashboard'da satır/dal kapsamı ve üretilen/geçen test sayısı görünür. |
| US5 | Sistem, mutation score, test süresi ve derleme oranını ölçmelidir. | Üç değer her çalıştırma için hesaplanır ve arayüzde gösterilir. |
| US6 | Sistem, 4 veri seti üzerinde toplu test yapabilmelidir. | Veri seti bazlı özet rapor ekranı vardır; HumanEval ve 67_Python_Code_Small dış test olarak kullanılır. |

## 4. Fonksiyonel Olmayan Gereksinimler
- **Platform:** Windows 10/11, Python 3.11; teslimde PyInstaller ile `.exe`.
- **Arayüz:** PySide6 + qt-material; uzun işlemler (eğitim, ölçüm) QThread'de çalışır, arayüz donmaz.
- **Mimari:** MVC (models / views / controllers), ConfigManager ve Logger Singleton.
- **Performans:** Mutation testi zaman aşımı ile sınırlanır; tek dosya için metrik ve graf < 2 sn.
- **Kalite:** SonarQube ve Source Monitor (Python desteklemediği için lizard) raporları; en az 3 white box, en az 5 STD test case'i.

## 5. Kullanılan Teknolojiler
PySide6, qt-material, radon, ast, networkx, matplotlib, pytest, pytest-qt, coverage.py,
cosmic-ray/mutmut, PyTorch, Gymnasium, Stable-Baselines3, PyInstaller, GitHub Projects.

## 6. Kısıtlar ve Riskler
| Risk | Önlem |
|------|-------|
| RL yakınsamıyor | Hafta 6'da çalışan basit DQN; olmazsa rastgele baseline ile karşılaştırıp raporlanır. |
| Mutation testi yavaş / mutmut Windows'ta çalışmıyor | Alt küme + zaman aşımı; Windows'ta cosmic-ray veya WSL. |
| Source Monitor Python'u desteklemiyor | **Gerçekleşti:** Python desteği yok; lizard ile alternatif rapor üretildi (docs/kalite_araclari.md). |
| SonarQube Java 17+ istiyor (makinede Java 8 var) | **Çözüldü:** 26.x sürümü Java 21 istiyor; taşınabilir JDK 21 ile kuruldu (docs/kalite_araclari.md). |

## 7. Teslim Edilecekler
Kaynak kod (GitHub), `.exe`, final rapor, STD dokümanı, şartname/sözleşme, Sonar ve Source Monitor
ekran görüntüleri, sunum ve canlı demo.
