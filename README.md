# RL ile Otomatik Test Case Hazırlama

Python kodu için Reinforcement Learning ile birim testi üreten ve sonuçları ölçen masaüstü uygulaması.

## Kurulum (Windows, Python 3.11)

```powershell
py install 3.11            # Python Install Manager ile
py -V:3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
```

## Çalıştırma

```powershell
python -m app.main        # arayüz
pytest                    # testler
python scripts/prepare_datasets.py                       # veri setleri -> data/processed
python scripts/train_dqn.py --dataset TestGenEvalLite    # RL ajanı -> runs/models
python scripts/experiments.py                            # ana deney (TestGenEval, ~6,5 saat) -> runs/experiments
python scripts/experiments.py --external HumanEval       # dış test, TestGenEval ajanlarıyla
python scripts/coverage_gaps.py                          # kapsanmayan satırların dağılımı
python scripts/experiments.py --project "../sınama ödev 3 labirent"   # bir projenin tüm dosyaları
```

Deney sonuçlarının repodaki kopyası `docs/results/` altındadır; Deney Raporu ekranı deney çalıştırılmamış makinede bunları gösterir. White box testler: `docs/white_box_testler.md`.

## Klasör Yapısı (MVC)

```
app/
  models/       # iş mantığı: call_graph (US1), metrics (US2), data_loader, test_runner, mutation
    rl/         # RL: ortam (TestGenEnv), sandbox, girdi stratejileri, DQN ajanı (US3)
  views/        # PySide6 ekranları
  controllers/  # view <-> model bağlantısı, QThread işçileri
  core/         # Singleton ConfigManager, Logger
  utils/
data/
  raw/          # indirilen veri setleri (git'e girmez)
  processed/    # ortak format: <veri_seti>.jsonl
docs/           # şartname, STD, issue listesi, ekran görüntüleri
scripts/        # veri hazırlama vb.
tests/
```

## Ekip

| Kişi | Sorumluluk |
|------|-----------|
| A | RL ortamı ve ajanı, ödül fonksiyonu, TestRunner, coverage ve mutation (US3, US5, US6) |
| B | Çağrı grafiği, metrikler, veri yükleyici, PySide6 arayüzü, kalite araçları, dokümantasyon (US1, US2, US4) |
