# Bot Discord pemeriksa hoaks
# Cara pakai: $cek <teks>, $cek + lampiran gambar, atau balas sebuah pesan dengan $cek

import asyncio
import os
import sqlite3
import discord
from discord.ext import commands
from dotenv import load_dotenv
from ollama import AsyncClient

import model_hoaks
import sumber

# ambil token dan setting dari file .env
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY")
MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5vl:3b")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")  # kalau diisi, gambar dibaca Groq (cloud), bukan Ollama

# pengaturan batas
BATAS_TEKS = 4000              # maksimal karakter teks yang dianalisis
BATAS_GAMBAR = 5 * 1024 * 1024 # maksimal ukuran gambar (5 MB)
WAKTU_TUNGGU = 520             # maksimal detik menunggu jawaban AI

# file database disimpan di folder yang sama dengan bot.py
FILE_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "riwayat.db")

# Penilaian hoaks memakai model buatan sendiri (model_hoaks.py, dilatih lewat latih.py).
# Gambar dilihat AI lain (Groq kalau GROQ_API_KEY diisi, kalau tidak Ollama di laptop):
# AI itu menyalin teksnya dan menceritakan apa yang terlihat.

# emoji untuk tiap tingkat
emoji = {"rendah": "🟢", "sedang": "🟡", "tinggi": "🔴", "tidak diketahui": "⚪"}

# setup bot
# allowed_mentions.none() supaya bot tidak bisa dipakai untuk spam @everyone
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(
    command_prefix="$",
    intents=intents,
    help_command=None,
    allowed_mentions=discord.AllowedMentions.none(),
)

# koneksi ke ollama
if OLLAMA_API_KEY:
    client = AsyncClient(host=OLLAMA_HOST, headers={"Authorization": f"Bearer {OLLAMA_API_KEY}"})
else:
    client = AsyncClient(host=OLLAMA_HOST)


# ---------- database ----------

def buka_db():
    return sqlite3.connect(FILE_DB)


def buat_tabel():
    db = buka_db()
    db.execute("""CREATE TABLE IF NOT EXISTS pengecekan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        jenis TEXT,
        isi TEXT,
        tingkat TEXT,
        waktu TEXT DEFAULT (datetime('now', 'localtime'))
    )""")
    db.commit()
    db.close()


def simpan(user_id, jenis, isi, tingkat):
    db = buka_db()
    db.execute(
        "INSERT INTO pengecekan (user_id, jenis, isi, tingkat) VALUES (?, ?, ?, ?)",
        (str(user_id), jenis, isi, tingkat),
    )
    db.commit()
    db.close()


# ---------- fungsi bantu ----------

def potong_pesan(teks):
    # discord cuma bisa kirim 2000 karakter per pesan
    hasil = []
    while len(teks) > 1900:
        hasil.append(teks[:1900])
        teks = teks[1900:]
    hasil.append(teks)
    return hasil


def cari_gambar(pesan):
    # ambil lampiran pertama yang berupa gambar, kalau tidak ada hasilnya None
    for lampiran in pesan.attachments:
        if lampiran.content_type and lampiran.content_type.startswith("image"):
            return lampiran
    return None


# ---------- event ----------

@bot.event
async def on_ready():
    buat_tabel()
    await bot.change_presence(activity=discord.Game(name="$bantuan"))
    print(f"Bot aktif sebagai {bot.user}")


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send(f"⏳ Tunggu {int(error.retry_after) + 1} detik lagi ya.")
    elif isinstance(error, commands.CommandNotFound):
        pass
    else:
        print("Error command:", error)
        await ctx.send("❌ Terjadi kesalahan. Coba lagi sebentar.")


# ---------- command ----------

