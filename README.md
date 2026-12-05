# 🎬 Riuma Seamless Video & Audio Loop Engine

Aplikasi engine canggih untuk mengubah video pendek (misal: 8 detik) menjadi video panjang (misal: 1 jam, 2 jam, 8 jam) untuk konten **ambient / cozy / sleep video** tanpa terlihat jeda frame (jump), perubahan brightness mendadak, atau klik/pop pada audio saat looping.

Dilengkapi dengan antarmuka **Web Dashboard interaktif** (FastAPI) dan **CLI kaya fitur** (Rich Console), didukung akselerasi perangkat keras **NVIDIA NVENC (GeForce RTX 2070 SUPER)** dengan fallback CPU otomatis.

---

## 🏗️ 1. Arsitektur Modular

```text
riuma_looping/
├── engine/
│   ├── config.py                   # Data class, enum LoopMode, LoopCandidate, QualityReport
│   ├── hardware.py                 # Deteksi otomatis NVIDIA NVENC vs CPU (libx264)
│   ├── video_analyzer.py           # Analisis durasi, FPS, resolusi, kestabilan brightness, kontras, motion
│   ├── motion_analyzer.py          # Optical flow (Farneback), magnitudo gerakan & arah kontinuitas
│   ├── loop_point_detector.py      # Multi-metric Smart Loop Point search & ranking kandidat
│   ├── video_transition_engine.py  # Adaptive crossfade, color & brightness matching (LAB), ping-pong
│   ├── audio_analyzer.py           # Waveform PCM, RMS, Peak dBFS, LUFS, Transient & Zero-Crossing Rate
│   ├── audio_loop_point_detector.py# Zero-crossing alignment (hilangkan klik/pop)
│   ├── audio_crossfade_engine.py   # Equal-power crossfade (cos/sin), micro-fades, ambient randomization
│   ├── loudness_normalizer.py      # EBU R128 (-18 LUFS) & True-Peak Limiter
│   ├── master_timeline.py          # Sinkronisasi A/V sub-frame untuk pencegahan drift (0.00 ms drift)
│   ├── quality_analyzer.py         # Perhitungan skor 0-100% dan rating bintang (★★★★★)
│   ├── render_engine.py            # Stream-based chunk looping (hemat memori) & Fast A/B Preview
│   └── test_generator.py           # Generator video sintetis: rain, fireplace, bedroom, ocean, clouds
├── web/
│   ├── static/
│   │   ├── css/style.css           # Desain modern dark-mode glassmorphic
│   │   └── js/app.js               # Pengendali client-side, streaming progress & A/B preview
│   └── templates/index.html        # Antarmuka web dashboard
├── cli.py                          # Antarmuka CLI interaktif dengan Rich terminal
├── server.py                       # Server FastAPI (Web UI + API REST/SSE)
├── start.bat                       # Launcher instan untuk Windows
└── tests/
    └── test_engine.py              # Suite acceptance test & stress test (50+ loops)
```

---

## 🔬 2. Cara Kerja Algoritma Utama

### A. Smart Loop Point Detection
Sistem tidak memaksakan frame 0 dan frame terakhir. Modul `LoopPointDetector` memindai kandidat titik potong $(t_{start}, t_{end})$ dan mengevaluasi:
1. **Visual Similarity**: Mengukur MSE / PSNR structural delta antar frame kandidat.
2. **Color & Histogram Correlation**: Membandingkan histogram warna HSV ruang 2D.
3. **Brightness Continuity**: Memastikan delta rata-rata luminance mendekati 0.
4. **Motion Continuity**: Menggunakan Gunner Farneback Optical Flow untuk memastikan vektor pergerakan objek tidak berbalik arah secara mendadak.
5. **Skor Pembobotan**: Kandidat diurutkan berdasarkan skor gabungan $(0 - 100\%)$.

### B. Adaptive Video Crossfade & Color Matching
- **Durasi Adaptif**: Dihitung otomatis berdasarkan durasi video dan intensitas pergerakan (misal 4s $\to$ 0.8s, 8s $\to$ 1.2s, 30s $\to$ 3.0s).
- **Smooth Easing**: Menggunakan kurva cosinus $w(t) = 0.5 - 0.5 \cos(\pi t / T)$ untuk mencegah peredupan (dip) pada pertengahan transisi.
- **LAB Color Transfer**: Menyelaraskan distribusi kecerahan dan warna frame akhir agar identik dengan frame awal sebelum transisi.

### C. Audio Engine (Zero-Crossing & Equal-Power Crossfade)
- **Zero-Crossing Detection**: Titik potong audio digeser secara mikro ke titik di mana sinyal melintasi sumbu 0V untuk mengeliminasi diskontinuitas digital (penyebab bunyi klik/pop).
- **Micro-Fades**: Envelope quarter-sine $10 - 50\text{ ms}$ pada ujung potongan.
- **Equal-Power Crossfade**:
  $$w_{out} = \cos\left(\frac{\pi}{2} \cdot \frac{t}{T}\right), \quad w_{in} = \sin\left(\frac{\pi}{2} \cdot \frac{t}{T}\right), \quad w_{out}^2 + w_{in}^2 = 1.0$$
  Tingkat persepsi kenyaringan (perceived loudness) tetap konstan tanpa penurunan volume -3dB di tengah transisi.
