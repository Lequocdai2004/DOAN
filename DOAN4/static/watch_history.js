document.addEventListener("DOMContentLoaded", async () => {
  const container = document.getElementById("watchHistoryContainer");
  try {
    const res = await fetch("/api/watch_history");
    const movies = await res.json();

    if (movies.length === 0) {
      container.innerHTML = `
        <div class="w-100 text-white">📭 You haven't watched any movies yet.</div>
      `;
      return;
    }

    movies.forEach((movie) => {
      const col = document.createElement("div");
      col.className = "col";

      const card = document.createElement("div");
      card.className = "movie-card"; // Bạn có thể dùng class hiện tại
      card.innerHTML = `<img src="${movie.poster}" alt="${movie.title}">`;

      card.addEventListener("click", () => {
        openMovieModal(movie.movieId, true);
      });

      col.appendChild(card);
      container.appendChild(col);
    });
  } catch (err) {
    console.error("❌ Lỗi khi tải lịch sử xem:", err);
    container.innerHTML = `<div class="text-danger">Lỗi khi tải dữ liệu.</div>`;
  }
});

