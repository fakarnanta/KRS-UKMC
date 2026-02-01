import streamlit as st
import pdfplumber
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import io
import re

st.set_page_config(page_title="Jadwal UKMC Estetik", layout="centered", page_icon="📅")

def extract_schedule_ukmc(text):
    """
    Fungsi khusus untuk parsing format KRS UKMC.
    Format kolom: NO | HARI | MATA KULIAH | KELAS | WAKTU | RUANG
    """
    
    # 1. Ambil Info Mahasiswa
    # Mencari pola "Nama Lengkap : NAMA" dan "NIM : ANGKA"
    # Source [6] menunjukkan label "Nama Lengkap" dan "NIM"
    nama_match = re.search(r"Nama Lengkap\s*[:]\s*([A-Z\s]+)", text, re.IGNORECASE)
    nim_match = re.search(r"NIM\s*[:]\s*(\d+)", text, re.IGNORECASE)
    prodi_match = re.search(r"Program Studi\s*[:]\s*([A-Z\s]+)", text, re.IGNORECASE)

    student_info = {
        "nama": nama_match.group(1).strip().title() if nama_match else "Mahasiswa UKMC",
        "nim": nim_match.group(1).strip() if nim_match else "-",
        "prodi": prodi_match.group(1).strip().title() if prodi_match else "-"
    }

    # 2. Parsing Tabel Jadwal
    # Kita cari baris yang mengandung pola waktu "HH:MM-HH:MM" (contoh: 12:30-14:10) 
    final_rows = []
    
    lines = text.split('\n')
    
    # Regex untuk memisahkan komponen baris
    # Pola: [NO] [HARI] [NAMA MATKUL] [KELAS] [WAKTU] [RUANG]
    # Strategi: Anchor pada WAKTU karena formatnya paling unik (\d{2}:\d{2}-\d{2}:\d{2})
    
    for line in lines:
        # Cari pola waktu (contoh: 07:30-09:10)
        time_match = re.search(r"(\d{1,2}[:.]\d{2}\s*-\s*\d{1,2}[:.]\d{2})", line)
        
        if time_match:
            try:
                waktu_raw = time_match.group(1).replace(" ", "") # 12:30-14:10
                
                # Pisahkan teks berdasarkan waktu
                parts = line.split(time_match.group(0))
                left_part = parts[0].strip() # Isinya: No, Hari, Matkul, Kelas
                right_part = parts[1].strip() # Isinya: Ruang
                
                # Parsing Bagian Kiri (No, Hari, Matkul, Kelas)
                # Regex: Angka spasi HARI spasi MATKUL spasi KELAS(biasanya alfanumerik di akhir)
                left_regex = r"^\d+\s+(SENIN|SELASA|RABU|KAMIS|JUMAT|SABTU|MINGGU)\s+(.+?)\s+([A-Z0-9]+)$"
                left_match = re.search(left_regex, left_part, re.IGNORECASE)
                
                if left_match:
                    hari = left_match.group(1).upper()
                    matkul = left_match.group(2).strip()
                    kelas = left_match.group(3).strip()
                    ruang = right_part
                    
                    final_rows.append({
                        "Hari": hari,
                        "Jam Ke": "-", # Tidak relevan di UKMC karena waktu eksplisit
                        "Pukul": waktu_raw,
                        "Mata Kuliah": matkul,
                        "Ruang": ruang,
                        "Kelas": kelas
                    })
            except Exception as e:
                # Skip jika gagal parsing baris tertentu
                print(f"Error parsing line: {line} -> {e}")
                continue

    # Urutan Hari untuk Sorting
    hari_order = {"SENIN":1, "SELASA":2, "RABU":3, "KAMIS":4, "JUMAT":5, "SABTU":6, "MINGGU":7}
    
    if final_rows:
        df = pd.DataFrame(final_rows)
        # Hapus duplikat jika ada
        df = df.drop_duplicates(subset=['Hari', 'Pukul', 'Mata Kuliah'])
        
        # Sorting
        df['Hari_Sort'] = df['Hari'].map(hari_order)
        # Ambil jam awal untuk sorting (misal 12:30 diambil 12)
        df['Jam_Sort'] = df['Pukul'].apply(lambda x: int(x.split(':')[0]) if ':' in x else 0)
        
        df = df.sort_values(by=['Hari_Sort', 'Jam_Sort']).drop(['Hari_Sort', 'Jam_Sort'], axis=1)
        
        return student_info, df
    else:
        return student_info, pd.DataFrame()

