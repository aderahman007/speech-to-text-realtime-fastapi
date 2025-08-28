// --- DOM Element References ---
const startButton = document.getElementById('startButton');
const stopButton = document.getElementById('stopButton');
const finalTranscriptElem = document.getElementById('finalTranscript');
const interimTranscriptElem = document.getElementById('interimTranscript');
const statusElem = document.getElementById('status');

// --- State Variables ---
let socket;
let mediaRecorder;
// The audioChunks array is no longer needed as uploads are handled by the backend.
let sessionId = null;
const FASTAPI_URL = 'localhost:8000'; 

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
        const wsUrl = `ws://${FASTAPI_URL}/ws/${sessionId}`;
        socket = new WebSocket(wsUrl);

        socket.onopen = () => {
            console.log(`[DEBUG] WebSocket connection established for session: ${sessionId}`);
            
            try {
                statusElem.textContent = 'Status: Terhubung, silakan mulai bicara.';
                startButton.disabled = true;
                stopButton.disabled = false;
                finalTranscriptElem.textContent = '';
                interimTranscriptElem.textContent = '';
                
                const mimeTypes = ['audio/webm;codecs=opus', 'audio/webm'];
                const supportedType = mimeTypes.find(type => MediaRecorder.isTypeSupported(type));

                if (!supportedType) {
                    throw new Error("No supported MIME type found for MediaRecorder");
                }

                console.log(`[DEBUG] Using supported MIME type: ${supportedType}`);
                mediaRecorder = new MediaRecorder(stream, { mimeType: supportedType });

                // Send audio data directly to the WebSocket server.
                mediaRecorder.addEventListener('dataavailable', (event) => {
                    if (event.data.size > 0 && socket.readyState === WebSocket.OPEN) {
                        socket.send(event.data);
                    }
                });

                // The 'stop' event no longer triggers an upload from the client.
                // The backend will handle the upload when the WebSocket connection closes.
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
            if (data.type === 'interim') {
                interimTranscriptElem.textContent = data.transcript;
            } else if (data.type === 'final') {
                finalTranscriptElem.textContent += data.transcript + ' ';
                interimTranscriptElem.textContent = '';
            }
        };

        socket.onclose = () => {
            console.log('[DEBUG] WebSocket connection closed.');
            // Update UI now that the session is fully complete.
            statusElem.textContent = 'Status: Sesi berakhir. Siap untuk memulai lagi.';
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
 * Stops the recording process.
 */
const stopRecording = () => {
    console.log("[DEBUG] Stop button clicked. Stopping MediaRecorder and closing WebSocket.");
    
    if (mediaRecorder && mediaRecorder.state === 'recording') {
        mediaRecorder.stop();
        // Stop the media stream tracks to turn off the microphone indicator.
        mediaRecorder.stream.getTracks().forEach(track => track.stop());
    }
    
    // The user is notified that the session is over. The backend handles the upload.
    statusElem.textContent = 'Status: Rekaman dihentikan, memproses di server...';
    stopButton.disabled = true;

    // Delay closing the WebSocket to allow final transcripts to be received.
    setTimeout(() => {
        if (socket && socket.readyState === WebSocket.OPEN) {
            socket.close();
        }
        startButton.disabled = false;
    }, 5000); // Wait for 5 seconds before closing
};

// --- Attach Event Listeners to Buttons ---
startButton.addEventListener('click', startRecording);
stopButton.addEventListener('click', stopRecording);