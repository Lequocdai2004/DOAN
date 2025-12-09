document.addEventListener("DOMContentLoaded", async () => {
  console.log("📅 Đang tải danh sách Coming Soon");

  const container = document.getElementById("comingSoonContainer");
  if (!container) {
    console.warn("⚠️ comingSoonContainer không tồn tại!");
    return;
  }

  // Gọi API để lấy phim sắp ra mắt
  const res = await fetch("/api/coming_soon");
  const movies = await res.json();

  if (!movies.length) {
    container.innerHTML = `<div class="text-white">No upcoming movies found.</div>`;
    return;
  }

  // Render từng phim
  movies.forEach((movie, index) => {
    const card = document.createElement("div");
    card.className = "movie-card position-relative";
    card.innerHTML = `
      <span class="rank-number">${index + 1}</span>
      <img src="${movie.poster  || 'https://via.placeholder.com/150'}" alt="${movie.title}">
    `;

    card.addEventListener("click", () => {
      openMovieModal(movie.movieId); // Hoặc movie.tmdbId nếu cần
    });

    container.appendChild(card);
  });

  // Sau khi render xong
  document.querySelector('.fade-right')?.classList.remove('d-none');

  // Setup scroll buttons
  const scrollLeftBtn = document.getElementById("scrollComingLeft");
  const scrollRightBtn = document.getElementById("scrollComingRight");

  function updateScrollButtons() {
    const maxScrollLeft = container.scrollWidth - container.clientWidth;
    const currentScroll = container.scrollLeft;

    scrollLeftBtn.classList.toggle("d-none", currentScroll <= 10);
    scrollRightBtn.classList.toggle("d-none", currentScroll >= maxScrollLeft - 10);
  }

  container.addEventListener("scroll", updateScrollButtons);
  updateScrollButtons();

  scrollLeftBtn.addEventListener("click", () => {
    container.scrollBy({ left: -container.clientWidth, behavior: "smooth" });
  });

  scrollRightBtn.addEventListener("click", () => {
    container.scrollBy({ left: container.clientWidth, behavior: "smooth" });
  });
});
