# Model hoaks buatan sendiri (dilatih lewat latih.py) + pencari tanda-tanda hoaks

import base64
import io
import os
import random
import re

import aiohttp
import joblib
from PIL import Image

FILE_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.joblib")

_model = None


def bersihkan(teks):
    # buang tanda kutip dan simbol aneh supaya model tidak menghafal gaya penulisan sumber data
    teks = re.sub(r"[^\w\s!?.,%-]", " ", teks)
    return re.sub(r"\s+", " ", teks).strip().lower()


def peluang_hoaks(teks):
    # angka 0 sampai 1, makin besar makin mirip hoaks menurut model
    global _model
    if _model is None:
        # aman: model.joblib dibuat sendiri oleh latih.py, jangan muat file joblib dari orang lain
        _model = joblib.load(FILE_MODEL)
    return float(_model.predict_proba([bersihkan(teks)])[0][1])


def cari_tanda(teks):
    # tanda-tanda hoaks yang bisa dicek dengan aturan sederhana
    tanda = []
    kecil = teks.lower()
    huruf = [h for h in teks if h.isalpha()]

    if len(huruf) >= 20 and sum(h.isupper() for h in huruf) / len(huruf) > 0.5:
        tanda.append("huruf kapital berlebihan")
    if re.search(r"[!?]{2,}", teks) or teks.count("!") >= 3:
        tanda.append("tanda seru/tanya berlebihan")
    if re.search(r"\b(sebarkan|viralkan|bagikan|share|forward|teruskan)\b", kecil):
        tanda.append("ada ajakan menyebarkan")
    if re.search(r"\b(awas|waspada|bahaya|darurat|breaking|gawat|segera|sebelum dihapus|terbongkar)\b", kecil):
        tanda.append("bahasa provokatif atau menakut-nakuti")
    if re.search(r"\b(100%|pasti|dijamin|ampuh|terbukti|rahasia|menyembuhkan)\b|100%", kecil):
        tanda.append("klaim berlebihan tanpa data")
    if len(teks) > 150 and not re.search(r"https?://|\b(sumber|menurut|dilansir|dikutip)\b", kecil):
        tanda.append("tidak ada sumber yang jelas")
    return tanda


def analisis(teks):
    # menghasilkan (tingkat, jawaban) dengan format yang sama seperti jawaban AI sebelumnya
    peluang = peluang_hoaks(teks)
    tanda = cari_tanda(teks)

    # nilai akhir: model paling banyak menyumbang 0.6 karena masih sering salah menuduh
    # berita biasa, jadi tingkat "tinggi" hanya muncul kalau ada tanda yang ditemukan juga
    nilai = min(1.0, 0.6 * peluang + 0.15 * len(tanda))
    if nilai >= 0.7:
        tingkat = "tinggi"
    elif nilai >= 0.4:
        tingkat = "sedang"
    else:
        tingkat = "rendah"

    # jawaban ditulis seperti orang ngobrol, pembukanya dipilih acak supaya tidak kaku
    pembuka = {
        "tinggi": ["Waduh, yang ini mencurigakan banget.", "Hati-hati ya, ini mirip sekali dengan pola hoaks."],
        "sedang": ["Hmm, yang ini agak mencurigakan.", "Aku belum yakin sama yang ini, ada yang janggal."],
        "rendah": ["Sejauh yang kulihat, ini kelihatannya aman.", "Menurutku ini tidak terlalu mencurigakan."],
    }
    baris = [
        random.choice(pembuka[tingkat]),
        f"Tingkat kecurigaan: **{tingkat}** (menurut modelku {peluang:.0%} mirip hoaks).",
        "",
    ]
    if tanda:
        baris.append("Yang bikin aku curiga:")
        baris += [f"- {t}" for t in tanda]
    else:
        baris.append("Aku tidak menemukan tanda-tanda hoaks yang jelas di teksnya.")
    baris += [
        "",
        "Sebelum percaya atau meneruskannya, coba cek dulu di turnbackhoax.id atau cekfakta.com, "
        "dan cari kabar yang sama di media resmi.",
        "Ingat ya, ini cuma perkiraanku. Tetap verifikasi ke sumber resmi.",
    ]
    return tingkat, "\n".join(baris)


