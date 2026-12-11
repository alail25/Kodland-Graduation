# Mencari artikel bantahan hoaks yang mirip dengan teks yang dicek, di dua situs:
# - komdigi.go.id  : daftar artikel "Berita Hoaks" dari sitemap resminya
# - turnbackhoax.id: artikel terbaru dari 5 halaman pertama daftar artikelnya
# Judul artikel dibaca dari alamatnya, lalu dicocokkan dengan kata-kata di teks.

import re
import subprocess
import time

UMUR_CACHE = 3600  # detik, daftar artikel diambil ulang paling cepat sejam sekali

SUMBER = {
    "komdigi.go.id": {
        "alamat": ["https://www.komdigi.go.id/sitemap.xml"],
        "pola": r"https://www\.komdigi\.go\.id/berita/berita-hoaks/detail/([a-z0-9-]+)",
    },
    "turnbackhoax.id": {
        "alamat": [f"https://turnbackhoax.id/articles?page={n}" for n in range(1, 6)],
        "pola": r"https://turnbackhoax\.id/articles/\d+-([a-z0-9-]+)",
    },
}

# kata yang terlalu umum untuk dijadikan patokan kemiripan
KATA_UMUM = {
    "hoaks", "salah", "foto", "video", "disinformasi", "yang", "dan", "dari", "untuk", "dengan",
    "pada", "akan", "karena", "oleh", "dalam", "atau", "ini", "itu", "tidak", "ada", "bisa",
    "sudah", "jadi", "juga", "para", "saat", "akibat", "terkait", "sebagai", "kepada", "telah",
    "baru",
}

_cache = {}  # nama sumber -> (waktu ambil, daftar artikel)


def kata_penting(teks):
    return {k for k in re.findall(r"[a-z0-9]+", teks.lower()) if len(k) >= 3 and k not in KATA_UMUM}


def unduh(daftar_alamat):
    # pakai curl karena komdigi.go.id menolak permintaan dari library Python
    return subprocess.run(
        ["curl", "-sfL", "--max-time", "30"] + daftar_alamat,
        capture_output=True, check=True, timeout=300,
    ).stdout.decode("utf-8", errors="replace")


def ambil_artikel(nama):
    # hasil: daftar (judul, alamat) dari satu sumber
    waktu, artikel = _cache.get(nama, (0, []))
    if time.time() - waktu < UMUR_CACHE:
        return artikel
    try:
        isi = unduh(SUMBER[nama]["alamat"])
    except Exception:
        # kalau gagal, coba lagi 5 menit kemudian (bukan di setiap perintah $cek)
        _cache[nama] = (time.time() - UMUR_CACHE + 300, [])
        raise
    artikel = []
    for cocok in re.finditer(SUMBER[nama]["pola"], isi):
        butir = (cocok.group(1).replace("-", " "), cocok.group(0))
        if butir not in artikel:
            artikel.append(butir)
    _cache[nama] = (time.time(), artikel)
    return artikel


def cocokkan(teks, artikel, maksimal=3):
    # artikel dianggap mirip kalau minimal 3 kata pentingnya, dan separuh judulnya, ada di teks
    kata_teks = kata_penting(teks)
    hasil = []
    for judul, alamat in artikel:
        kata_judul = kata_penting(judul)
        sama = len(kata_judul & kata_teks)
        if sama >= 3 and sama / len(kata_judul) >= 0.5:
            hasil.append((sama / len(kata_judul), judul, alamat))
    hasil.sort(reverse=True)
    return [(judul, alamat) for _, judul, alamat in hasil[:maksimal]]


def cari(teks):
    # hasil: (daftar artikel mirip dari semua sumber, daftar sumber yang gagal dibuka)
    semua, gagal = [], []
    for nama in SUMBER:
        try:
            semua += ambil_artikel(nama)
        except Exception as e:
            print(f"Gagal mengambil daftar artikel {nama}:", e)
            gagal.append(nama)
    return cocokkan(teks, semua), gagal


if __name__ == "__main__":
    # cek cepat tanpa internet: python sumber.py
    contoh = [
        ("hoaks video luhut marah karena dikaitkan dengan kasus makar", "a"),
        ("salah felix siauw bergabung dengan psi", "b"),
    ]
    assert cocokkan("Viral! Luhut marah besar karena dikaitkan kasus makar", contoh) == [contoh[0]]
    assert cocokkan("katanya Felix Siauw sekarang bergabung ke PSI ya?", contoh) == [contoh[1]]
    assert cocokkan("Harga cabai naik menjelang lebaran", contoh) == []
    print("ok")
