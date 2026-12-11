# Melatih model pendeteksi hoaks sendiri, hasilnya disimpan ke model.joblib
# Cara pakai: python latih.py
# Tiap dijalankan, judul artikel terbaru dari komdigi.go.id dan turnbackhoax.id ikut
# ditambahkan ke data/tambahan.csv, jadi makin sering dijalankan datanya makin banyak.
#
# Data latih (folder data/):
# - Scrapping.csv         : judul klaim hoaks 2016-2019 dari turnbackhoax.id
#                           (github.com/jibranfawaid/turnbackhoax-dataset)
# - detik_news_title.csv  : judul berita asli detik.com 2020 sebagai contoh valid
#                           (github.com/ibamibrahim/dataset-judul-berita-indonesia)
# - tambahan.csv          : judul terbaru yang dikumpulkan skrip ini (kolom: label, judul)

import csv
import os
import random
import re

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import cross_val_predict
from sklearn.pipeline import make_pipeline, make_union

import sumber
from model_hoaks import FILE_MODEL, bersihkan

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FILE_TAMBAHAN = os.path.join(FOLDER, "tambahan.csv")
JUMLAH_DETIK = 2000   # berita detik yang diambil acak, supaya tidak jauh lebih banyak dari hoaks
HALAMAN_TBH = 10      # jumlah halaman daftar artikel turnbackhoax.id yang dibaca tiap latihan

# kategori di komdigi.go.id yang isinya berita resmi (dipakai sebagai contoh valid)
KATEGORI_VALID = {"siaran-pers", "artikel-gpr", "berita-pemerintahan", "berita-komdigi"}


def baca_judul_situs(isi):
    # mengubah isi sitemap Komdigi / halaman turnbackhoax menjadi daftar (label, judul), 1 = hoaks
    hasil = []
    for kategori, judul in re.findall(r"komdigi\.go\.id/berita/([a-z-]+)/detail/([a-z0-9-]+)", isi):
        judul = judul.replace("-", " ")
        if kategori == "berita-hoaks":
            # kata "hoaks" di depan dibuang supaya model tidak menyontek labelnya
            hasil.append((1, re.sub(r"^(hoaks|disinformasi) ", "", judul)))
        elif kategori in KATEGORI_VALID:
            hasil.append((0, judul))
    for tanda, judul in re.findall(r"turnbackhoax\.id/articles/\d+-(salah|penipuan)-([a-z0-9-]+)", isi):
        hasil.append((1, judul.replace("-", " ")))
    return hasil


def perbarui_tambahan():
    # ambil judul terbaru dari kedua situs lalu gabungkan dengan yang sudah tersimpan
    data = []
    if os.path.exists(FILE_TAMBAHAN):
        with open(FILE_TAMBAHAN, encoding="utf-8", newline="") as f:
            data = [(int(label), judul) for label, judul in csv.reader(f)]
    try:
        isi = sumber.unduh(
            ["https://www.komdigi.go.id/sitemap.xml"]
            + [f"https://turnbackhoax.id/articles?page={n}" for n in range(1, HALAMAN_TBH + 1)]
        )
        # hanya judul yang belum pernah tersimpan yang ditambahkan
        sudah_ada = set(data)
        baru = []
        for butir in baca_judul_situs(isi):
            if butir not in sudah_ada:
                baru.append(butir)
                sudah_ada.add(butir)
        data += baru
        with open(FILE_TAMBAHAN, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(data)
        print(f"Data baru dari situs: {len(baru)} judul (total tersimpan {len(data)})")
    except Exception as e:
        print("Gagal mengambil data baru, memakai data yang sudah ada:", e)
    return data


def baca_data():
    hoaks, valid = [], []

    # label 0 = hoaks (judulnya adalah klaim hoaks itu sendiri), label 1 = artikel klarifikasi
    with open(os.path.join(FOLDER, "Scrapping.csv"), encoding="cp1252", errors="replace") as f:
        for baris in csv.reader(f, delimiter=";"):
            if baris[0] == "0":
                # sebagian judul punya terjemahan Inggris setelah " | ", buang
                hoaks.append(baris[1].split(" | ")[0])
            elif baris[0] == "1":
                valid.append(baris[1])

    with open(os.path.join(FOLDER, "detik_news_title.csv"), encoding="utf-8", errors="replace") as f:
        judul = [baris["title"] for baris in csv.DictReader(f)]
    random.seed(42)
    valid += random.sample(judul, JUMLAH_DETIK)

    for label, judul in perbarui_tambahan():
        if label == 1:
            hoaks.append(judul)
        else:
            valid.append(judul)

    teks = [bersihkan(t) for t in hoaks + valid]
    label = [1] * len(hoaks) + [0] * len(valid)  # 1 = hoaks
    return teks, label


def buat_model():
    # gabungan fitur kata dan potongan huruf, lalu regresi logistik
    fitur = make_union(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2),
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2),
    )
    return make_pipeline(fitur, LogisticRegression(max_iter=1000, class_weight="balanced"))


if __name__ == "__main__":
    teks, label = baca_data()
    print(f"Jumlah data: {len(teks)} (hoaks {sum(label)}, valid {len(label) - sum(label)})")

    # validasi silang: data dibagi 5, tiap bagian diuji oleh model yang tidak pernah melihatnya
    tebakan = cross_val_predict(buat_model(), teks, label, cv=5)
    print("\nHasil validasi silang 5 bagian:")
    print(classification_report(label, tebakan, target_names=["valid", "hoaks"]))

    # model final dilatih dengan semua data
    model = buat_model()
    model.fit(teks, label)
    joblib.dump(model, FILE_MODEL)
    print("Model disimpan ke", FILE_MODEL)
