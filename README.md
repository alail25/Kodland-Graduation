# Bot Discord Pemeriksa Hoaks

Proyek final saya di Kodland. Bot Discord yang mengecek apakah sebuah pesan atau screenshot berita punya ciri-ciri hoaks, lalu menjelaskan bagian yang mencurigakan dan cara memeriksanya. Hasilnya perkiraan, bukan pengecekan fakta. Kalau ragu, cek ke sumber resmi seperti [turnbackhoax.id](https://turnbackhoax.id).

## Cara pakai

Ada tiga cara: ketik `$cek` diikuti teks, kirim `$cek` dengan gambar terlampir, atau balas pesan orang lain dengan `$cek`. Bot menjawab dengan tingkat kecurigaan (rendah, sedang, atau tinggi), tanda-tanda yang ditemukan, saran verifikasi, dan artikel bantahan yang mirip kalau ada.

| Perintah | Fungsi |
|---|---|
| `$cek <teks>` | cek teks |
| `$cek` + gambar | cek screenshot atau foto |
| `$cek` (balas pesan lain) | cek pesan yang dibalas |
| `$riwayat` | 5 pengecekan terakhirmu |
| `$hapusriwayat` | hapus riwayatmu |
| `$statistik` | statistik semua pengecekan |
| `$bantuan` | daftar perintah |

Cek teks:

![Cek teks](screenshots/cek-teks.png)

Cek screenshot:

![Cek screenshot](screenshots/cek-gambar.png)

Riwayat dan statistik:

![Riwayat dan statistik](screenshots/riwayat-statistik.png)

<!-- Kalau bot sudah online, tambahkan link undangannya di sini -->

## Cara kerja

Saat ada `$cek`, bot melakukan tiga hal:

1. **Menilai teksnya dengan model yang dilatih sendiri.** Modelnya dibuat dengan scikit-learn (TF-IDF dan regresi logistik) dan dilatih lewat `latih.py` dari judul hoaks dan judul berita asli berbahasa Indonesia. Hasilnya angka "seberapa mirip hoaks".
2. **Mencari tanda-tanda hoaks dengan aturan sederhana**, misalnya huruf kapital berlebihan, tanda seru beruntun, ajakan menyebarkan, dan tidak ada sumber. Tingkat kecurigaan dihitung dari gabungan angka model dan jumlah tanda. Model sendirian tidak bisa menghasilkan tingkat "tinggi", karena model masih sering salah menuduh berita biasa.
3. **Mencari artikel bantahan yang mirip** di [komdigi.go.id](https://www.komdigi.go.id/berita/berita-hoaks) dan [turnbackhoax.id](https://turnbackhoax.id). Daftar judulnya diambil paling sering sejam sekali, lalu dicocokkan dengan kata-kata di teks.

Untuk gambar, bot meminta AI lain menyalin tulisan di gambar dan menceritakan apa yang terlihat. Tulisan itu lalu dinilai dengan cara yang sama seperti teks biasa. AI pembaca gambarnya bukan buatan saya: kalau `GROQ_API_KEY` diisi, yang dipakai [Groq](https://groq.com) (cloud, cepat, laptop tidak terbebani), kalau kosong yang dipakai [Ollama](https://ollama.com) di komputer sendiri.

Tiap pengguna dibatasi satu pengecekan per 10 detik, dan mention seperti `@everyone` dimatikan.

### Data latih

| File di `data/` | Isi | Sumber |
|---|---|---|
| `Scrapping.csv` | judul klaim hoaks 2016-2019 | [jibranfawaid/turnbackhoax-dataset](https://github.com/jibranfawaid/turnbackhoax-dataset) |
| `detik_news_title.csv` | judul berita asli detik.com | [ibamibrahim/dataset-judul-berita-indonesia](https://github.com/ibamibrahim/dataset-judul-berita-indonesia) |
| `tambahan.csv` | judul terbaru dari Komdigi dan turnbackhoax | dikumpulkan `latih.py` tiap dijalankan |

Jumlah data saat ini 4.369 judul (1.519 hoaks, 2.850 bukan hoaks). Pada validasi silang 5 bagian, akurasinya 81%, dan dari semua yang ditebak hoaks, 69% memang hoaks.

## Menjalankan

1. Buat bot di [Discord Developer Portal](https://discord.com/developers/applications), salin tokennya, dan nyalakan Message Content Intent di menu Bot. Undang bot ke server.
2. Unduh proyek dan pasang library:

```bash
git clone https://github.com/alail25/Kodland-Graduation.git
cd Kodland-Graduation
pip install -r requirements.txt
```

3. Salin `.env.example` jadi `.env` dan isi tokennya.
4. Untuk cek gambar, pilih salah satu: buat API key gratis di [console.groq.com](https://console.groq.com) lalu isi `GROQ_API_KEY`, atau pasang [Ollama](https://ollama.com) dan unduh model yang bisa membaca gambar.
5. Jalankan `python bot.py`. Kalau berhasil, terminal menampilkan `Bot aktif sebagai ...`.

`model.joblib` sudah ada di repo, jadi bot bisa langsung jalan. Untuk melatih ulang dengan data terbaru, jalankan `python latih.py`. Pencarian artikel bantahan butuh program `curl` (sudah ada di Windows 10 ke atas).

Isi `.env`:

- `DISCORD_TOKEN`: token bot, wajib diisi
- `GROQ_API_KEY`: kunci Groq untuk membaca gambar, boleh dikosongkan
- `OLLAMA_HOST`: alamat server Ollama, bawaannya `http://localhost:11434`
- `OLLAMA_MODEL`: nama model Ollama, bawaannya `qwen2.5vl:3b`
- `OLLAMA_API_KEY`: boleh dikosongkan

Batas panjang teks, ukuran gambar, dan waktu tunggu ada di bagian atas `bot.py`.

## Kalau bermasalah

- Bot online tapi tidak menjawab `$cek`: Message Content Intent belum dinyalakan.
- `DISCORD_TOKEN belum diisi`: file `.env` belum dibuat atau tokennya kosong.
- "Model belum ada": `model.joblib` tidak ditemukan, jalankan `python latih.py`.
- "Gagal membaca gambar": kunci Groq salah atau tidak ada internet. Kalau memakai Ollama, Ollama belum jalan atau modelnya belum diunduh.
- "Jatah gratis baca gambar untuk menit ini habis": jatah gratis Groq hanya cukup untuk 2-3 gambar per menit, tunggu sebentar.
- "Aku gagal membuka komdigi.go.id" atau turnbackhoax.id: situsnya sedang tidak bisa dibuka, hasil lainnya tetap tampil.

## Batasan

Model hanya menilai gaya tulisan, tidak tahu benar atau tidaknya sebuah klaim. Karena itu berita benar bisa dinilai mencurigakan (contohnya judul berita olahraga atau ekonomi), dan hoaks yang ditulis rapi bisa lolos. Model dilatih dari judul berita, jadi paling cocok untuk teks pendek.

Pencarian artikel bantahan hanya mencocokkan kata dengan judul artikel, dan dari turnbackhoax.id hanya artikel terbaru yang dibaca. "Belum ada artikel bantahan" tidak berarti kabarnya benar.

Pembaca gambar kadang salah menyalin satu-dua kata, dan tidak bisa tahu apakah sebuah foto hasil editan. Gambar tanpa tulisan tidak dinilai tingkat hoaksnya. Kalau satu pesan punya beberapa lampiran, hanya gambar pertama yang dianalisis, dan teks di atas 4000 karakter dipotong. `$statistik` menghitung pengecekan semua pengguna, bukan hanya milik yang mengetik.

## Data yang disimpan

Riwayat disimpan di `riwayat.db` di komputer yang menjalankan bot: ID Discord pengguna, jenis input, 200 karakter pertama dari teks (atau `(screenshot)` untuk gambar), tingkat kecurigaan, dan waktu. Gambarnya sendiri tidak disimpan. Pengguna bisa menghapus riwayatnya dengan `$hapusriwayat`.

Teks dinilai di komputer yang menjalankan bot. Gambar dikirim ke server Groq kalau `GROQ_API_KEY` diisi, dan kata-kata dari teks tidak dikirim ke Komdigi atau turnbackhoax (bot hanya mengunduh daftar judul artikelnya).

## Isi repo

```
bot.py             kode utama bot
model_hoaks.py     model hoaks, pencari tanda hoaks, dan pembaca gambar
latih.py           melatih model, hasilnya model.joblib
sumber.py          pencari artikel bantahan di Komdigi dan turnbackhoax
model.joblib       model hasil latihan
data/              data latih
requirements.txt   daftar library
.env.example       contoh isi .env
.gitignore
LICENSE
README.md
screenshots/       gambar untuk README
```

`riwayat.db` dibuat otomatis saat bot pertama kali jalan, dan `.env` tidak ikut diunggah karena berisi token.

## Yang saya pelajari

Dari proyek ini saya belajar membuat bot Discord dengan discord.py, memakai model lewat Ollama, menyimpan data dengan SQLite, menjaga token tetap aman dengan `.env` dan `.gitignore`, dan memakai Git dan GitHub. Proyek ini dibangun dari bot Discord dan aplikasi Flask yang saya kerjakan sebelumnya di Kodland. Kode tugas-tugas itu tidak saya taruh di sini supaya repo ini hanya berisi proyek final.

## Lisensi dan penulis

MIT, lihat [LICENSE](LICENSE). Dibuat oleh M. Rizqan Almaliky ([alail25](https://github.com/alail25)).
