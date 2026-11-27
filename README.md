# MPIIP — Mongolian Procurement Integrity Intelligence Platform

Монголын төрийн худалдан авалтын өгөгдлөөс шударга байдлын шинж тэмдэг илрүүлэх платформ.

## Хурдан эхлэх (өгөгдөлтэй)

Репод DuckDB файл байхгүй (~640 MB). **Release**-ээс татна:

```powershell
git clone https://github.com/Uudusb/mpiip.git
cd mpiip
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Бэлэн шинжилгээний өгөгдөл (Release)
New-Item -ItemType Directory -Force data | Out-Null
gh release download v1.0 -R Uudusb/mpiip -p mpiip.duckdb -D data
# эсвэл хөтчөөр: Releases → mpiip.duckdb → data/mpiip.duckdb гэж хадгална

python backend/app.py
```

Нээгдэх хаяг: http://127.0.0.1:8765  
Анхны нэвтрэх нууц үг: `data/credentials.local.txt` (сервер анх асахад үүснэ).

### Хэрэв `gh` байхгүй бол

1. https://github.com/Uudusb/mpiip/releases/latest руу орно
2. `mpiip.duckdb` файлыг татаж `mpiip/data/mpiip.duckdb` гэж хадгална
3. `python backend/app.py`

## Эх CSV-ээс өөрөө бүтээх (сонголттой)

Power BI эх CSV-үүд бэлэн байвал:

```powershell
$env:MPIIP_SRC = "C:\path\to\csv\folder\"          # invitations-*.csv, tenders_*.csv, entities.csv …
$env:MPIIP_RESULTS_SRC = "C:\path\to\results\"     # MN-2019.csv … MN-2024-hybrid.csv
python pipeline/ingest.py
python pipeline/analyze.py
python backend/app.py
```

`ingest` + `analyze` нь машинд хэдэн арван минут зарцуулж болно. Ихэнх хэрэглэгчид Release-ийн бэлэн `mpiip.duckdb`-ийг ашиглана.

## Бүтэц

| Хавтас | Юу вэ |
|---|---|
| `backend/` | FastAPI API + auth + reports |
| `frontend/` | Vanilla SPA (иргэн / компани / захиалагч / шалгагч) |
| `pipeline/` | CSV → DuckDB ingest, дүрэм, оноо |
| `data/` | `mpiip.duckdb` (локал, git-д ороогүй), `cases.sqlite` |

## Шаардлага

- Python 3.11+
- ~1 GB диск (`mpiip.duckdb` + SQLite)
- Windows / macOS / Linux
