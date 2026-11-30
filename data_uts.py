from datetime import datetime, timezone
import sqlite3, pandas as pd, requests

conn = sqlite3.connect("dwh_irigasi_mangga.db")
cur = conn.cursor()

cur.executescript("""
DROP TABLE IF EXISTS fact_irigasi_mangga;
DROP TABLE IF EXISTS dim_tanggal;
DROP TABLE IF EXISTS dim_blok_kebun;
DROP TABLE IF EXISTS dim_cuaca;

CREATE TABLE dim_tanggal (id_tanggal INTEGER PRIMARY KEY, tanggal TEXT, bulan INTEGER, tahun INTEGER);
CREATE TABLE dim_blok_kebun (id_blok INTEGER PRIMARY KEY, kode_blok TEXT, fase_tanaman TEXT, batas_kelembapan_min REAL);
CREATE TABLE dim_cuaca (id_cuaca INTEGER PRIMARY KEY AUTOINCREMENT, suhu_udara_c REAL, kelembapan_udara_pct REAL, curah_hujan_mm REAL, sumber_data TEXT);
CREATE TABLE fact_irigasi_mangga (
    id_pantau INTEGER PRIMARY KEY AUTOINCREMENT, id_tanggal INTEGER, id_blok INTEGER, id_cuaca INTEGER,
    perkiraan_kelembapan_tanah REAL, perlu_siram INTEGER, perkiraan_air_liter INTEGER
);
""")

res = requests.get("https://api.open-meteo.com/v1/forecast?latitude=-6.8361&longitude=108.2278&current=temperature_2m,relative_humidity_2m,precipitation", timeout=15).json().get("current", {})
suhu, lembap, hujan = float(res.get("temperature_2m", 27.9)), float(res.get("relative_humidity_2m", 79.0)), float(res.get("precipitation", 0.2))

now = datetime.now(timezone.utc)
id_tgl = int(now.strftime("%Y%m%d"))
cur.execute("INSERT INTO dim_tanggal VALUES (?, ?, ?, ?)", (id_tgl, now.strftime("%Y-%m-%d"), now.month, now.year))
cur.execute("INSERT INTO dim_cuaca (suhu_udara_c, kelembapan_udara_pct, curah_hujan_mm, sumber_data) VALUES (?, ?, ?, ?)", (suhu, lembap, hujan, "Open-Meteo API"))
id_cuaca = cur.lastrowid

for id_b, kode, fase, batas_min, koreksi in [(1, "BLK-01", "pembungaan", 60.0, -8.0), (2, "BLK-02", "vegetatif", 65.0, -3.0), (3, "BLK-03", "pembuahan", 68.0, -5.0)]:
    cur.execute("INSERT INTO dim_blok_kebun VALUES (?, ?, ?, ?)", (id_b, kode, fase, batas_min))
    tanah = round(max(10.0, min(95.0, lembap + koreksi + hujan * 4.0)), 2)
    siram = 1 if tanah < batas_min else 0
    air = int(max(0, (batas_min - tanah) * 60)) if siram else 0
    cur.execute("INSERT INTO fact_irigasi_mangga (id_tanggal, id_blok, id_cuaca, perkiraan_kelembapan_tanah, perlu_siram, perkiraan_air_liter) VALUES (?, ?, ?, ?, ?, ?)", (id_tgl, id_b, id_cuaca, tanah, siram, air))

conn.commit()
print(pd.read_sql("SELECT b.kode_blok, b.fase_tanaman, f.perkiraan_kelembapan_tanah, f.perlu_siram, f.perkiraan_air_liter, c.suhu_udara_c FROM fact_irigasi_mangga f JOIN dim_blok_kebun b ON f.id_blok=b.id_blok JOIN dim_cuaca c ON f.id_cuaca=c.id_cuaca", conn).to_string(index=False))
conn.close()
