"""docs/issues.md tablosundaki görevleri GitHub issue'su olarak açar.

Kullanım:
    python scripts/create_issues.py --dry-run   # sadece ne yapılacağını yazdırır
    python scripts/create_issues.py             # issue'ları açar, bitenleri kapatır

GitHub CLI (gh) kurulu ve `gh auth login` yapılmış olmalıdır.
"""

import argparse
import re
import subprocess
from pathlib import Path

ISSUES_MD = Path(__file__).resolve().parent.parent / "docs" / "issues.md"

# Tablodaki kişi kodu -> GitHub kullanıcı adı
ASSIGNEES = {
    "A": ["okantao"],
    "B": ["miratyldrm"],
    "Ortak": ["okantao", "miratyldrm"],
}

# Bu commit itibarıyla bitmiş görevler (a648682)
DONE = {5, 6, 8, 9, 10}

ROW = re.compile(r"^\|\s*(\d+)\s*\|(.+?)\|(.+?)\|(.+?)\|(.+?)\|\s*$")


def parse_rows(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        number, title, person, labels, week = (g.strip() for g in m.groups())
        rows.append({
            "number": int(number),
            "title": title.replace("`", ""),
            "person": person,
            "labels": [l.strip() for l in labels.split(",")],
            "week": week,
        })
    return rows


def run(cmd: list[str], dry_run: bool) -> str:
    print(" ".join(cmd))
    if dry_run:
        return ""
    return subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rows = parse_rows(ISSUES_MD.read_text(encoding="utf-8"))
    for row in rows:
        body = f"**Sorumlu:** Kişi {row['person']}\n**Hafta:** {row['week']}\n\nKaynak: `docs/issues.md` #{row['number']}"
        cmd = ["gh", "issue", "create", "--title", row["title"], "--body", body]
        for label in row["labels"]:
            cmd += ["--label", label]
        for user in ASSIGNEES[row["person"]]:
            cmd += ["--assignee", user]
        url = run(cmd, args.dry_run)

        # GitHub numarası tablodaki numarayla eşleşmeli; eşleşmezse dur.
        if url and not url.endswith(f"/issues/{row['number']}"):
            raise SystemExit(f"Numara kaydı: tablo #{row['number']} -> {url}")

        if row["number"] in DONE:
            run(["gh", "issue", "close", str(row["number"]), "--reason", "completed",
                 "--comment", "a648682 commit'inde tamamlandı."], args.dry_run)


if __name__ == "__main__":
    main()
