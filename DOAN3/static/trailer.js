document.addEventListener("DOMContentLoaded", () => {
  const trailerModal = document.getElementById("trailerModal");
  if (trailerModal) {
    trailerModal.addEventListener("hidden.bs.modal", () => {
      const embed = document.getElementById("trailerEmbedContainer");
      if (embed) embed.innerHTML = ""; // ⛔ Xóa iframe để dừng video
    });
  }
});

