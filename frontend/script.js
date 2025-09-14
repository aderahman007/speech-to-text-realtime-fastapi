// --- DOM Element References ---
const startButton = document.getElementById('startButton');
const stopButton = document.getElementById('stopButton');
const finalTranscriptElem = document.getElementById('finalTranscript');
const interimTranscriptElem = document.getElementById('interimTranscript');
const statusElem = document.getElementById('status');

// --- State Variables ---
let socket;
let mediaRecorder;
let sessionId = null;
let currentInterimTranscript = ''; // Keep track of the non-final transcript
const FASTAPI_URL = 'localhost:8089';

/**
 * Generates a unique session ID.
 * @returns {string} A UUID string.
 */
function generateSessionId() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
        const r = Math.random() * 16 | 0;
        const v = c === 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

/**
 * Initializes the recording process.
 */
const startRecording = async () => {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        
        sessionId = generateSessionId();
        const wsProtocol = window.location.protocol === "https:" ? "wss" : "ws";

        const wsUrl = `${wsProtocol}://${FASTAPI_URL}/ws/${sessionId}`;
        socket = new WebSocket(wsUrl);

        socket.onopen = () => {
            console.log(`[DEBUG] WebSocket connection established for session: ${sessionId}`);
            
            try {
                statusElem.textContent = 'Status: Terhubung, silakan mulai bicara.';
                startButton.disabled = true;
                stopButton.disabled = false;
                finalTranscriptElem.textContent = '';
                interimTranscriptElem.textContent = '';
                currentInterimTranscript = '';
                
                const mimeTypes = ['audio/webm;codecs=opus', 'audio/webm'];
                const supportedType = mimeTypes.find(type => MediaRecorder.isTypeSupported(type));

                if (!supportedType) {
                    throw new Error("No supported MIME type found for MediaRecorder");
                }

                console.log(`[DEBUG] Using supported MIME type: ${supportedType}`);
                mediaRecorder = new MediaRecorder(stream, { mimeType: supportedType });

                mediaRecorder.addEventListener('dataavailable', (event) => {
                    if (event.data.size > 0 && socket.readyState === WebSocket.OPEN) {
                        socket.send(event.data);
                    }
                });

                mediaRecorder.addEventListener('stop', () => {
                    console.log("[DEBUG] MediaRecorder stopped.");
                });

                mediaRecorder.start(250); // Start recording and emitting data every 250ms

            } catch (error) {
                console.error("[DEBUG] Error during MediaRecorder setup:", error);
                statusElem.textContent = `Error: ${error.message}. Coba refresh halaman.`;
                if (socket.readyState === WebSocket.OPEN) {
                    socket.close();
                }
            }
        };

        socket.onmessage = (event) => {
            const data = JSON.parse(event.data);

            // Handle transcription status messages from the backend
            if (data.status === 'transcription_complete') {
                console.log('[DEBUG] Received transcription_complete signal.');
                // If there's a lingering interim transcript, append it to the final one.
                if (currentInterimTranscript) {
                    finalTranscriptElem.textContent += currentInterimTranscript + ' ';
                    currentInterimTranscript = '';
                    interimTranscriptElem.textContent = '';
                }
                statusElem.textContent = 'Status: Transkripsi selesai. Siap untuk memulai lagi.';
                startButton.disabled = false;
                stopButton.disabled = true;
                return; // No more processing needed for this message
            }

            // Handle transcript text
            if (data.text) {
                if (data.final) {
                    finalTranscriptElem.textContent += data.text + ' ';
                    currentInterimTranscript = ''; // Clear interim since we have a final
                    interimTranscriptElem.textContent = '';
                } else {
                    currentInterimTranscript = data.text;
                    interimTranscriptElem.textContent = data.text;
                }
            }
        };

        socket.onclose = (event) => {
            console.log('[DEBUG] WebSocket connection closed.', event.reason);
            // Final UI cleanup
            statusElem.textContent = 'Status: Sesi berakhir. Siap untuk memulai lagi.';
            startButton.disabled = false;
            stopButton.disabled = true;
        };

        socket.onerror = (error) => {
            console.error("[DEBUG] WebSocket error:", error);
            statusElem.textContent = 'Status: Terjadi kesalahan koneksi WebSocket.';
        };

    } catch (error) {
        console.error("[DEBUG] Error accessing microphone:", error);
        statusElem.textContent = 'Status: Gagal mengakses mikrofon. Mohon berikan izin.';
    }
};

/**
 * Stops the recording process by sending a 'stop_audio' event to the backend.
 */
const stopRecording = () => {
    console.log("[DEBUG] Stop button clicked. Sending 'stop_audio' to server.");
    
    if (mediaRecorder && mediaRecorder.state === 'recording') {
        mediaRecorder.stop();
        // Stop the media stream tracks to turn off the microphone indicator.
        mediaRecorder.stream.getTracks().forEach(track => track.stop());
    }
    
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ event: 'stop_audio' }));
    }
    
    statusElem.textContent = 'Status: Rekaman dihentikan, finalisasi transkrip...';
    stopButton.disabled = true;
    // startButton remains disabled until 'transcription_complete' is received.
};

// --- Attach Event Listeners to Buttons ---
startButton.addEventListener('click', startRecording);
stopButton.addEventListener('click', stopRecording);