def parse_time_to_float(time_str):
    if not time_str: return 0.0
    try:
        # Format UKMC pakai titik dua (:), kita ganti jadi titik (.) untuk float
        t = str(time_str).strip().replace(":", ".")
        parts = t.split(".")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        return hour + (minute / 60.0)
    except (ValueError, IndexError):
        return 0.0

def generate_aesthetic_image(df, info, font_reg="PlusJakartaSans-Regular.ttf", font_bold="PlusJakartaSans-Bold.ttf"):
    # --- KONFIGURASI GAMBAR ---
    IMG_WIDTH = 1200
    HEADER_HEIGHT = 180 # Sedikit diperbesar untuk info Prodi
    START_HOUR = 7   
    END_HOUR = 18    # Disesuaikan dengan jadwal sore UKMC
    
    PX_PER_HOUR = 100 # Diperbesar biar tulisan lebih lega
    GRID_HEIGHT = (END_HOUR - START_HOUR) * PX_PER_HOUR
    IMG_HEIGHT = HEADER_HEIGHT + GRID_HEIGHT + 50 

    # Layout Kolom Hari
    DAYS = ["SENIN", "SELASA", "RABU", "KAMIS", "JUMAT"] # Tambah SABTU jika perlu
    LEFT_MARGIN = 100 
    COL_WIDTH = (IMG_WIDTH - LEFT_MARGIN - 50) / len(DAYS)

    # Warna Palette (Pastel)
    COLORS = [
        (254, 240, 138), (186, 230, 253), (251, 207, 232), 
        (187, 247, 208), (221, 214, 254), (253, 186, 116)
    ]
    
    img = Image.new("RGB", (int(IMG_WIDTH), int(IMG_HEIGHT)), "white")
    draw = ImageDraw.Draw(img)

    # LOAD FONT
    try:
        font_header = ImageFont.truetype(font_bold, 40)
        font_sub = ImageFont.truetype(font_reg, 24)
        font_day = ImageFont.truetype(font_bold, 20)
        font_time = ImageFont.truetype(font_reg, 16)
        font_block_title = ImageFont.truetype(font_bold, 16)
        font_block_desc = ImageFont.truetype(font_reg, 14)
    except:
        font_header = font_sub = font_day = font_time = font_block_title = font_block_desc = ImageFont.load_default()

    # --- GRID & JAM ---
    grid_start_y = HEADER_HEIGHT

    # Garis Horizontal & Label Jam
    for h in range(START_HOUR, END_HOUR + 1):
        y_pos = grid_start_y + (h - START_HOUR) * PX_PER_HOUR
        draw.line([LEFT_MARGIN, y_pos, IMG_WIDTH - 50, y_pos], fill=(226, 232, 240), width=1)
        
        # Label Jam (07.00, 08.00 dst)
        time_label = f"{h:02}.00"
        w_text = draw.textlength(time_label, font=font_time)
        draw.text((LEFT_MARGIN - w_text - 15, y_pos - 8), time_label, font=font_time, fill=(148, 163, 184))

    # Garis Vertikal & Label Hari
    for i, day in enumerate(DAYS):
        x_start = LEFT_MARGIN + (i * COL_WIDTH)
        # Nama Hari
        draw.text((x_start + 15, grid_start_y - 35), day, font=font_day, fill=(51, 65, 85))
        # Garis Vertikal
        draw.line([x_start, grid_start_y, x_start, grid_start_y + GRID_HEIGHT], fill=(226, 232, 240), width=1)

    # Garis Penutup Kanan
    draw.line([IMG_WIDTH - 50, grid_start_y, IMG_WIDTH - 50, grid_start_y + GRID_HEIGHT], fill=(226, 232, 240), width=1)

    # --- BLOK JADWAL ---
    day_map = {d: i for i, d in enumerate(DAYS)}
    
    for idx, row in df.iterrows():
        hari_raw = row["Hari"].upper().strip()
        if hari_raw not in day_map: continue
            
        col_idx = day_map[hari_raw]
        waktu_str = str(row["Pukul"])
        
        try:
            # Parsing "12:30-14:10"
            parts = waktu_str.replace(" ", "").split("-")
            if len(parts) != 2: continue
            
            start_float = parse_time_to_float(parts[0])
            end_float = parse_time_to_float(parts[1])
            
            if end_float <= start_float: continue

            # Koordinat Kotak
            x = LEFT_MARGIN + (col_idx * COL_WIDTH) + 4
            box_width = COL_WIDTH - 8
            
            y_top = grid_start_y + (start_float - START_HOUR) * PX_PER_HOUR
            duration = end_float - start_float
            box_height = duration * PX_PER_HOUR
            
            # Warna
            color = COLORS[idx % len(COLORS)]
            
            # Gambar Kotak (Rounded)
            draw.rounded_rectangle(
                [x, y_top, x + box_width, y_top + box_height], 
                radius=15,              # Tingkat kelengkungan sudut (semakin besar semakin bulat)
                fill=color,             # Warna isi kotak
                outline=(100, 100, 100),# Warna garis tepi (abu-abu tua)
                width=2                 # Ketebalan garis tepi
            ) # Gunakan .rounded_rectangle jika PIL versi terbaru
            
            # TEXT WRAPPING SEDERHANA
            mk_name = row["Mata Kuliah"]
            max_char = 22 # Batas karakter per baris
            
            lines_text = []
            if len(mk_name) > max_char:
                split_at = mk_name.rfind(" ", 0, max_char)
                if split_at == -1: split_at = max_char
                lines_text.append(mk_name[:split_at])
                lines_text.append(mk_name[split_at:].strip())
            else:
                lines_text.append(mk_name)
            
            # Tulis Nama Matkul
            text_y = y_top + 8
            for line in lines_text:
                draw.text((x + 8, text_y), line, font=font_block_title, fill=(50, 50, 50))
                text_y += 20
            
            # Tulis Ruang & Kelas
            info_text = f"{row['Ruang']} ({row.get('Kelas', '')})"
            draw.text((x + 8, text_y + 4), info_text, font=font_block_desc, fill=(80, 80, 80))
            draw.text((x + 8, text_y + 20), waktu_str, font=font_block_desc, fill=(80, 80, 80))

        except Exception as e:
            print(f"Skip drawing {row['Mata Kuliah']}: {e}")
            continue

    return img

