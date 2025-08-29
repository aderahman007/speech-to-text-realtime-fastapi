import os
import logging
import time
import asyncio
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File
from fastapi.responses import JSONResponse
from google.cloud import speech, storage
import json
# --- MODIFIED: Import CORSMiddleware ---
from fastapi.middleware.cors import CORSMiddleware


# --- Initial Configuration ---
load_dotenv()

# --- Logging Configuration ---
# Setup logging to output to both console and a file
# log_dir = os.path.dirname(os.path.abspath(__file__))
# log_file_path = os.path.join(log_dir, "app.log")

# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s [%(levelname)s] %(message)s",
#     handlers=[
#         logging.FileHandler(log_file_path),
#         logging.StreamHandler()
#     ]
# )


app = FastAPI()

# --- MODIFIED: Add CORS middleware to allow requests from the frontend ---
# Origins that are allowed to make requests to this backend.
# The frontend runs on http://localhost:8080
origins = [
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://127.0.0.1:5500",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"], # Allows all methods (GET, POST, etc.)
    allow_headers=["*"], # Allows all headers
)


# Initialize Google Cloud Clients
storage_client = storage.Client()
bucket_name = os.getenv("GCS_BUCKET_NAME")

# --- WebSocket Endpoint for Real-time STT and Audio Upload ---
@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """
    Menangani transkripsi real-time dengan handshake yang jelas untuk mencegah kehilangan data.
    1. Menerima audio (bytes) dan pesan kontrol (text).
    2. Saat menerima `{"event": "stop_audio"}`, berhenti mendengarkan dan finalisasi stream.
    3. Setelah semua transkrip terkirim, kirim `{"status": "transcription_complete"}`.
    4. Lakukan unggah ke GCS di latar belakang.
    """
    await websocket.accept()
    logging.info(f"WebSocket connection accepted for session: {session_id}")

    # --- Konfigurasi Klien Google ---
    try:
        GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        bucket_name = os.getenv("GCS_BUCKET_NAME")
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = GOOGLE_APPLICATION_CREDENTIALS
        
        speech_client = speech.SpeechAsyncClient()
        storage_client = storage.Client() if bucket_name else None
    except Exception as e:
        logging.error(f"Gagal inisialisasi klien Google untuk sesi {session_id}: {e}")
        await websocket.close(code=1011, reason="Server-side credential error.")
        return

    # --- Konfigurasi Speech-to-Text ---
    config = speech.RecognitionConfig(
        encoding=speech.RecognitionConfig.AudioEncoding.WEBM_OPUS,
        sample_rate_hertz=48000,
        language_code="id-ID",
        enable_automatic_punctuation=True,
    )
    streaming_config = speech.StreamingRecognitionConfig(config=config, interim_results=True)
    
    audio_queue = asyncio.Queue()
    audio_chunks_for_storage = []

    # --- Generator & Coroutine ---
    async def audio_request_generator():
        """Mengambil audio dari antrian dan mengirimkannya ke Google."""
        yield speech.StreamingRecognizeRequest(streaming_config=streaming_config)
        while True:
            chunk = await audio_queue.get()
            if chunk is None:
                break
            yield speech.StreamingRecognizeRequest(audio_content=chunk)
            audio_queue.task_done()

    async def process_responses(responses):
        """Memproses dan mengirim transkrip kembali ke klien."""
        try:
            async for response in responses:
                if response.results and response.results[0].alternatives:
                    result = response.results[0]
                    # Periksa state sebelum mengirim untuk menghindari error pada koneksi yang sudah ditutup
                    if websocket.client_state.name == 'CONNECTED':
                        await websocket.send_json({
                            "text": result.alternatives[0].transcript,
                            "final": result.is_final
                        })
                    else:
                        logging.warning(f"Koneksi WebSocket ditutup, pengiriman transkrip dihentikan untuk sesi {session_id}.")
                        break
        except (WebSocketDisconnect, RuntimeError) as e:
            logging.warning(f"Koneksi ditutup atau error saat mengirim respon ke klien untuk sesi {session_id}: {e}")
        except Exception as e:
            logging.error(f"Error saat mengirim respon ke klien untuk sesi {session_id}: {e}")

    # --- Menjalankan Task ---
    response_processor_task = None
    try:
        # Mulai prosesor respons di latar belakang
        responses_iterator = await speech_client.streaming_recognize(requests=audio_request_generator())
        response_processor_task = asyncio.create_task(process_responses(responses_iterator))

        # Loop utama untuk menerima data dari klien
        while True:
            message = await websocket.receive()
            if "text" in message:
                data = json.loads(message["text"])
                if data.get("event") == "stop_audio":
                    logging.info(f"Menerima sinyal 'stop_audio' dari klien untuk sesi {session_id}.")
                    break  # Keluar dari loop penerima
            elif "bytes" in message:
                audio_chunks_for_storage.append(message["bytes"])
                await audio_queue.put(message["bytes"])

    except WebSocketDisconnect:
        logging.info(f"Koneksi ditutup secara tak terduga oleh klien untuk sesi {session_id}.")
    except Exception as e:
        logging.exception(f"Terjadi error pada koneksi WebSocket untuk sesi {session_id}: {e}")
    finally:
        logging.info(f"Memulai proses finalisasi untuk sesi {session_id}.")
        
        # 1. Beri tahu generator audio untuk berhenti
        await audio_queue.put(None)
        
        # 2. Tunggu hingga semua respons dari Google selesai diproses
        if response_processor_task:
            await response_processor_task
        
        # 3. Kirim sinyal konfirmasi ke klien
        try:
            if websocket.client_state.name == 'CONNECTED':
                logging.info(f"Mengirim 'transcription_complete' ke klien untuk sesi {session_id}.")
                await websocket.send_json({"status": "transcription_complete"})
        except (WebSocketDisconnect, RuntimeError) as e:
            logging.warning(f"Gagal mengirim sinyal 'transcription_complete' untuk sesi {session_id}: {e}")

        # 4. Tutup koneksi dengan aman
        try:
            if websocket.client_state.name == 'CONNECTED':
                await websocket.close()
                logging.info(f"Koneksi WebSocket untuk sesi {session_id} telah ditutup.")
        except RuntimeError as e:
            logging.warning(f"Error saat menutup koneksi WebSocket untuk sesi {session_id} (kemungkinan sudah ditutup): {e}")

        # 5. Lakukan unggah ke GCS
        if audio_chunks_for_storage and storage_client and bucket_name:
            try:
                full_audio = b"".join(audio_chunks_for_storage)
                bucket = storage_client.bucket(bucket_name)
                blob_name = f"{session_id}.webm"
                blob = bucket.blob(blob_name)
                logging.info(f"Mengunggah audio ke GCS: gs://{bucket_name}/{blob_name}")
                blob.upload_from_string(full_audio, content_type='audio/webm')
                logging.info(f"Berhasil mengunggah audio untuk sesi {session_id}.")
            except Exception as e:
                logging.error(f"Gagal mengunggah audio ke GCS untuk sesi {session_id}: {e}")
