document.addEventListener("DOMContentLoaded", async () => {
  console.log("🔥 Đã gọi fetch top_rated_movies");

  const container = document.getElementById("trendingContainer");
  if (!container) {
    console.log("⚠️ trendingContainer không tồn tại!");
    return;
  }

  // 👉 Kiểm tra trạng thái top rated
  const statusRes = await fetch("/admin/api/get_top_rated_status");
  const statusData = await statusRes.json();
  if (statusData.status !== "on") {
    container.parentElement.style.display = "none"; // hoặc container.innerHTML = ""
    return;
  }

  const res = await fetch("/top_rated_movies");
  const movies = await res.json();

  console.log("🎬 Số phim nhận được:", movies.length);

  movies.forEach((movie, index) => {
      console.log(`➡️ Rendering phim #${index + 1}: ${movie.title}`);

      const card = document.createElement("div");
      card.className = "movie-card position-relative";
      card.innerHTML = `
        <span class="rank-number">${index + 1}</span>
        <img src="${movie.poster}" alt="${movie.title}">
      `;

      // Khi người dùng click vào phim → mở modal chi tiết
      card.addEventListener("click", () => openMovieModal(movie.movieId));
      container.appendChild(card);
  });


  // Sau khi render xong
    document.querySelector('.fade-right')?.classList.remove('d-none');

  // Lấy 2 nút cuộn
    const scrollLeftBtn = document.getElementById("scrollLeft");
    const scrollRightBtn = document.getElementById("scrollRight");

    // Kiểm tra hiển thị ban đầu
    updateScrollButtons();

    // Lắng nghe sự kiện cuộn để cập nhật nút
    container.addEventListener("scroll", updateScrollButtons);

    function updateScrollButtons() {
      const maxScrollLeft = container.scrollWidth - container.clientWidth;
      const currentScroll = container.scrollLeft;

      // Ẩn nút trái nếu đang ở đầu
      if (currentScroll <= 10) {
        scrollLeftBtn.classList.add("d-none");
      } else {
        scrollLeftBtn.classList.remove("d-none");
      }

      // Ẩn nút phải nếu đang ở cuối
      if (currentScroll >= maxScrollLeft - 10) {
        scrollRightBtn.classList.add("d-none");
      } else {
        scrollRightBtn.classList.remove("d-none");
      }
    }


  // 👉 Cuộn trái/phải khi bấm nút
  document.getElementById("scrollLeft").addEventListener("click", () => {
    container.scrollTo({ left: 0, behavior: "smooth" });

  });

  document.getElementById("scrollRight").addEventListener("click", () => {
    container.scrollTo({ left: container.scrollWidth, behavior: "smooth" });

  });
});