@bot.command()
@commands.cooldown(1, 10, commands.BucketType.user)
async def cek(ctx, *, teks=""):
    teks = teks.strip()
    gambar = cari_gambar(ctx.message)

    # kalau perintah ini membalas pesan lain, ambil isi pesan yang dibalas
    balasan = None
    if ctx.message.reference:
        balasan = ctx.message.reference.resolved
        if balasan is None and ctx.message.reference.message_id:
            try:
                balasan = await ctx.channel.fetch_message(ctx.message.reference.message_id)
            except discord.HTTPException:
                balasan = None
    if isinstance(balasan, discord.Message):
        if teks == "":
            teks = balasan.content.strip()
        if gambar is None:
            gambar = cari_gambar(balasan)

    if teks == "" and gambar is None:
        await ctx.send(
            "Kirim teks atau gambar dulu.\n"
            "Contoh: `$cek BREAKING!!! SEBARKAN SEKARANG!!!`\n"
            "Atau balas pesan seseorang dengan `$cek`."
        )
        return

    if gambar and gambar.size > BATAS_GAMBAR:
        await ctx.send("⚠️ Gambar terlalu besar. Maksimal 5 MB.")
        return

    terpotong = len(teks) > BATAS_TEKS
    teks = teks[:BATAS_TEKS]

    pesan = await ctx.send("🔎 Sebentar ya, aku cek dulu...")

    jenis = "teks"
    teks_dinilai = teks
    deskripsi = ""
    if gambar:
        jenis = "gambar"
        try:
            data_gambar = await gambar.read()
            # batasi waktu tunggu supaya bot tidak menggantung kalau AI lama merespons
            if GROQ_API_KEY:
                data_gambar = model_hoaks.kecilkan_gambar(data_gambar, model_hoaks.SISI_GROQ)
                mentah = await asyncio.wait_for(
                    model_hoaks.lihat_gambar_groq(data_gambar, GROQ_API_KEY), timeout=60
                )
            else:
                data_gambar = model_hoaks.kecilkan_gambar(data_gambar)
                respons = await asyncio.wait_for(
                    client.chat(
                        model=MODEL,
                        messages=[{"role": "user", "content": model_hoaks.PROMPT_GAMBAR, "images": [data_gambar]}],
                        # supaya ringan: jawaban dibatasi, dan model langsung dilepas dari RAM setelah dipakai
                        options={"num_ctx": 2048, "num_predict": 250},
                        keep_alive=0,
                    ),
                    timeout=WAKTU_TUNGGU,
                )
                mentah = respons["message"]["content"]
            teks_gambar, deskripsi = model_hoaks.pisah_jawaban_gambar(mentah)
        except asyncio.TimeoutError:
            await pesan.edit(content="⌛ AI terlalu lama membaca gambar. Coba lagi nanti.")
            return
        except Exception as e:
            print("Error saat memanggil AI:", e)
            if "429" in str(e):
                # jatah gratis Groq cuma cukup untuk 2-3 gambar per menit
                await pesan.edit(content="⏳ Jatah gratis baca gambar untuk menit ini habis. Coba lagi semenit lagi ya.")
                return
            penyebab = "Cek GROQ_API_KEY dan koneksi internet." if GROQ_API_KEY else "Pastikan Ollama sudah berjalan."
            await pesan.edit(content="❌ Gagal membaca gambar. " + penyebab)
            return

        if teks_gambar == "" and deskripsi == "":
            await pesan.edit(content="⚠️ Aku tidak bisa mengenali isi gambarnya.")
            return
        # yang dinilai model: tulisan di gambar ditambah teks dari pengguna
        teks_dinilai = (teks_gambar + "\n" + teks).strip()
        if teks_dinilai == "":
            # gambarnya tidak punya tulisan, pakai deskripsinya untuk mencari artikel bantahan
            teks_dinilai = deskripsi
        teks_dinilai = teks_dinilai[:BATAS_TEKS]

    if gambar and teks_gambar == "" and teks == "":
        # gambar tanpa tulisan: tidak ada teks yang bisa dinilai model
        tingkat = "tidak diketahui"
        jawaban = (
            "Gambarnya tidak punya tulisan, jadi aku tidak bisa menilai tingkat hoaksnya. "
            "Kalau ada keterangan yang menyertai gambar ini, kirim juga teksnya ya."
        )
    else:
        try:
            tingkat, jawaban = model_hoaks.analisis(teks_dinilai)
        except FileNotFoundError:
            await pesan.edit(content="❌ Model belum ada. Jalankan `python latih.py` dulu.")
            return

    if deskripsi:
        jawaban = f"🖼️ Yang kulihat di gambar: {deskripsi}\n\n" + jawaban

    # cari artikel bantahan yang mirip di komdigi.go.id dan turnbackhoax.id
    # (pengambilan pertama tiap jam bisa makan waktu sampai setengah menit)
    try:
        teks_dicari = teks_dinilai + "\n" + deskripsi
        mirip, gagal = await asyncio.wait_for(asyncio.to_thread(sumber.cari, teks_dicari), timeout=150)
    except Exception as e:
        print("Error saat mencari artikel bantahan:", e)
        mirip, gagal = [], list(sumber.SUMBER)
    if mirip:
        jawaban += "\n\n📰 Aku nemu artikel bantahan yang mirip:"
        for judul, alamat in mirip:
            jawaban += f"\n- {judul} <{alamat}>"
    else:
        jawaban += "\n\n📰 Aku sudah cari di komdigi.go.id dan turnbackhoax.id, tapi belum ada artikel bantahan yang mirip."
    if gagal:
        jawaban += f"\n(Maaf, aku gagal membuka {' dan '.join(gagal)}.)"

    if terpotong:
        jawaban += f"\n\n(Catatan: teks dipotong sampai {BATAS_TEKS} karakter.)"

    if teks:
        simpan(ctx.author.id, jenis, teks[:200], tingkat)
    else:
        simpan(ctx.author.id, jenis, "(screenshot)", tingkat)

    bagian = potong_pesan(f"{emoji[tingkat]} **Hasil Pengecekan**\n\n{jawaban}")
    await pesan.edit(content=bagian[0])
    for b in bagian[1:]:
        await ctx.send(b)


