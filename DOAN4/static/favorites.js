// ❤️ Xử lý thêm / xóa yêu thích
document.addEventListener("click", async (e) => {
  const favBtn = e.target.closest(".favoriteBtn");
  if (!favBtn) return;

  const icon = favBtn.querySelector("i");
  const movieId = favBtn.dataset.movieId;

  if (!movieId) {
    alert("❌ Không xác định được phim!");
    return;
  }

  const isActive = favBtn.classList.toggle("active");
  icon.className = isActive
    ? "fa-solid fa-heart text-danger"
    : "fa-regular fa-heart text-white";

  const url = isActive ? "/favorites/add" : "/favorites/remove";

  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movieId }),
    });

    if (!res.ok) {
      // Rollback trạng thái nếu request thất bại
      favBtn.classList.toggle("active");
      icon.className = isActive
        ? "fa-regular fa-heart text-white"
        : "fa-solid fa-heart text-danger";

      if (res.status === 401) {
        window.location.href = "/login";
      }
    }
  } catch (err) {
    console.error("❌ Lỗi khi cập nhật yêu thích:", err);
    // Rollback trạng thái
    favBtn.classList.toggle("active");
    icon.className = isActive
      ? "fa-regular fa-heart text-white"
      : "fa-solid fa-heart text-danger";
  }
});

// 💬 Kiểm tra trạng thái yêu thích khi mở modal
async function checkFavoriteStatus(movieId) {
  try {
    const res = await fetch("/favorites/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movieId }),
    });

    if (!res.ok) return;

    const data = await res.json();
    const favBtn = document.getElementById("modalFavoriteBtn");

    // ✅ KIỂM TRA PHẦN TỬ TỒN TẠI TRƯỚC KHI THAO TÁC
    if (!favBtn) return;

    const icon = favBtn.querySelector("i");

    if (data.isFavorite) {
      favBtn.classList.add("active");
      if (icon) icon.className = "fa-solid fa-heart text-danger";
    } else {
      favBtn.classList.remove("active");
      if (icon) icon.className = "fa-regular fa-heart text-white";
    }
  } catch (err) {
    console.error("❌ Lỗi khi kiểm tra trạng thái yêu thích:", err);
  }
}

// 📦 Load danh sách phim yêu thích (CHỈ CHẠY TRÊN TRANG FAVORITES)
document.addEventListener("DOMContentLoaded", async () => {
  const container = document.getElementById("favoritesContainer");
  const spinner = document.getElementById("favoritesLoading");

  // ✅ QUAN TRỌNG: CHỈ CHẠY KHI CÓ CONTAINER (trang favorites)
  if (!container) return;

  // ✅ KIỂM TRA SPINNER TRƯỚC KHI THAO TÁC
  if (spinner) {
    spinner.classList.remove("d-none");
  }
  container.classList.add("d-none");

  try {
    const res = await fetch("/api/favorites");
    if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`);

    const movies = await res.json();

    if (!movies || movies.length === 0) {
      container.innerHTML = `<div class="w-100 text-center text-white py-5">
        <i class="fas fa-heart-broken fa-3x mb-3"></i>
        <h5>💔 You don't have any favorite movies yet!</h5>
        <p class="text-muted">Start adding some movies to your favorites!</p>
      </div>`;
    } else {
      // Xóa nội dung cũ trước khi thêm mới
      container.innerHTML = '';

      movies.forEach((movie) => {
        const col = document.createElement("div");
        col.className = "col";

        const card = document.createElement("div");
        card.className = "movie-card";
        card.innerHTML = `
          <img src="${movie.poster}" alt="${movie.title}" 
               onerror="this.src='https://via.placeholder.com/300x450?text=No+Image'">
        `;

        card.addEventListener("click", () => {
          openMovieModal(movie.movieId, true);
        });

        col.appendChild(card);
        container.appendChild(col);
      });
    }
  } catch (err) {
    console.error("❌ Lỗi khi tải phim yêu thích:", err);
    container.innerHTML = `
      <div class="w-100 text-center text-white py-5">
        <i class="fas fa-exclamation-triangle fa-3x mb-3 text-warning"></i>
        <h5>❌ Lỗi khi tải danh sách yêu thích</h5>
        <p class="text-muted">Vui lòng thử lại sau</p>
        <button class="btn btn-outline-light mt-2" onclick="location.reload()">
          <i class="fas fa-redo"></i> Thử lại
        </button>
      </div>
    `;
  } finally {
    // ✅ KIỂM TRA SPINNER TRƯỚC KHI ẨN
    if (spinner) {
      spinner.classList.add("d-none");
    }
    container.classList.remove("d-none");
  }
});

