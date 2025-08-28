# Real-time Speech-to-Text

Proyek ini adalah aplikasi web yang mampu mentranskripsi ucapan secara *real-time* dari mikrofon pengguna. Aplikasi ini menggunakan teknologi WebSocket untuk komunikasi *real-time* antara *frontend* dan *backend*, serta memanfaatkan Google Cloud Speech-to-Text API untuk akurasi transkripsi yang tinggi.

## Fitur

- **Transkripsi Real-time**: Teks ditampilkan saat pengguna berbicara.
- **Dukungan Bahasa Indonesia**: Dikonfigurasi khusus untuk transkripsi dalam Bahasa Indonesia.
- **Pemisahan Teks**: Membedakan antara transkrip sementara (*interim*) dan final.
- **Penyimpanan Audio**: Setelah sesi transkripsi selesai, rekaman audio secara otomatis diunggah ke Google Cloud Storage untuk keperluan arsip atau analisis lebih lanjut.
- **Antarmuka Pengguna Sederhana**: Desain minimalis dan mudah digunakan.

## Teknologi yang Digunakan

### Backend
- **Python 3**
- **FastAPI**: *Framework* web modern untuk membangun API dengan performa tinggi.
- **WebSockets**: Untuk komunikasi dua arah secara *real-time*.
- **Google Cloud Speech-to-Text**: API untuk transkripsi ucapan.
- **Google Cloud Storage**: Untuk menyimpan file audio yang direkam.
- **Uvicorn**: Server ASGI untuk menjalankan aplikasi FastAPI.

### Frontend
- **HTML5, CSS3, JavaScript (ES6)**
- **MediaRecorder API**: Untuk merekam audio dari mikrofon di peramban.

## Instalasi

### Prasyarat
- Python 3.8+
- Akun Google Cloud dengan API Speech-to-Text dan Cloud Storage yang telah diaktifkan.
- File kredensial Google Cloud (`*.json`) yang telah diunduh.

### Backend Setup
1.  **Clone repository:**
    ```bash
    git clone https://github.com/aderahman007/speech-to-text-realtime-fastapi.git
    cd speech-to-text-realtime-fastapi/backend
    ```

2.  **Buat dan aktifkan virtual environment:**
    ```bash
    python -m venv env
    source env/bin/activate  # Untuk macOS/Linux
    # atau
    env\Scripts\activate  # Untuk Windows
    ```

3.  **Install dependensi:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Konfigurasi Environment Variables:**
    Buat file `.env` di dalam direktori `backend` dan tambahkan variabel berikut:
    ```
    GOOGLE_APPLICATION_CREDENTIALS="path/ke/file-kredensial-anda.json"
    GCS_BUCKET_NAME="nama-bucket-google-cloud-storage-anda"
    ```

### Frontend Setup
Tidak ada langkah instalasi khusus untuk *frontend*. Cukup buka file `frontend/index.html` di peramban web Anda. Untuk fungsionalitas penuh, disarankan untuk menjalankannya melalui *live server* (misalnya, ekstensi "Live Server" di VS Code) agar berjalan di `http://127.0.0.1:5500` atau sejenisnya.

## Cara Menjalankan

1.  **Jalankan Backend Server:**
    Dari direktori `backend`, jalankan perintah berikut:
    ```bash
    uvicorn main:app --host 0.0.0.0 --port 8000
    ```
    Server akan berjalan di `http://localhost:8000`.

2.  **Buka Frontend:**
    Buka file `frontend/index.html` di peramban web Anda (Chrome atau Firefox direkomendasikan).

3.  **Mulai Transkripsi:**
    - Klik tombol **"Mulai Bicara"**.
    - Berikan izin akses mikrofon jika diminta oleh peramban.
    - Mulai berbicara, dan transkripsi akan muncul di layar.
    - Klik **"Berhenti"** untuk mengakhiri sesi. Audio akan otomatis diunggah ke Google Cloud Storage.
