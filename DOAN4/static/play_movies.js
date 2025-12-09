function openWatchMovieModalFromDB(videoUrl, movieId) {
  const video = document.getElementById("watchMoviePlayer");
  const source = document.getElementById("watchMovieSource");

  source.src = videoUrl;
  video.load();
  video.play();

  const modal = new bootstrap.Modal(document.getElementById("watchMovieModal"));
  modal.show();

  // 🔹 Xác định tổng thời lượng
  video.onloadedmetadata = async () => {
    const totalDuration = Math.floor(video.duration);
    const device = navigator.userAgent.includes("Mobile") ? "mobile" : "web";

    try {
      const res = await fetch("/api/start_watch_session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          movieId: movieId,
          total_duration_seconds: totalDuration,
          device: device
        })
      });
      const data = await res.json();
      if (data.success) {
        video.dataset.sessionId = data.session_id;
        console.log("▶️ Bắt đầu xem:", movieId, "session_id:", data.session_id);
      }
    } catch (err) {
      console.error("❌ start_watch_session:", err);
    }
  };

  // 🔹 Khi video pause
  video.addEventListener("pause", async () => {
    if (!movieId) return;
    const lastPosition = Math.floor(video.currentTime);
    const totalDuration = Math.floor(video.duration);
    try {
      await fetch("/api/update_watch_history", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          movieId: movieId,
          last_position_seconds: lastPosition,
          total_duration_seconds: totalDuration
        })
      });
    } catch (err) {
      console.warn("⚠️ update_watch_history lỗi:", err);
    }
  });

  // 🔹 Kết thúc session
  const endSession = async () => {
    const sessionId = video.dataset.sessionId;
    if (!sessionId) return;
    const duration = Math.floor(video.currentTime);
    try {
      await fetch("/api/end_watch_session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          last_position_seconds: duration,
          duration_seconds: duration
        })
      });
      console.log("⏹️ Kết thúc xem:", sessionId, "Thời gian xem:", duration);
    } catch (err) {
      console.error("❌ end_watch_session:", err);
    }
  };

  // Khi video xem xong
  video.addEventListener("ended", async () => {
    await endSession();
    console.log("🎬 Đã xem xong video, kiểm tra gợi ý...");

    // 🔥 SỬA: Dùng hàm loadRecommendations thay vì checkAndShowRecommendations nếu POST bị lỗi
    setTimeout(() => {
      console.log("🔄 Tự động làm mới gợi ý sau khi xem phim...");
      loadRecommendations(true, true); // scrollIntoView = true, forceReload = true
    }, 1000);
  });

  // Khi modal đóng
  document.getElementById("watchMovieModal").addEventListener("hidden.bs.modal", async () => {
    await endSession();
    video.pause();
    video.currentTime = 0;
    delete video.dataset.sessionId;

    // 🔥 SỬA: Cũng làm mới gợi ý khi đóng modal
    setTimeout(() => {
      console.log("🔄 Tự động làm mới gợi ý sau khi đóng modal xem phim...");
      loadRecommendations(false, true); // forceReload = true
    }, 1000);
  });
}