import os
import logging
import time
import asyncio
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File
from fastapi.responses import JSONResponse
from google.cloud import speech, storage
from google.api_core.exceptions import GoogleAPICallError
# --- MODIFIED: Import CORSMiddleware ---
from fastapi.middleware.cors import CORSMiddleware


# --- Initial Configuration ---
load_dotenv()

# --- Logging Configuration ---
# Setup logging to output to both console and a file
log_dir = os.path.dirname(os.path.abspath(__file__))
log_file_path = os.path.join(log_dir, "app.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file_path),
        logging.StreamHandler()
    ]
)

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

# --- Graceful Shutdown Configuration ---
shutdown_event = asyncio.Event()

@app.on_event("startup")
async def startup_event_handler():
    """
    Clear the shutdown event on application startup.
    """
    shutdown_event.clear()

@app.on_event("shutdown")
async def shutdown_event_handler():
    """
    Set the shutdown event and allow time for connections to close.
    """
    logging.info("Application is shutting down.")
    shutdown_event.set()
    # Wait a moment to allow existing connections to close gracefully
    await asyncio.sleep(5)


# Initialize Google Cloud Clients
storage_client = storage.Client()
bucket_name = os.getenv("GCS_BUCKET_NAME")

# --- WebSocket Endpoint for Real-time STT and Audio Upload ---
@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """
    Handles real-time transcription and, upon disconnection, combines the
    received audio stream and uploads it to Google Cloud Storage.
    """
    await websocket.accept()
    logging.info(f"WebSocket connection accepted for session: {session_id}")

    speech_client = speech.SpeechAsyncClient()
    
    config = speech.RecognitionConfig(
        encoding=speech.RecognitionConfig.AudioEncoding.WEBM_OPUS,
        sample_rate_hertz=48000,
        language_code="id-ID",
        enable_automatic_punctuation=True,
    )
    streaming_config = speech.StreamingRecognitionConfig(
        config=config, interim_results=True
    )

    audio_chunks = []

    async def audio_request_generator():
        """
        A generator that yields the initial config, streams audio from the
        client to the Google STT API, and stores the audio chunks.
        """
        # The first request must contain the streaming config
        yield speech.StreamingRecognizeRequest(streaming_config=streaming_config)
        
        try:
            while not shutdown_event.is_set():
                data = await websocket.receive_bytes()
                audio_chunks.append(data)  # Store audio chunk
                # Yield the audio data in subsequent requests
                yield speech.StreamingRecognizeRequest(audio_content=data)
        except WebSocketDisconnect:
            logging.info(f"Client for session {session_id} disconnected.")

    try:
        responses = await speech_client.streaming_recognize(
            requests=audio_request_generator()
        )

        logging.info(f"Listening to audio stream for session: {session_id}")

        async for response in responses:
            if not response.results:
                continue
            result = response.results[0]
            if not result.alternatives:
                continue
            transcript = result.alternatives[0].transcript

            try:
                if result.is_final:
                    await websocket.send_json({"type": "final", "transcript": transcript})
                else:
                    await websocket.send_json({"type": "interim", "transcript": transcript})
            except RuntimeError as e:
                logging.warning(f"WebSocket already closed, cannot send message for session {session_id}: {e}")
                break

    except Exception as e:
        # Added detailed exception logging to capture the full traceback
        logging.exception(f"An error occurred during WebSocket communication for {session_id}: {e}")
    finally:
        logging.info(f"WebSocket connection for session {session_id} closed.")
        
        # --- MODIFIED: Combine and upload audio after WebSocket closes ---
        if audio_chunks and bucket_name:
            try:
                logging.info(f"Combining {len(audio_chunks)} audio chunks for session {session_id}.")
                full_audio = b"".join(audio_chunks)

                bucket = storage_client.bucket(bucket_name)
                destination_blob_name = f"{session_id}-{int(time.time())}.webm"
                blob = bucket.blob(destination_blob_name)

                logging.info(f"Uploading combined audio to GCS: gs://{bucket_name}/{destination_blob_name}")
                blob.upload_from_string(full_audio, content_type='audio/webm')
                
                gcs_uri = f"gs://{bucket_name}/{destination_blob_name}"
                logging.info(f"File for session {session_id} uploaded successfully to {gcs_uri}")

            except GoogleAPICallError as e:
                logging.error(f"GCS API Error uploading file for session {session_id}: {e}")
            except Exception as e:
                logging.error(f"Error combining or uploading file for session {session_id}: {e}")
        elif not bucket_name:
            logging.warning("GCS_BUCKET_NAME is not set. Skipping upload.")
        else:
            logging.info("No audio chunks to upload.")