@bot.command()
async def riwayat(ctx):
    db = buka_db()
    data = db.execute(
        "SELECT jenis, isi, tingkat, waktu FROM pengecekan WHERE user_id = ? ORDER BY id DESC LIMIT 5",
        (str(ctx.author.id),),
    ).fetchall()
    db.close()

    if len(data) == 0:
        await ctx.send("Kamu belum pernah mengecek apa-apa.")
        return

    teks = "📜 **5 pengecekan terakhirmu**\n"
    for jenis, isi, tingkat, waktu in data:
        isi = isi[:60].replace("\n", " ")
        teks += f"{emoji.get(tingkat, '⚪')} [{waktu[:16]}] ({jenis}) {isi}\n"
    await ctx.send(teks)


@bot.command()
async def hapusriwayat(ctx):
    # menghapus riwayat milik pengguna yang mengetik perintah ini saja
    db = buka_db()
    hasil = db.execute("DELETE FROM pengecekan WHERE user_id = ?", (str(ctx.author.id),))
    jumlah = hasil.rowcount
    db.commit()
    db.close()
    await ctx.send(f"🗑️ {jumlah} riwayat milikmu sudah dihapus.")


@bot.command()
async def statistik(ctx):
    db = buka_db()
    total = db.execute("SELECT COUNT(*) FROM pengecekan").fetchone()[0]
    per_tingkat = db.execute("SELECT tingkat, COUNT(*) FROM pengecekan GROUP BY tingkat").fetchall()
    per_jenis = db.execute("SELECT jenis, COUNT(*) FROM pengecekan GROUP BY jenis").fetchall()
    db.close()

    if total == 0:
        await ctx.send("Belum ada data pengecekan.")
        return

    teks = f"📊 **Statistik Pengecekan**\nTotal: **{total}**\n\nTingkat kecurigaan:\n"
    for tingkat, jumlah in per_tingkat:
        teks += f"{emoji.get(tingkat, '⚪')} {tingkat}: {jumlah}\n"
    teks += "\nJenis input:\n"
    for jenis, jumlah in per_jenis:
        teks += f"• {jenis}: {jumlah}\n"
    await ctx.send(teks)


@bot.command()
async def bantuan(ctx):
    await ctx.send(
        "🔎 **Bot Pemeriksa Hoaks**\n\n"
        "`$cek <teks>` - cek teks\n"
        "`$cek` + gambar - cek screenshot atau foto\n"
        "`$cek` (balas pesan orang lain) - cek pesan yang dibalas\n"
        "`$riwayat` - 5 pengecekan terakhirmu\n"
        "`$hapusriwayat` - hapus riwayatmu\n"
        "`$statistik` - statistik semua pengecekan\n"
        "`$bantuan` - menu ini\n\n"
        "Setiap `$cek` juga mencari artikel bantahan yang mirip di komdigi.go.id dan turnbackhoax.id.\n\n"
        "⚠️ Hasilnya hanya perkiraan, bukan pengecekan fakta. "
        "Selalu verifikasi ke sumber resmi seperti turnbackhoax.id."
    )


if TOKEN is None:
    print("DISCORD_TOKEN belum diisi. Salin .env.example jadi .env lalu isi tokennya.")
else:
    bot.run(TOKEN)
