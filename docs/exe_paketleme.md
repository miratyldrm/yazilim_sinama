# .exe paketleme (#29)

Durum: 25 Kasım 2026, PyInstaller 6.22.3, Python 3.11, CPU torch.

## Derleme
```powershell
.\scripts\build_exe.ps1
```
Çıktı: `dist\RLTestUretimi\RLTestUretimi.exe` (tek dosya değil, klasör; **yaklaşık 700 MB**, boyutun çoğunu torch oluşturur). Derleme ~2,5 dakika sürer. Tanım `app.spec` dosyasındadır. Teslimde klasörün tamamı zip'lenip verilir.

## Duman testi
```powershell
dist\RLTestUretimi\RLTestUretimi.exe --selftest
```
Arayüz açmadan RL sandbox'ını (ayrı süreç), TestRunner'ı (pytest + coverage), mutation'ı ve torch / stable-baselines3 yüklemesini dener. Beklenen son satır: `SELFTEST TAMAM`. Paketlenmiş .exe ile kaynak koddan çalıştırma aynı sayıları verir (2/2 test, satır %83,3, dal %75, mutation %40).

## Dondurulmuş uygulama için yapılan değişiklikler
1. **`exe -m coverage|pytest`** (`app/main.py`): TestRunner ölçümü `sys.executable -m coverage ...` ile yapar. Paketlenmiş uygulamada `sys.executable` .exe'nin kendisidir; bu yüzden .exe `-m` ile çağrılınca arayüz açmak yerine modülü çalıştırır. Bunsuz ölçüm her seferinde yeni bir pencere açardı.
2. **`multiprocessing.freeze_support()`**: RL sandbox'ı ayrı süreç açar.
3. **`PROJECT_ROOT`** (`app/core/config.py`): paketlenmişken `data/`, `runs/`, `logs/` ve `config.json` .exe'nin yanında aranır. `build_exe.ps1` HumanEval veri setini, ana deneyde eğitilen `dqn_TestGenEval_s0.zip` modelini ve `docs/results` altındaki deney sonuçlarını (Deney Raporu ekranı için) oraya kopyalar.
4. `app.spec`: pytest, coverage, pytest_timeout, qt_material, stable_baselines3, gymnasium tam olarak dahil edilir; pytest eklentileri entry-point'lerinden bulunduğu için paket metadata'ları da kopyalanır.

## Bilinen sınırlar
- **Kullanıcının kendi `.py` dosyası yalnızca standart kütüphaneyi (ve .exe'ye dahil paketleri) kullanabilir.** Paketlenmiş uygulamada sympy, django gibi üçüncü taraf paketler yoktur; bunları import eden bir dosya için test üretimi başarısız olur. Bu, TestGenEval deneylerinin neden kaynak koddan (`scripts/experiments.py`) çalıştırıldığını da açıklar.
- Arayüzdeki RL eğitimi ve karşılaştırma ekranlarının .exe içinde elle denenmesi gerekiyor; `--selftest` yalnızca bileşenleri doğrular, arayüz akışını değil. Arayüz 25 sn boyunca sorunsuz açık kaldı (ilk derlemede denendi).
- İlk çalıştırmada matplotlib font önbelleğini oluşturduğu için birkaç saniye gecikme olur.
- Windows 11 dışında (Windows 10, antivirüs uyarıları) denenmedi.