- **Loudness Normalization**: Standar LUFS (-18 LUFS) dan true-peak limiter agar volume stabil untuk video relaksasi/tidur.
- **Ambient Randomization (Opsional)**: Menambahkan variasi gain mikro $\pm 1.5\%$ dan stereo spread halus antar iterasi loop agar suara hujan/angin tidak terdengar seperti rekaman mesin berulang.

### D. Master Timeline & Pencegahan Drift A/V
- Panjang Master Tile dikunci pada batas integer frame video: $N_{v} = \text{round}(T_{tile} \times \text{FPS})$.
- Audio sample per tile dikunci persis: $N_{a} = \text{round}((N_{v} / \text{FPS}) \times \text{SampleRate})$.
- Melalui perhitungan ini, pengulangan 50 hingga 500 kali loop memiliki **cumulative drift $< 0.1\text{ ms}$** (terbukti pada stress test 56 loop: drift hanya $0.02\text{ ms}$).

### E. Memory-Optimized Streaming Render
Alih-alih memuat seluruh frame video 1 jam ke RAM (yang dapat menghabiskan puluhan GB dan membuat sistem crash):
1. Engine merender **Seamless Master Tile** tunggal berdurasi beberapa detik dengan transisi sempurna di kedua ujungnya.
2. Engine melakukan streaming export menggunakan filter looping FFmpeg dengan GPU NVENC.
3. Render video 1 jam dapat selesai dalam hitungan menit dengan konsumsi RAM yang sangat rendah.

---

## 🚀 3. Cara Menjalankan Aplikasi

### Mode 1: Antarmuka Web Dashboard (Rekomendasi)
Klik ganda file **`start.bat`** atau jalankan perintah:
```powershell
.venv\Scripts\python.exe server.py
```
Buka browser di **`http://127.0.0.1:8000`**.
Fitur Web Dashboard:
- Drag & drop video atau coba langsung preset sampel sintetis (*Rain*, *Fireplace*, *Bedroom*, *Ocean*, *Clouds*).
- Video Player dengan perbandingan **A/B Switcher**: `[✨ Seamless Loop]` vs `[⚡ Original Raw Cut]`.
- Skor Kualitas Seamless (Rating bintang ★★★★★, persentase kemiripan visual, kontinuitas gerak, audio).
- Pengaturan durasi output (1 menit, 5 menit, 15 menit, 30 menit, 1 jam, 2 jam, atau custom).
- Indikator real-time akselerasi NVIDIA NVENC.

---

### Mode 2: Command-Line Interface (CLI)

#### 1. Analisis Video & Deteksi Loop Point
```powershell
.venv\Scripts\python.exe cli.py analyze -i "path/ke/video.mp4"
```

#### 2. Fast Preview (A/B Comparison)
```powershell
.venv\Scripts\python.exe cli.py preview -i "path/ke/video.mp4"
```
Hasil preview akan tersimpan di `outputs/preview_seamless.mp4` dan `outputs/preview_raw_comparison.mp4`.

#### 3. Render Final Video (Contoh: 1 Jam / 3600 Detik)
```powershell
.venv\Scripts\python.exe cli.py render -i "path/ke/video.mp4" -o "outputs/hasil_1jam.mp4" -d 3600
```

#### 4. Opsi CLI Tambahan
- `-m, --mode`: `auto`, `crossfade`, `ping_pong`, `hybrid`
- `-x, --crossfade`: Durasi crossfade dalam detik (default `0` = auto)
- `--micro-fade`: Durasi micro-fade audio dalam milidetik (default `20`)
- `--lufs`: Target LUFS normalisasi audio (default `-18.0`)
- `--no-hw`: Memaksa rendering menggunakan CPU jika diinginkan

---

## 🧪 4. Menjalankan Acceptance & Stress Test

Jalankan test suite otomatis:
```powershell
.venv\Scripts\python.exe -m unittest tests/test_engine.py
```
Output pengujian mencakup:
- Pengujian multi-loop beruntun pada video Hujan, Perapian, dan Kamar Tidur.
- **Stress Test 50 Loops**: Menguji 56 pengulangan beruntun dengan durasi 177 detik, mencatat AV drift hanya **0.02 ms**.

---

## 📌 5. Known Limitations & Rekomendasi Selanjutnya

1. **Pergerakan Objek Linear Cepat Melintasi Layar**:
   - Jika video menampilkan mobil atau orang yang bergerak dari kiri ke kanan lalu menghilang di luar layar, transisi crossfade akan menampilkan efek semi-transparan (ghosting).
   - *Rekomendasi*: Untuk jenis video tersebut, gunakan video ambience dengan pergerakan partikel acak (hujan, api, air, awan) atau pergerakan kamera statis.
2. **Kamera Bergerak Cepat (Shaky Camera)**:
   - Apabila kamera mengalami goncangan atau panning cepat, engine akan mendeteksi *Motion Continuity* rendah (< 70%).
   - *Rekomendasi*: Tambahkan pra-stabilisasi video (misalnya via `vidstabdetect` / `vidstabtransform`) sebelum proses looping.

---

## ⚙️ 6. Konfigurasi FFmpeg Opsional

Engine mendeteksi `ffmpeg` dan `ffprobe` secara otomatis dari `PATH` sistem, variabel lingkungan opsional `FFMPEG_PATH` / `FFPROBE_PATH`, atau direktori instalasi standar Windows (`C:\ffmpeg\bin`).

---

## 📄 Lisensi

Proyek ini dirilis di bawah lisensi MIT — lihat berkas [LICENSE](./LICENSE) untuk detail selengkapnya.
