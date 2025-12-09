async function loadReviews() {
  const container = document.getElementById("reviewsContainer");

  if (!container) return;

  // 🔍 Lấy trạng thái từ server
  try {
    const statusRes = await fetch("/admin/api/get_recent_reviews_status");
    const statusData = await statusRes.json();

    // ❌ Nếu đang bị tắt thì ẩn luôn
    if (statusData.status !== "on") {
      container.parentElement.style.display = "none"; // hoặc container.style.display = "none"
      return;
    }

    container.parentElement.style.display = ""; // hoặc container.style.display = "" nếu đang bật
  } catch (err) {
    console.error("❌ Lỗi khi kiểm tra trạng thái recent_reviews:", err);
    return;
  }

  container.innerHTML = ""; // Xóa nội dung cũ

  try {
    const res = await fetch("/get_reviews");
    const data = await res.json();

    if (data.success) {
      const reviews = data.reviews;

      if (reviews.length === 0) {
        container.innerHTML = '<p class="text-white">You have not review yet!</p>';
        return;
      }

      reviews.forEach((review) => {
          // Gán movie_id nếu không có (từ movieId hoặc tmdbId nếu hệ thống cho phép)
          if (!review.movie_id && review.movieId) {
            review.movie_id = review.movieId;
          }

          const card = document.createElement("div");
          card.className = "review-card position-relative";
          card.innerHTML = `
            <img src="${review.poster || 'https://via.placeholder.com/200x300?text=No+Image'}" alt="${review.title}">
            <div class="review-card-body">
              <strong>${review.title}</strong>
              <p class="text-muted">${review.comment || ''}</p>
            </div>
          `;
          card.addEventListener("click", () => openReviewModal(review));
          container.appendChild(card);
      });

      // Hiển thị các phần tử bị ẩn
      document.querySelectorAll('.fade-right').forEach(el => el.classList.remove('d-none'));

      // Cập nhật nút cuộn
      updateScrollButtons();
    } else {
      container.innerHTML = '<p class="text-danger">Không thể tải đánh giá.</p>';
    }
  } catch (error) {
    console.error("Lỗi khi tải đánh giá:", error);
    container.innerHTML = '<p class="text-danger">Lỗi khi tải đánh giá.</p>';
  }
}

// Cập nhật nút cuộn trái/phải
function updateScrollButtons() {
  const container = document.getElementById("reviewsContainer");
  const scrollLeftBtn = document.getElementById("reviewScrollLeft");
  const scrollRightBtn = document.getElementById("reviewScrollRight");

  if (!container || !scrollLeftBtn || !scrollRightBtn) return;

  const maxScrollLeft = container.scrollWidth - container.clientWidth;
  const currentScroll = container.scrollLeft;

  // Ẩn nút trái nếu đang ở đầu
  if (currentScroll <= 10) {
    scrollLeftBtn.classList.add("d-none");
  } else {
    scrollLeftBtn.classList.remove("d-none");
  }

  // Ẩn nút phải nếu đã cuộn đến cuối
  if (currentScroll >= maxScrollLeft - 10) {
    scrollRightBtn.classList.add("d-none");
  } else {
    scrollRightBtn.classList.remove("d-none");
  }
}

// Gọi khi trang tải xong
document.addEventListener("DOMContentLoaded", async () => {
  await loadReviews();

  const container = document.getElementById("reviewsContainer");
  const scrollLeftBtn = document.getElementById("reviewScrollLeft");
  const scrollRightBtn = document.getElementById("reviewScrollRight");

  if (!container || !scrollLeftBtn || !scrollRightBtn) return;

  // Sự kiện cuộn
  scrollLeftBtn.addEventListener("click", () => {
    container.scrollTo({ left: 0, behavior: "smooth" });
  });

  scrollRightBtn.addEventListener("click", () => {
    container.scrollTo({ left: container.scrollWidth, behavior: "smooth" });
  });

  container.addEventListener("scroll", updateScrollButtons);
});

// Hàm này có thể dùng sau khi submit đánh giá thành công
async function submitReview(movieId, rating, comment) {
  const res = await fetch("/submit_rating", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ movieId, rating, comment })
  });

  const data = await res.json();

  if (data.success) {
    alert("Đánh giá thành công!");

    // Cập nhật lại danh sách đánh giá
    await loadReviews();
  } else {
    alert("Đánh giá thất bại: " + data.message);
  }
}
document.addEventListener("DOMContentLoaded", () => {
  const recentReviewsToggle = document.getElementById("recentReviewsToggle");
  if (recentReviewsToggle) {
    // Load trạng thái ban đầu
    fetch("/admin/api/get_recent_reviews_status")
      .then(res => res.json())
      .then(data => {
        recentReviewsToggle.checked = data.status === "on";
      });

    // Bắt sự kiện bật/tắt
    recentReviewsToggle.addEventListener("change", () => {
      const newStatus = recentReviewsToggle.checked ? "on" : "off";
      fetch("/admin/api/set_recent_reviews_status", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus }),
      })
        .then(res => res.json())
        .then(data => {
          if (!data.success) alert("Không thể cập nhật trạng thái Recent Reviews!");
        });
    });
  }
});