# --- MAIN APP ---
st.title("KRS to Jadwal UKMC")
st.markdown("Tinggal upload file KRS (PDF) dari UKMC, kalo perlu diedit di tabel")

uploaded_file = st.file_uploader("Upload File PDF", type="pdf")

if uploaded_file:
    with pdfplumber.open(uploaded_file) as pdf:
        full_text = "\n".join([p.extract_text() or "" for p in pdf.pages])

    if full_text:
        # Gunakan fungsi ekstraksi UKMC
        info, df = extract_schedule_ukmc(full_text)
        
        if not df.empty:
            st.success(f"Berhasil memproses jadwal untuk: **{info['nama']}**")
            
            # Editor Tabel
            edited_df = st.data_editor(
                df[['Hari', 'Pukul', 'Mata Kuliah', 'Ruang', 'Kelas']], 
                use_container_width=True,
                hide_index=True,
                num_rows="dynamic",
                key="editor_jadwal"
            )
            
            if st.button("Update Gambar"):
                st.rerun()

            st.divider()
            
            # Generate Gambar
            with st.spinner("Sedang menggambar jadwal..."):
                img = generate_aesthetic_image(edited_df, info)
                
            st.image(img, caption="Preview Jadwal", use_container_width=True)
            
            # Tombol Download
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            
            st.download_button(
                label="Download Jadwal (.PNG)",
                data=buf.getvalue(),
                file_name=f"Jadwal_{info['nama'].split()[0]}.png",
                mime="image/png",
                type="primary",
                use_container_width=True
            )
            
        else:
            st.error("Gagal mendeteksi jadwal. Pastikan PDF adalah KRS UKMC yang valid.")