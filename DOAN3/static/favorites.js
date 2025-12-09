document.addEventListener("click", async (e) => {
  const favBtn = e.target.closest(".favoriteBtn");
  if (!favBtn) return;

  const icon = favBtn.querySelector("i");

  const movieId = favBtn.dataset.movieId || null;
  const tmdbId = favBtn.dataset.tmdbId || null;

  if (!movieId && !tmdbId) {
    alert("❌ Không xác định được phim!");
    return;
  }

  const isActive = favBtn.classList.toggle("active");
  icon.className = isActive
    ? "fa-solid fa-heart text-danger"
    : "fa-regular fa-heart text-white";

  const url = isActive ? "/favorites/add" : "/favorites/remove";

  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ movieId, tmdbId }),
  });

  if (!res.ok) {
    // Trả lại trạng thái ban đầu
    favBtn.classList.remove("active");
    icon.className = "fa-regular fa-heart text-white";
    window.location.href = "/login";
  }
});

async function checkFavoriteStatus(movieId, tmdbId) {
  const res = await fetch("/favorites/check", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ movieId, tmdbId }),
  });

  if (!res.ok) return;

  const data = await res.json();
  const favBtn = document.getElementById("modalFavoriteBtn");
  const icon = favBtn.querySelector("i");

  if (data.isFavorite) {
    favBtn.classList.add("active");
    icon.className = "fa-solid fa-heart text-danger";
  } else {
    favBtn.classList.remove("active");
    icon.className = "fa-regular fa-heart text-white";
  }
}


document.addEventListener("DOMContentLoaded", async () => {
  const container = document.getElementById("favoritesContainer");
  const spinner = document.getElementById("favoritesLoading");

  if (!container) {
    console.warn("⚠️ favoritesContainer không tồn tại!");
    return;
  }

   // Hiện spinner và ẩn container
  spinner?.classList.remove("d-none");
  container.classList.add("d-none");

  try {
    const res = await fetch("/api/favorites"); // ✅ Đảm bảo API này trả về danh sách phim yêu thích
    const movies = await res.json();

    console.log("❤️ Số phim yêu thích:", movies.length);

    // 👉 Thêm kiểm tra nếu không có phim nào
    if (movies.length === 0) {
      container.innerHTML = `
          <div class="w-100 ">
            <span class="text-white">💔 You don't have favorite movies!</span>
          </div>
      `;
      spinner?.classList.add("d-none");
      container.classList.remove("d-none");
      return;
    }


    movies.forEach((movie) => {
      const col = document.createElement("div");
      col.className = "col";

      const card = document.createElement("div");
      card.className = "movie-card";
      card.innerHTML = `<img src="${movie.poster}" alt="${movie.title}">`;

      // Gọi đúng hàm openModal dựa trên id_type
      card.addEventListener("click", () => {
        if (movie.id_type === "movieId") {
          openMovieModal(movie.id,true);
        } else {
          openMovieModalByTmdb(movie.id,true);
        }
      });

      col.appendChild(card);
      container.appendChild(col);
    });

     // Ẩn spinner và hiển thị container
    spinner?.classList.add("d-none");
    container.classList.remove("d-none");

  } catch (err) {
        console.error("❌ Lỗi khi tải phim yêu thích:", err);
      }
});
