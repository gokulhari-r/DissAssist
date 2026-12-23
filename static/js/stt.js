/* Speech-to-text practice page logic, built on the browser's
   SpeechRecognition API (webkitSpeechRecognition in Chrome/Edge).
   Lets the student record themselves reading the target sentence,
   shows a live transcript, then scores it against the target text. */

(function () {
  document.addEventListener("DOMContentLoaded", function () {
    const micBtn = document.getElementById("mic-btn");
    if (!micBtn) return; // not on the speech practice page

    const transcriptBox = document.getElementById("transcript-box");
    const statusEl = document.getElementById("speech-status");
    const submitBtn = document.getElementById("speech-submit-btn");
    const resultBox = document.getElementById("speech-result");
    const targetSentence = micBtn.getAttribute("data-target-sentence");

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      statusEl.textContent =
        "Speech recognition isn't supported in this browser. Try Chrome or Edge on desktop or Android.";
      micBtn.disabled = true;
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.continuous = false;
    recognition.interimResults = true;

    let recording = false;
    let finalTranscript = "";
    let recognitionFailed = false;

    micBtn.addEventListener("click", function () {
      if (recording) {
        recognition.stop();
        return;
      }
      finalTranscript = "";
      recognitionFailed = false;
      submitBtn.disabled = true;
      resultBox.replaceChildren();
      transcriptBox.textContent = "Listening…";
      micBtn.classList.add("recording");
      micBtn.textContent = "⏹";
      statusEl.textContent = "Recording — speak the sentence above.";
      recording = true;
      try {
        recognition.start();
      } catch (err) {
        recording = false;
        micBtn.classList.remove("recording");
        micBtn.textContent = "🎤";
        statusEl.textContent = "Could not start recording. Please try again.";
      }
    });

    recognition.onresult = function (event) {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcriptPiece = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalTranscript += transcriptPiece + " ";
        } else {
          interim += transcriptPiece;
        }
      }
      transcriptBox.textContent = (finalTranscript + interim).trim() || "Listening…";
    };

    recognition.onerror = function (event) {
      recognitionFailed = true;
      statusEl.textContent = event.error === "not-allowed"
        ? "Please allow microphone access in your browser."
        : "Recording was interrupted (" + event.error + "). Please try again.";
      submitBtn.disabled = true;
    };

    recognition.onend = function () {
      recording = false;
      micBtn.classList.remove("recording");
      micBtn.textContent = "🎤";
      if (recognitionFailed) return;
      transcriptBox.textContent = finalTranscript.trim() || "No speech detected.";
      statusEl.textContent = finalTranscript.trim()
        ? "Done recording. Review the text below, then submit."
        : "No speech detected. Tap the microphone and try again.";
      submitBtn.disabled = !finalTranscript.trim();
    };

    submitBtn.addEventListener("click", function () {
      const transcript = finalTranscript.trim();
      if (!transcript || recording || recognitionFailed) return;
      micBtn.disabled = true;
      submitBtn.disabled = true;
      submitBtn.textContent = "Checking…";

      fetch("/speech/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transcript: transcript, target_sentence: targetSentence }),
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          submitBtn.textContent = "Check my reading";
          if (data.error) {
            submitBtn.disabled = false;
            resultBox.textContent = data.error;
            return;
          }
          resultBox.innerHTML =
            '<div class="flex items-center gap-12">' +
            '<span class="score-pill">' + Math.round(data.score) + "%</span>" +
            "<p class='mb-0'>" + data.feedback + "</p>" +
            "</div>";
        })
        .catch(function () {
          submitBtn.disabled = false;
          submitBtn.textContent = "Check my reading";
          resultBox.innerHTML = "<p>Something went wrong. Please try again.</p>";
        }).finally(function () {
          micBtn.disabled = false;
        });
    });
  });
})();
