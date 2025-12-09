document.addEventListener("DOMContentLoaded", async () => {
  const formSection = document.getElementById("ratingFormSection");
  if (!formSection) return;

  try {
    const res = await fetch("/api/rating-form-status");
    const data = await res.json();

    if (data.status === "off") {
      formSection.style.display = "none";
    } else {
      formSection.style.display = "block";
    }
  } catch (err) {
    console.error("Lỗi khi kiểm tra trạng thái form đánh giá:", err);
  }
});

document.getElementById("ratingForm").addEventListener("submit", async function (e) {
  e.preventDefault();

  const movie = document.getElementById("movieTitle").value.trim();
  const rating = document.getElementById("rating").value;
  const comment = document.getElementById("comment").value.trim();
  const alertBox = document.getElementById("ratingAlert");
  const spinner = document.getElementById("ratingLoading");
  const form = document.getElementById("ratingForm");

  alertBox.classList.add("d-none");
  alertBox.textContent = "";
  spinner.classList.remove("d-none");

  // Disable form inputs
  [...form.elements].forEach(el => el.disabled = true);

  try {
    const res = await fetch("/rate_movie", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movie, rating, comment })
    });

    const data = await res.json();

    alertBox.classList.remove("d-none", "alert-danger", "alert-success");
    alertBox.classList.add(data.success ? "alert-success" : "alert-danger");
    alertBox.textContent = data.message;

    if (data.success) {
      form.reset();

      // Cập nhật đánh giá
      await loadReviews();

      // Gợi ý phim
      const recRes = await fetch("/recommend");
      const recData = await recRes.json();

      const recContainer = document.getElementById("recommendationContainer");
      const recSection = document.getElementById("recommendationSection");

      if (recData.success && recData.movies.length > 0) {
        recContainer.innerHTML = "";

        recData.movies.forEach(movie => {
          const poster = movie.details?.poster || "https://via.placeholder.com/200x280?text=No+Image";
          const card = document.createElement("div");
          card.className = "movie-card";
          card.innerHTML = `<img src="${poster}" alt="${movie.title}" loading="lazy">`;

          card.addEventListener("click", () => openMovieModalByTmdb(movie.tmdbId, true));
          recContainer.appendChild(card);
        });

        recSection.style.display = "block";
        document.getElementById("recFadeRight")?.classList.remove("d-none");
        updateRecScrollButtons();
      }
    }
  } catch (err) {
    alertBox.classList.remove("d-none", "alert-success");
    alertBox.classList.add("alert-danger");
    alertBox.textContent = "❌ Lỗi khi gửi đánh giá. Hãy thử lại sau!";
  } finally {
    // Luôn ẩn spinner và bật lại form dù thành công hay lỗi
    spinner.classList.add("d-none");
    [...form.elements].forEach(el => el.disabled = false);
  }
});


document.getElementById("modalRatingForm").addEventListener("submit", async function(e) {
  e.preventDefault();

  const movieTitle = document.getElementById("modalTitle").textContent.trim();
  const rating = document.getElementById("modalRating").value;
  const comment = document.getElementById("modalComment").value.trim();
  const alertBox = document.getElementById("modalRatingAlert");

  alertBox.classList.add("d-none");

  try {
    const res = await fetch("/rate_movie", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movie: movieTitle, rating, comment })
    });

    const data = await res.json();

    alertBox.classList.remove("d-none", "alert-danger", "alert-success");
    alertBox.classList.add(data.success ? "alert-success" : "alert-danger");
    alertBox.textContent = data.message;
    if (data.success) {
      document.getElementById("modalRatingForm").reset();

      // ✅ Cập nhật lại phần đánh giá đã submit
      await loadReviews();

      const modalElement = document.getElementById('movieDetailModal');
      const bootstrapModal = bootstrap.Modal.getInstance(modalElement);
      bootstrapModal.hide();

      // 🆕 Reset thông báo sau khi modal đóng
      modalElement.addEventListener('hidden.bs.modal', () => {
        document.getElementById("modalRatingForm").reset();
        alertBox.classList.add("d-none");
        alertBox.textContent = "";
      }, { once: true }); // chỉ chạy 1 lần

      const recRes = await fetch("/recommend");
      const recData = await recRes.json();

      const recContainer = document.getElementById("recommendationContainer");
      const recSection = document.getElementById("recommendationSection");

      if (recData.success && recData.movies.length > 0) {
        recContainer.innerHTML = "";

        recData.movies.forEach(movie => {
          const poster = movie.details?.poster || "https://via.placeholder.com/200x280?text=No+Image";
          const card = document.createElement("div");
          card.className = "movie-card";
          card.innerHTML = `<img src="${poster}" alt="${movie.title}" loading="lazy">`;

          card.addEventListener("click", () => openMovieModalByTmdb(movie.tmdbId, true));

          recContainer.appendChild(card);
        });

        recSection.style.display = "block";
        document.getElementById("recFadeRight")?.classList.remove("d-none");
        updateRecScrollButtons();

        // ✅ Cuộn đến phần gợi ý phim
        setTimeout(() => {
          const recSection = document.getElementById("recommendationSection");
          if (recSection) {
            recSection.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        }, 300);

      }
    }

  } catch (err) {
    alertBox.classList.remove("d-none", "alert-success");
    alertBox.classList.add("alert-danger");
    alertBox.textContent = "❌ Error submitting rating.";
  }
});

// Cuộn ngang cho phần gợi ý phim
const recLeftBtn = document.getElementById("recScrollLeft");
const recRightBtn = document.getElementById("recScrollRight");
const recContainer = document.getElementById("recommendationContainer");

function updateRecScrollButtons() {
  const maxScrollLeft = recContainer.scrollWidth - recContainer.clientWidth;
  const currentScroll = recContainer.scrollLeft;

  recLeftBtn.classList.toggle("d-none", currentScroll <= 10);
  recRightBtn.classList.toggle("d-none", currentScroll >= maxScrollLeft - 10);
}

recContainer.addEventListener("scroll", updateRecScrollButtons);

recLeftBtn.addEventListener("click", () => {
  recContainer.scrollBy({ left: -500, behavior: "smooth" });
});
recRightBtn.addEventListener("click", () => {
  recContainer.scrollBy({ left: 500, behavior: "smooth" });
});