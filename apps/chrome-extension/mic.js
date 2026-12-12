// Asks for microphone access once in a normal tab (side panels can't always show the prompt).
// Chrome remembers the answer for the extension, so the side panel can record afterwards.
async function ask() {
  const status = document.getElementById("status");
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    stream.getTracks().forEach((t) => t.stop());
    status.textContent = "Done. Go back to the QuillBird panel and press Start recording. This tab will close.";
    document.getElementById("btn-allow").hidden = true;
    setTimeout(() => window.close(), 2500);
  } catch {
    status.textContent = "The microphone was blocked. Click the icon at the right of the address bar to allow it, then press the button again.";
  }
}
document.getElementById("btn-allow").addEventListener("click", ask);
ask();