# perintah untuk AI yang melihat gambar (Groq atau Ollama)
PROMPT_GAMBAR = (
    "Lihat gambar ini lalu jawab dalam bahasa Indonesia, dua baris saja.\n"
    "Baris pertama diawali 'TEKS:' lalu salinan semua tulisan yang ada di gambar. "
    "Kalau gambarnya tidak punya tulisan, tulis 'TEKS: -'.\n"
    "Baris kedua diawali 'GAMBAR:' lalu satu atau dua kalimat tentang apa yang terlihat "
    "(orang, tempat, benda, kejadian)."
)


# ukuran sisi terpanjang gambar (piksel) sebelum dikirim ke AI
SISI_OLLAMA = 768   # di laptop: makin kecil makin ringan, tapi tulisan kecil makin sulit terbaca
SISI_GROQ = 1536    # di Groq ukuran gambar tidak menambah hitungan jatah, jadi boleh lebih besar


def kecilkan_gambar(data, sisi=SISI_OLLAMA):
    # gambar besar dikecilkan dulu supaya AI tidak lama membacanya
    gambar = Image.open(io.BytesIO(data)).convert("RGB")
    gambar.thumbnail((sisi, sisi))
    hasil = io.BytesIO()
    gambar.save(hasil, "JPEG", quality=85)
    return hasil.getvalue()


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "qwen/qwen3.8-27b"  # model Groq yang bisa melihat gambar


async def lihat_gambar_groq(data, kunci, url=GROQ_URL):
    # kirim gambar ke Groq (cloud) supaya laptop tidak terbebani, hasilnya teks jawaban AI
    gambar_base64 = base64.b64encode(data).decode()
    pesan = {
        "role": "user",
        "content": [
            {"type": "text", "text": PROMPT_GAMBAR},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + gambar_base64}},
        ],
    }
    # jatah gratis Groq cuma 1000 token jawaban per menit, jadi panjang jawaban dibatasi
    isi = {"model": GROQ_MODEL, "messages": [pesan], "max_completion_tokens": 400}
    kepala = {"Authorization": "Bearer " + kunci}

    async with aiohttp.ClientSession() as sesi:
        async with sesi.post(url, json=isi, headers=kepala) as respons:
            if respons.status != 200:
                keterangan = await respons.text()
                raise RuntimeError(f"Groq menjawab {respons.status}: {keterangan[:200]}")
            hasil = await respons.json()
            return hasil["choices"][0]["message"]["content"] or ""


def pisah_jawaban_gambar(jawaban):
    # jawaban AI pembaca gambar berbentuk "TEKS: ... GAMBAR: ...", hasilnya (teks, deskripsi)
    cocok = re.search(r"TEKS\s*:(.*?)GAMBAR\s*:(.*)", jawaban, re.DOTALL | re.IGNORECASE)
    if not cocok:
        # AI tidak mengikuti format, anggap semuanya tulisan di gambar
        return jawaban.strip(), ""
    teks = cocok.group(1).strip(" \n*")
    # model kecil kadang malah mengulang perintahnya, itu bukan tulisan di gambar
    if teks in ("-", "") or teks.lower() in PROMPT_GAMBAR.lower():
        teks = ""
    return teks, cocok.group(2).strip(" \n*")


if __name__ == "__main__":
    assert pisah_jawaban_gambar("TEKS: AWAS!!!\nGAMBAR: Dua orang berdiri.") == ("AWAS!!!", "Dua orang berdiri.")
    assert pisah_jawaban_gambar("**TEKS:** -\n**GAMBAR:** Sebuah pasar.") == ("", "Sebuah pasar.")
    besar = io.BytesIO()
    Image.new("RGB", (1920, 1080), "white").save(besar, "PNG")
    assert Image.open(io.BytesIO(kecilkan_gambar(besar.getvalue()))).size == (768, 432)
    assert pisah_jawaban_gambar("halo") == ("halo", "")
    assert pisah_jawaban_gambar("TEKS: salinan semua tulisan yang ada di gambar\nGAMBAR: Rumah.") == ("", "Rumah.")
    # cek cepat: python model_hoaks.py
    hoaks = "BREAKING!!! Vaksin covid mengandung chip 5G, SEBARKAN sebelum dihapus!!!"
    berita = "Bank Indonesia menahan suku bunga acuan di level 6 persen"
    assert "ada ajakan menyebarkan" in cari_tanda(hoaks)
    assert cari_tanda(berita) == []
    assert peluang_hoaks(hoaks) > peluang_hoaks(berita)
    print(analisis(hoaks)[1])
    print(analisis(berita)[1])
