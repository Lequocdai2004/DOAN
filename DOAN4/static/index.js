document.addEventListener("DOMContentLoaded", function () {
  const backBtn = document.getElementById("backButton");
  if (backBtn) {
    backBtn.addEventListener("click", function (e) {
      e.preventDefault();
      window.history.back();
    });
  }
});

document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.getElementById("sidebar");
  const openBtn = document.getElementById("sidebarOpenBtn");
  const closeBtn = document.getElementById("sidebarCloseBtn");

  console.log("sidebar", sidebar);
  console.log("openBtn", openBtn);
  console.log("closeBtn", closeBtn);

  if (openBtn) {
    openBtn.addEventListener("click", () => {
      console.log("Open clicked");
      sidebar.classList.add("show");
    });
  }

  if (closeBtn) {
    closeBtn.addEventListener("click", () => {
      console.log("Close clicked");
      sidebar.classList.remove("show");
    });
  }
});



function loadSimilarMovies(movieId) {
  const sidebar = document.getElementById("globalSimilarSidebar");
  const listContainer = document.getElementById("globalSimilarList");

  if (!sidebar || !listContainer) return;

  // ✅ HỦY REQUEST TRƯỚC ĐÓ NẾU CÓ
  if (currentSimilarMoviesRequest) {
    currentSimilarMoviesRequest.abort();
    currentSimilarMoviesRequest = null;
  }

  // Hiển thị loading trong sidebar
  listContainer.innerHTML = `
    <div class="text-center text-muted py-4">
      <div class="spinner-border text-warning" role="status"></div>
      <div class="mt-2">Đang tải phim tương tự...</div>
    </div>
  `;

  // ✅ TẠO ABORT CONTROLLER ĐỂ HỦY REQUEST KHI CẦN
  const controller = new AbortController();
  const signal = controller.signal;
  currentSimilarMoviesRequest = controller;

  // ✅ TĂNG THỜI GIAN TIMEOUT VÀ THÊM RETRY
  const timeoutPromise = new Promise((_, reject) =>
    setTimeout(() => reject(new Error('Timeout')), 10000) // Tăng lên 10 giây
  );

  Promise.race([
    fetch(`/api/similar_movies/${movieId}`, { signal }),
    timeoutPromise
  ])
    .then(res => {
      if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`);
      return res.json();
    })
    .then(data => {
      currentSimilarMoviesRequest = null; // Reset sau khi thành công

      if (!data.success || !data.similar_movies?.length) {
        listContainer.innerHTML = `
          <div class="text-center text-muted py-4">
            <i class="fas fa-film fa-2x mb-2"></i>
            <div>Không tìm thấy phim tương tự</div>
          </div>`;
        return;
      }

      // ✅ TỐI ƯU HIỂN THỊ PHIM TƯƠNG TỰ
      listContainer.innerHTML = data.similar_movies.map(movie => `
        <div class="similar-movie-item" onclick="openSimilarMovieModal(${movie.movieId})">
          <div class="row g-2 align-items-center">
            <div class="col-4">
              <img src="${movie.poster}" alt="${movie.title}"
                   class="img-fluid rounded similar-movie-poster"
                   loading="lazy"
                   onerror="this.src='https://via.placeholder.com/80x120?text=No+Image'">
            </div>
            <div class="col-8">
              <h6 class="similar-movie-title mb-1">${movie.title}</h6>
              <p class="similar-movie-genres mb-1">${movie.genres ? movie.genres.split('|').slice(0,2).join(', ') : ''}</p>
              <small class="text-warning">⭐ ${movie.vote_average ? movie.vote_average.toFixed(1) : 'N/A'}</small>
            </div>
          </div>
        </div>
      `).join('');

      // ✅ MỞ SIDEBAR KHI ĐÃ LOAD XONG DỮ LIỆU
      openSimilarSidebar();

    })
    .catch(err => {
      currentSimilarMoviesRequest = null; // Reset khi có lỗi

      if (err.name === 'AbortError') {
        console.log('✅ Request phim tương tự đã được hủy');
        return;
      }

      console.error("❌ Lỗi tải phim tương tự:", err);
      listContainer.innerHTML = `
        <div class="text-center text-muted py-4">
          <i class="fas fa-exclamation-triangle mb-2"></i>
          <div>Lỗi tải phim tương tự</div>
          <small class="text-muted">Vui lòng thử lại sau</small>
        </div>`;
    });
}

// ✅ HÀM MỚI: MỞ MODAL TỪ PHIM TƯƠNG TỰ
function openSimilarMovieModal(movieId) {
  console.log('🎬 Mở modal từ phim tương tự:', movieId);

  // ✅ ĐÓNG SIDEBAR TRƯỚC KHI MỞ MODAL MỚI
  closeSimilarSidebar();

  // ✅ ĐỢI MỘT CHÚT ĐỂ ĐẢM BẢO SIDEBAR ĐÃ ĐÓNG
  setTimeout(() => {
    openMovieModal(movieId);
  }, 200);
}

// ✅ HÀM MỞ SIDEBAR
function openSimilarSidebar() {
  const sidebar = document.getElementById('globalSimilarSidebar');
  const backdrop = document.getElementById('sidebarBackdrop');

  if (sidebar) {
    sidebar.classList.add('show');
  }
  if (backdrop) {
    backdrop.classList.add('show');
  }
  document.body.classList.add('sidebar-open');
}

// ✅ HÀM ĐÓNG SIDEBAR
function closeSimilarSidebar() {
  const sidebar = document.getElementById('globalSimilarSidebar');
  const backdrop = document.getElementById('sidebarBackdrop');

  if (sidebar) {
    sidebar.classList.remove('show');
  }
  if (backdrop) {
    backdrop.classList.remove('show');
  }
  document.body.classList.remove('sidebar-open');

  // ✅ HỦY REQUEST ĐANG THỰC HIỆN KHI ĐÓNG SIDEBAR
  if (currentSimilarMoviesRequest) {
    currentSimilarMoviesRequest.abort();
    currentSimilarMoviesRequest = null;
  }
}

// ✅ FIX QUAN TRỌNG: Sửa sự kiện đóng modal chính
document.addEventListener('DOMContentLoaded', () => {
  const movieModalEl = document.getElementById('movieDetailModal');
  let isClosingMainModal = false;

  // ✅ SỰ KIỆN CHO SIDEBAR
  document.getElementById('closeSimilarSidebar')?.addEventListener('click', closeSimilarSidebar);
  document.getElementById('sidebarBackdrop')?.addEventListener('click', closeSimilarSidebar);

  if (movieModalEl) {
    // ✅ SỬA: Khi modal chính bắt đầu ẩn - chỉ đóng sidebar khi thực sự đóng modal chính
    movieModalEl.addEventListener('hide.bs.modal', () => {
      isClosingMainModal = true;
    });

    // ✅ SỬA: Khi modal chính hoàn toàn bị ẩn
    movieModalEl.addEventListener('hidden.bs.modal', () => {
      try {
        if (isClosingMainModal) {
          // ✅ CHỈ đóng sidebar khi modal chính thực sự đóng
          closeSimilarSidebar();
          console.log('Modal chính đã đóng - đóng sidebar');
        }

        // Reset trạng thái
        isClosingMainModal = false;

      } catch (err) {
        console.warn('⚠️ Lỗi khi dọn dẹp modal sau khi đóng:', err);
        isClosingMainModal = false;
      }
    });

    // ✅ SỬA: Khi modal mở - đảm bảo backdrop hiển thị đúng
    movieModalEl.addEventListener('show.bs.modal', () => {
      isClosingMainModal = false;
      const backdrop = document.getElementById("modalBackdrop");
      if (backdrop) {
        backdrop.style.display = 'block';
        backdrop.style.opacity = '1';
      }
      closeSimilarSidebar();
    });

    // ✅ THÊM: Khi modal hiển thị xong
    movieModalEl.addEventListener('shown.bs.modal', () => {
      const backdrop = document.getElementById("modalBackdrop");
      if (backdrop) {
        backdrop.style.display = 'block';
        backdrop.style.opacity = '1';
      }
    });
  }

  // ✅ THÊM: Xử lý cho các modal con (trailer, review) - KHÔNG ảnh hưởng đến trạng thái đóng modal chính
  const trailerModal = document.getElementById('trailerModal');
  if (trailerModal) {
    trailerModal.addEventListener('show.bs.modal', () => {
      // Đảm bảo modal chính vẫn giữ backdrop
      const mainBackdrop = document.getElementById("modalBackdrop");
      if (mainBackdrop) {
        mainBackdrop.style.display = 'block';
        mainBackdrop.style.opacity = '1';
      }
      // ✅ KHÔNG ảnh hưởng đến trạng thái đóng modal chính
      isClosingMainModal = false;
    });

    trailerModal.addEventListener('hidden.bs.modal', () => {
      // Đảm bảo modal chính vẫn giữ backdrop khi đóng modal con
      const mainBackdrop = document.getElementById("modalBackdrop");
      if (mainBackdrop) {
        mainBackdrop.style.display = 'block';
        mainBackdrop.style.opacity = '1';
      }
      // ✅ QUAN TRỌNG: KHÔNG ảnh hưởng đến trạng thái đóng modal chính
      isClosingMainModal = false;
    });
  }

  const reviewModal = document.getElementById('publicReviewModal');
  if (reviewModal) {
    reviewModal.addEventListener('show.bs.modal', () => {
      const mainBackdrop = document.getElementById("modalBackdrop");
      if (mainBackdrop) {
        mainBackdrop.style.display = 'block';
        mainBackdrop.style.opacity = '1';
      }
      // ✅ KHÔNG ảnh hưởng đến trạng thái đóng modal chính
      isClosingMainModal = false;
    });

    reviewModal.addEventListener('hidden.bs.modal', () => {
      const mainBackdrop = document.getElementById("modalBackdrop");
      if (mainBackdrop) {
        mainBackdrop.style.display = 'block';
        mainBackdrop.style.opacity = '1';
      }
      // ✅ QUAN TRỌNG: KHÔNG ảnh hưởng đến trạng thái đóng modal chính
      isClosingMainModal = false;
    });
  }

  const playMovieModal = document.getElementById('playMovieModal');
  if (playMovieModal) {
    playMovieModal.addEventListener('show.bs.modal', () => {
      const mainBackdrop = document.getElementById("modalBackdrop");
      if (mainBackdrop) {
        mainBackdrop.style.display = 'block';
        mainBackdrop.style.opacity = '1';
      }
      // ✅ KHÔNG ảnh hưởng đến trạng thái đóng modal chính
      isClosingMainModal = false;
    });

    playMovieModal.addEventListener('hidden.bs.modal', () => {
      const mainBackdrop = document.getElementById("modalBackdrop");
      if (mainBackdrop) {
        mainBackdrop.style.display = 'block';
        mainBackdrop.style.opacity = '1';
      }
      // ✅ QUAN TRỌNG: KHÔNG ảnh hưởng đến trạng thái đóng modal chính
      isClosingMainModal = false;
    });
  }
});

// ✅ THÊM: Hàm reset modal khi chuyển sang phim khác (nếu cần)
function resetMovieModal() {
  const backdrop = document.getElementById("modalBackdrop");
  if (backdrop) {
    backdrop.style.backgroundImage = '';
    backdrop.style.display = 'none';
  }
}



// ✅ BIẾN TOÀN CỤC ĐỂ THEO DÕI REQUEST
let currentSimilarMoviesRequest = null;

function openMovieModal(movieId, hideUserReview = true) {
  console.log('🎬 Mở modal phim:', movieId);

  // ✅ HỦY REQUEST PHIM TƯƠNG TỰ TRƯỚC ĐÓ (NẾU CÓ)
  if (currentSimilarMoviesRequest) {
    currentSimilarMoviesRequest.abort();
    currentSimilarMoviesRequest = null;
  }

  // ✅ ĐÓNG SIDEBAR CŨ TRƯỚC KHI MỞ MODAL MỚI
  closeSimilarSidebar();

  // ✅ HIỂN THỊ MODAL NGAY LẬP TỨC - CHỈ HIỆN MODAL, KHÔNG CHỜ DỮ LIỆU
  const modalEl = document.getElementById('movieDetailModal');
  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  modal.show();

//  openSimilarSidebar();

  // ✅ Hiển thị loading spinner ngay lập tức
  const centerSpinner = document.getElementById("modalCenterSpinner");
  if (centerSpinner) centerSpinner.classList.remove("d-none");

  // ✅ TẢI DỮ LIỆU SAU KHI MODAL ĐÃ HIỂN THỊ
  fetch(`/movie_details/${movieId}`)
    .then(res => res.json())
    .then(data => {
      // ✅ Ẩn loading spinner khi có dữ liệu
      if (centerSpinner) centerSpinner.classList.add("d-none");

      if (data.error) {
        console.error("Lỗi chi tiết phim:", data.error);
        return;
      }

      // Cập nhật thông tin cơ bản NHANH
      document.getElementById("modalTitle").textContent = data.title;

      const descText = document.getElementById("descriptionText");
      const toggleBtn = document.getElementById("toggleDescriptionBtn");

      if (!descText || !toggleBtn) {
        console.warn("⚠️ Không tìm thấy phần tử mô tả phim trong modal.");
        return;
      }

      let fullDescription = data.description || "Không có mô tả.";
      const maxLength = 180;

      if (fullDescription.length > maxLength) {
        const shortDesc = fullDescription.substring(0, maxLength) + "...";
        descText.textContent = shortDesc;
        toggleBtn.style.display = "inline";
        toggleBtn.textContent = "See more";

        toggleBtn.onclick = () => {
          const expanded = toggleBtn.textContent === "Shorten";

          // Lấy chiều cao hiện tại để chuyển mượt
          descText.style.height = "auto";
          const startHeight = descText.scrollHeight + "px";

          if (expanded) {
            descText.textContent = shortDesc;
            toggleBtn.textContent = "See more";
          } else {
            descText.textContent = fullDescription;
            toggleBtn.textContent = "Shorten";
          }

          // Đặt lại để có animation
          requestAnimationFrame(() => {
            const endHeight = descText.scrollHeight + "px";
            descText.style.height = startHeight;
            requestAnimationFrame(() => {
              descText.style.height = endHeight;
            });
          });

          // Sau khi chuyển xong thì reset height
          setTimeout(() => {
            descText.style.height = "auto";
          }, 400);
        };
      } else {
        descText.textContent = fullDescription;
        toggleBtn.style.display = "none";
      }

      document.getElementById("modalBackdrop").style.backgroundImage = `url('${data.poster}')`;

      document.getElementById("watchTrailerBtn").onclick = async () => {
        const trailerCenterSpinner = document.getElementById("modalCenterSpinner");
        if (trailerCenterSpinner) trailerCenterSpinner.classList.remove("d-none");

        const embedContainer = document.getElementById("trailerEmbedContainer");
        if (embedContainer) embedContainer.innerHTML = ""; // Xóa nội dung cũ

        try {
          const res = await fetch(`/movie_trailer_by_title?title=${encodeURIComponent(data.title)}`);
          const trailerData = await res.json();

          if (trailerData.youtube_key && embedContainer) {
            embedContainer.innerHTML = `
              <iframe src="https://www.youtube.com/embed/${trailerData.youtube_key}"
                      frameborder="0" allowfullscreen class="w-100 h-100 rounded"></iframe>`;
          } else if (embedContainer) {
            embedContainer.innerHTML = `<div class="p-3 text-warning">Không tìm thấy trailer.</div>`;
          }

          if (trailerCenterSpinner) trailerCenterSpinner.classList.add("d-none");

          const trailerModal = document.getElementById("trailerModal");
          if (trailerModal) {
            const modalInstance = new bootstrap.Modal(trailerModal);
            modalInstance.show();
          }

        } catch (err) {
          console.error("❌ Lỗi khi tải trailer:", err);
          if (embedContainer) {
            embedContainer.innerHTML = `<div class="p-3 text-danger">Lỗi khi tải trailer.</div>`;
          }
          if (trailerCenterSpinner) trailerCenterSpinner.classList.add("d-none");

          const trailerModal = document.getElementById("trailerModal");
          if (trailerModal) {
            const modalInstance = new bootstrap.Modal(trailerModal);
            modalInstance.show();
          }
        }
      };

      if (typeof resetReviewButtons === 'function') {
        resetReviewButtons("default");
      }

      // Cập nhật thông tin phụ
      const infoContainer = document.getElementById("modalInfo");
      if (infoContainer) {
        infoContainer.innerHTML = "";

        const parts = [];
        if (data.genres) parts.push(data.genres);
        if (data.release_date && data.release_date !== "Không rõ")
          parts.push(`📅 ${data.release_date.slice(0, 4)}`);
        if (data.runtime && data.runtime > 0)
          parts.push(`⏱️ ${data.runtime} minutes`);
        if (data.vote_average > 0)
          parts.push(`⭐ ${data.vote_average.toFixed(1)} (${data.vote_count} reviews)`);

        parts.forEach((text, idx) => {
          if (idx > 0) {
            const dot = document.createElement("span");
            dot.className = "text-muted mx-1";
            dot.textContent = "•";
            infoContainer.appendChild(dot);
          }
          const item = document.createElement("span");
          item.textContent = text;
          infoContainer.appendChild(item);
        });
      }

      // Nút yêu thích
      const favBtn = document.getElementById("modalFavoriteBtn");
      if (favBtn) {
        favBtn.setAttribute("data-movie-id", movieId);
        if (typeof checkFavoriteStatus === 'function') {
          checkFavoriteStatus(movieId);
        }
      }

      // Ẩn form viết review nếu đang mở
      const reviewCollapseEl = document.getElementById('reviewFormCollapse');
      if (reviewCollapseEl) {
        const collapseInstance = bootstrap.Collapse.getInstance(reviewCollapseEl);
        if (collapseInstance) {
          collapseInstance.hide();
        } else {
          new bootstrap.Collapse(reviewCollapseEl, { toggle: false });
        }
      }

      // Gán sự kiện cho nút Write a review
      const writeReviewBtn = document.getElementById('writeReviewBtn');
      if (writeReviewBtn && reviewCollapseEl) {
        writeReviewBtn.onclick = () => {
          const currentCollapse = bootstrap.Collapse.getOrCreateInstance(reviewCollapseEl);
          currentCollapse.toggle();
        };
      }

      // 👉 Ẩn hoặc hiện phần hiển thị đánh giá người dùng tùy theo nơi gọi
      const userReviewDisplay = document.getElementById("userReviewDisplay");
      if (userReviewDisplay) {
        const reviewInstance = bootstrap.Collapse.getOrCreateInstance(userReviewDisplay);
        if (hideUserReview) {
          reviewInstance.hide(); // ← Ẩn collapse đúng cách
        } else {
          reviewInstance.show(); // ← Hiện nếu được phép
        }
      }

      const viewReviewBtn = document.getElementById("viewReviewBtn");
      const backdrop = document.getElementById("publicReviewBackdrop");
      if (viewReviewBtn) {
        viewReviewBtn.setAttribute("data-movie-id", data.movieId);  // ✅ Lấy từ API trả về
        viewReviewBtn.style.display = "inline-block";
      }
      if (backdrop && data.poster) {
        backdrop.style.backgroundImage = `url('${data.poster}')`;
      }

      // ✅ Nút "Play Movie" nếu có video_url
        const watchBtn = document.getElementById("watchMovieBtn");
        if (watchBtn) {
          // Kiểm tra ngày phát hành
          let isReleased = true;
          if (data.release_date) {
            const today = new Date();
            const releaseDate = new Date(data.release_date);
            isReleased = releaseDate <= today; // Đã ra mắt
          }

          if (isReleased && data.video_url) {
            watchBtn.classList.remove("d-none");
            watchBtn.onclick = async () => {
              if (typeof isLoggedIn !== 'undefined' && isLoggedIn !== true) {
                window.location.href = "/login";
                return;
              }

              // Lưu watch history khi bắt đầu xem
              await fetch("/api/save_watch_history", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ movie_id: data.movieId })
              });

              try {
                await fetch(`/api/increase_view_count?movie_id=${data.movieId}`, { method: "POST" });
              } catch (err) {
                console.error("❌ Lỗi tăng view count:", err);
              }

              if (typeof openWatchMovieModalFromDB === 'function') {
                openWatchMovieModalFromDB(data.video_url, data.movieId);

                // 🔥 THÊM: Kiểm tra gợi ý sau khi bắt đầu xem (vì watch history đã được lưu)
                setTimeout(() => {
                  checkAndShowRecommendations('watch');
                }, 2000);
              }
            };
          } else {
            watchBtn.classList.add("d-none"); // Ẩn nút nếu chưa phát hành hoặc không có video
          }
        }

         loadSimilarMovies(movieId);

    })
    .catch(err => {
      console.error("Lỗi lấy chi tiết phim:", err);

      openSimilarSidebar();

      if (centerSpinner) centerSpinner.classList.add("d-none");
      alert("Lỗi khi tải chi tiết phim.");

    });
}



function resetReviewButtons(mode = "default") {
  const writeReviewBtn = document.getElementById("writeReviewBtn");
  const viewReviewBtn = document.getElementById("viewReviewBtn");
  const reviewDisplay = document.getElementById("userReviewDisplay");

  if (writeReviewBtn) writeReviewBtn.style.display = "none";
  if (viewReviewBtn) viewReviewBtn.style.display = "none";

  if (reviewDisplay) {
    const collapseInstance = bootstrap.Collapse.getOrCreateInstance(reviewDisplay);
    collapseInstance.hide();
  }

  // 👉 Luôn hiển thị nút xem đánh giá
  if (viewReviewBtn) viewReviewBtn.style.display = "inline-block";

  // 👉 Chỉ hiển thị nút viết nếu người dùng chưa đánh giá
  if (mode === "default") {
    if (writeReviewBtn) writeReviewBtn.style.display = "inline-block";
  }
}

function openReviewModal(review) {
  // Gán tiêu đề và mô tả phim
  document.getElementById("modalTitle").textContent = review.title;
  document.getElementById("modalDescription").textContent = review.overview || "(Không có mô tả)";
  document.getElementById("modalBackdrop").style.backgroundImage = `url('${review.poster}')`;

  // 👉 Xác định nếu có review thì dùng "history", nếu không thì dùng "default"
  const mode = review.comment || review.rating ? "history" : "default";
  resetReviewButtons(mode);

  // Cập nhật thông tin phụ
  const infoContainer = document.getElementById("modalInfo");
  infoContainer.innerHTML = "";

  const parts = [];
  if (review.genres) parts.push(review.genres);
  if (review.release_date)
    parts.push(`📅 ${new Date(review.release_date).getFullYear()}`);
  if (review.runtime && review.runtime > 0)
    parts.push(`⏱️ ${review.runtime} minutes`);
  if (review.vote_average && review.vote_average > 0)
    parts.push(`⭐ ${review.vote_average.toFixed(1)} (${review.vote_count || 0} reviews)`);

  parts.forEach((text, idx) => {
    if (idx > 0) {
      const dot = document.createElement("span");
      dot.className = "text-muted mx-1";
      dot.textContent = "•";
      infoContainer.appendChild(dot);
    }
    const item = document.createElement("span");
    item.textContent = text;
    infoContainer.appendChild(item);
  });

  // 👉 Xử lý nút yêu thích (chỉ hiển thị, không tương tác)
  const favBtn = document.getElementById("modalFavoriteBtn");
  favBtn.setAttribute("data-movie-id", review.movie_id);
  favBtn.classList.remove("active");
  favBtn.querySelector("i").className = "fa-regular fa-heart text-white";
  checkFavoriteStatus(review.movie_id);

  // 👉 Ẩn form viết review nếu đang mở
  const reviewCollapseEl = document.getElementById("reviewFormCollapse");
  const collapseInstance = bootstrap.Collapse.getInstance(reviewCollapseEl);
  if (collapseInstance) {
    collapseInstance.hide();
  } else {
    new bootstrap.Collapse(reviewCollapseEl, { toggle: false });
  }

  // Xử lý sự kiện nút xem trailer
  const trailerBtn = document.getElementById("watchTrailerBtn");
  const centerSpinner = document.getElementById("modalCenterSpinner");

    if (trailerBtn) {
      trailerBtn.onclick = async () => {

        // 👉 Hiện loading ở giữa modal
        centerSpinner.classList.remove("d-none");
        trailerBtn.disabled = true;

        const embedContainer = document.getElementById("trailerEmbedContainer");
        embedContainer.innerHTML = "";

        try {
          const res = await fetch(`/movie_trailer_by_title?title=${encodeURIComponent(review.title)}`);
          const trailerData = await res.json();

          if (trailerData.youtube_key) {
            embedContainer.innerHTML = `
              <iframe src="https://www.youtube.com/embed/${trailerData.youtube_key}"
                      frameborder="0" allowfullscreen class="w-100 h-100 rounded"></iframe>`;
          } else {
            embedContainer.innerHTML = `<div class="p-3 text-warning">Không tìm thấy phim.</div>`;
          }

          const modal = new bootstrap.Modal(document.getElementById("trailerModal"));
          modal.show();

        } catch (err) {
          console.error("❌ Lỗi khi tải trailer:", err);
          embedContainer.innerHTML = `<div class="p-3 text-danger">Lỗi khi tải trailer.</div>`;
          const modal = new bootstrap.Modal(document.getElementById("trailerModal"));
          modal.show();
        }finally {
          // 👉 Ẩn spinner & mở lại nút
          centerSpinner.classList.add("d-none");
          trailerBtn.disabled = false;
        }
      };
    }

    const viewReviewBtn = document.getElementById("viewReviewBtn");
    const backdrop = document.getElementById("publicReviewBackdrop");

    if (viewReviewBtn) {
      viewReviewBtn.setAttribute("data-movie-id", review.movie_id);
      viewReviewBtn.style.display = "inline-block"; // hiện lại nút nếu trước đó đã ẩn
    }
    if (backdrop && review.poster) {
      backdrop.style.backgroundImage = `url('${review.poster}')`;
    }

    // ✅ Nút "Play Movie" nếu có video_url
    const watchBtn = document.getElementById("watchMovieBtn");

    if (watchBtn) {

      watchBtn.classList.remove("d-none"); // ✅ Luôn hiện nút

      watchBtn.onclick = async () => {

       // ⚠️ Kiểm tra nếu chưa đăng nhập
        if (typeof isLoggedIn !== 'undefined' && isLoggedIn !== true) {
              // ❌ Nếu chưa đăng nhập, chuyển hướng sang trang login
              window.location.href = "/login";
              return;
        }

        if (!review.video_url) {
          alert("❌ Phim này chưa có dữ liệu để phát.");
          return;
        }

         await fetch("/api/save_watch_history", {
           method: "POST",
           headers: { "Content-Type": "application/json" },
           body: JSON.stringify({ movie_id: review.movieId })  // hoặc movieId nếu bạn có từ bên ngoài
         });

        try {
          // ✅ Gửi request để tăng view count
          await fetch(`/api/increase_view_count?movie_id=${review.movieId || review.movie_id}`, {
            method: "POST",
          });
          console.log("✅ View count increased");
        } catch (err) {
          console.error("❌ Lỗi tăng view count:", err);
        }

        // ✅ Mở modal phát phim
        openWatchMovieModalFromDB(review.video_url);
      };
    }


  // 👉 Mở modal
  const modal = new bootstrap.Modal(document.getElementById("movieDetailModal"));
  modal.show();

}
document.addEventListener("DOMContentLoaded", () => {
  const viewReviewBtn = document.getElementById("viewReviewBtn");
  const reviewDisplay = document.getElementById("userReviewDisplay");

  if (reviewDisplay) {
    const instance = bootstrap.Collapse.getOrCreateInstance(reviewDisplay);
    instance.hide(); // Ẩn mặc định
  }

  if (viewReviewBtn) {
    viewReviewBtn.addEventListener("click", async function () {
      const movieId = this.getAttribute("data-movie-id");
      const isTmdb = this.getAttribute("data-is-tmdb") === "true";

      if (!movieId) return;

      const param = isTmdb ? `tmdb_id=${movieId}` : `movie_id=${movieId}`;
      const res = await fetch(`/api/public_reviews?${param}`);
      const data = await res.json();

      const reviewList = document.getElementById("publicReviewList");
      reviewList.innerHTML = "";

      if (data.success && data.reviews.length > 0) {
          const template = document.getElementById("reviewTemplate");

          data.reviews.forEach((review) => {
              const clone = document.getElementById("reviewTemplate").content.cloneNode(true);

              clone.querySelector(".review-username").textContent = review.username;
              clone.querySelector(".review-time").textContent = new Date(review.timestamp).toLocaleString();
              clone.querySelector(".review-rating").textContent = review.rating || "?";
              clone.querySelector(".review-comment").innerHTML = review.comment || "<em>(No comment.)</em>";

              const likeBtn = clone.querySelector(".like-btn");
              const dislikeBtn = clone.querySelector(".dislike-btn");
              const likeCount = clone.querySelector(".like-count");
              const likeIcon = likeBtn.querySelector("i");

              // ✅ Gán số lượt like từ server
              let count = parseInt(review.likes || "0");
              likeCount.textContent = count;
              if (count > 0) {
                  likeCount.classList.remove("d-none");
                  likeIcon.classList.add("bi-hand-thumbs-up-fill");

                  // Thêm tooltip
                  likeCount.setAttribute("data-bs-toggle", "tooltip");
                  likeCount.setAttribute("data-bs-placement", "top");
                  likeCount.setAttribute("title", "Đang tải...");

                  fetch(`/api/review_likes?rating_id=${review.ratingId}`)
                    .then(res => res.json())
                    .then(result => {
                      if (result.success) {
                        const names = result.users.join("<br>");
                likeCount.setAttribute("data-bs-html", "true");  // Cho phép HTML trong tooltip
                likeCount.setAttribute("title", names || "Không có ai thích");

                const tooltip = bootstrap.Tooltip.getOrCreateInstance(likeCount);
                tooltip.setContent({ '.tooltip-inner': names });
                      }
                    })
                    .catch(err => {
                      console.error("❌ Lỗi tải danh sách likes:", err);
                    });
              }
            // 👇 Luôn đặt màu trắng ban đầu
            likeIcon.classList.add("text-white");
              likeBtn.addEventListener("click", async function () {
                const isLiked = likeIcon.classList.contains("bi-hand-thumbs-up-fill");
                try {
                  const res = await fetch("/api/toggle_like", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ rating_id: review.ratingId })
                  });
                  const result = await res.json();

                  if (result.redirect_url) {
                    window.location.href = result.redirect_url;
                    return;
                  }

                  if (result.success) {
                    if (result.liked) {
                      likeIcon.className = "bi bi-hand-thumbs-up-fill fs-5 text-primary";
                      likeCount.classList.remove("d-none");
                      likeCount.textContent = parseInt(likeCount.textContent || "0") + 1;
                    } else {
                      likeIcon.className = "bi bi-hand-thumbs-up fs-5";
                      const newCount = parseInt(likeCount.textContent || "1") - 1;
                      likeCount.textContent = newCount;
                      if (newCount <= 0) likeCount.classList.add("d-none");
                    }
                  } else {
                    alert(result.message || "Lỗi hệ thống!");
                  }
                } catch (err) {
                  console.error("❌ Lỗi khi gửi Like:", err);
                }
              });

              dislikeBtn.addEventListener("click", () => {
                alert("Bạn không thích bình luận này 😅");
              });

              reviewList.appendChild(clone);

              const tooltipTriggerList = clone.querySelectorAll('[data-bs-toggle="tooltip"]');
              tooltipTriggerList.forEach(el => new bootstrap.Tooltip(el));
          });
      } else {
          reviewList.innerHTML = `<div class="text-warning">No comments for this movie.</div>`;
      }
      const backdrop = document.getElementById("publicReviewBackdrop");
      if (backdrop && data.poster) {
        backdrop.style.backgroundImage = `url('${data.poster}')`;
      }
      const publicModal = new bootstrap.Modal(document.getElementById("publicReviewModal"));
      publicModal.show();
    });
  }
});

document.addEventListener("DOMContentLoaded", () => {
    const loginForm = document.getElementById("loginForm");
    if (loginForm) {
        loginForm.addEventListener("submit", async function (e) {
            e.preventDefault();

            const username = document.getElementById("username").value.trim();
            const password = document.getElementById("password").value.trim();
            const loginMessage = document.getElementById("loginMessage");

            const response = await fetch("/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username, password })
            });

            const result = await response.json();
            console.log(result);

            if (result.success) {
                loginMessage.textContent = result.message; // hiện ✅ Đăng nhập thành công
                loginMessage.classList.add("text-success");

                setTimeout(() => {
                    window.location.href = result.redirect;
                }, 1000); // Chờ 1s cho người dùng thấy thông báo rồi mới chuyển
            } else {
                loginMessage.textContent = result.message;
                loginMessage.classList.add("text-danger");
            }
        });
    }
});

document.addEventListener("DOMContentLoaded", function () {
  const toggleBtn = document.getElementById("togglePassword");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      const passwordInput = document.getElementById("password");
      const icon = this.querySelector("i");

      if (passwordInput.type === "password") {
        passwordInput.type = "text";
        icon.classList.remove("fa-eye");
        icon.classList.add("fa-eye-slash");
      } else {
        passwordInput.type = "password";
        icon.classList.remove("fa-eye-slash");
        icon.classList.add("fa-eye");
      }
    });
  }
});

document.addEventListener("DOMContentLoaded", () => {
  const registerForm = document.getElementById("registerForm");
  const registerMessage = document.getElementById("registerMessage");
  const passwordInput = document.getElementById("reg_password");

  let passwordStrength;

  // ✅ Chỉ tạo và gắn phần hiển thị nếu ô mật khẩu tồn tại
  if (passwordInput) {
    passwordStrength = document.createElement("small");
    passwordStrength.id = "passwordStrength";
    passwordStrength.classList.add("form-text", "mt-1");
    passwordInput.parentNode.appendChild(passwordStrength);

    // Hàm đánh giá độ mạnh của mật khẩu
    function checkPasswordStrength(password) {
      if (password.length <= 4) {
        passwordStrength.textContent = "⚠️ Password must be longer than 4 characters.";
        passwordStrength.className = "form-text text-danger mt-1";
        return false;
      }

      let score = 0;
      if (/[a-z]/.test(password)) score++;
      if (/[A-Z]/.test(password)) score++;
      if (/[0-9]/.test(password)) score++;
      if (/[^a-zA-Z0-9]/.test(password)) score++;

      if (score <= 1) {
        passwordStrength.textContent = "Weak password";
        passwordStrength.className = "form-text text-danger mt-1";
      } else if (score === 2 || score === 3) {
        passwordStrength.textContent = "Medium password";
        passwordStrength.className = "form-text text-warning mt-1";
      } else {
        passwordStrength.textContent = "Strong password";
        passwordStrength.className = "form-text text-success mt-1";
      }
      return true;
    }

    // Lắng nghe khi nhập mật khẩu
    passwordInput.addEventListener("input", () => {
      checkPasswordStrength(passwordInput.value);
    });

    // Xử lý submit form
    if (registerForm) {
      registerForm.addEventListener("submit", async function (e) {
        e.preventDefault();

        const username = document.getElementById("reg_username").value.trim();
        const email = document.getElementById("reg_email").value.trim();
        const password = passwordInput.value;
        const repeat = document.getElementById("reg_password_repeat").value;

        if (!checkPasswordStrength(password) || password.length <= 4) {
          registerMessage.textContent = "⚠️ Password must be longer than 4 characters.";
          registerMessage.className = "text-danger";
          return;
        }

        if (password !== repeat) {
          registerMessage.textContent = "⚠️ The re-entered password does not match.";
          registerMessage.className = "text-danger";
          return;
        }

        try {
          const res = await fetch("/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username,
              email,
              password,
              confirm_password: repeat
            })
          });

          const result = await res.json();

          registerMessage.className = result.success ? "text-success" : "text-danger";
          registerMessage.textContent = result.message;

          if (result.success) {
            passwordStrength.textContent = "";
            setTimeout(() => {
              window.location.href = "/package";
            }, 1000);
          }
        } catch (error) {
          registerMessage.textContent = "Lỗi hệ thống, vui lòng thử lại sau.";
          registerMessage.className = "text-danger";
        }
      });
    }
  }
});


document.addEventListener("DOMContentLoaded", async () => {
  const loginBtn = document.getElementById("loginBtn");
  const logoutForm = document.getElementById("logoutForm");
  const confirmLogoutBtn = document.getElementById("confirmLogoutBtn");

  try {
    const res = await fetch("/check_login");
    const data = await res.json();

    if (data.logged_in) {
      loginBtn.style.display = "none";
      logoutForm.style.display = "inline-block";
    } else {
      loginBtn.style.display = "inline-block";
      logoutForm.style.display = "none";
    }
  } catch (error) {
    console.error("Lỗi khi kiểm tra đăng nhập:", error);
  }

  if (logoutForm) {
    logoutForm.addEventListener("submit", (e) => {
      e.preventDefault();

      const modal = new bootstrap.Modal(document.getElementById("logoutConfirmModal"));
      modal.show();

      confirmLogoutBtn.onclick = async () => {
        modal.hide();

        try {
          const res = await fetch("/logout", { method: "POST" });
          const data = await res.json();

          if (data.success) {
            window.location.href = "/";
          } else {
            alert("Đăng xuất thất bại, vui lòng thử lại.");
          }
        } catch (error) {
          console.error("Lỗi khi đăng xuất:", error);
          alert("Lỗi server khi đăng xuất.");
        }
      };
    });
  }
});


function updatePassword() {
  const username = document.getElementById('username').value.trim();
  const email = document.getElementById('reg_email').value.trim();
  const newPassword = document.getElementById('newPassword').value.trim();
  const code = document.getElementById('verificationCode').value.trim();

  if (!username || !email || !newPassword || !code) {
    alert("Vui lòng nhập đầy đủ thông tin.");
    return;
  }

  fetch('/verify_reset_code', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      username: username,
      email: email,
      new_password: newPassword,
      code: code
    })
  })
  .then(res => res.json())
  .then(data => {
    const result = document.getElementById('result');
    result.innerText = data.message;
    result.style.color = data.success ? 'green' : 'red';

    if (data.success && data.redirect) {
      setTimeout(() => {
        window.location.assign(data.redirect);
      }, 1500);
    }
  })
  .catch(err => {
    console.error('Lỗi khi cập nhật mật khẩu:', err);
    alert('Đã xảy ra lỗi, vui lòng thử lại sau!');
  });
}

function sendVerificationCode() {
  const username = document.getElementById("username").value.trim();
  const email = document.getElementById("reg_email").value.trim();

  if (!username || !email) {
    alert("Vui lòng nhập đầy đủ username và email.");
    return;
  }

  fetch('/send_reset_code', {
    method: 'POST',
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, email })
  })
  .then(res => res.json())
  .then(data => {
    const result = document.getElementById('result');
    result.innerText = data.message;
    result.style.color = data.success ? 'green' : 'red';

    if (data.success) {
      // Hiện ô nhập mã xác nhận
      document.getElementById('codeVerifySection').classList.remove('d-none');
      document.getElementById('updateBtnContainer').classList.remove('d-none');
    }
  })
  .catch(err => {
    console.error('Lỗi gửi mã xác nhận:', err);
    alert("Đã xảy ra lỗi khi gửi mã xác nhận.");
  });
}

document.addEventListener("DOMContentLoaded", () => {
  const searchButton = document.getElementById("searchButton");
  const searchFormInput = document.getElementById("searchForm");

  if (searchButton) {
    searchButton.addEventListener("click", handleSearch);
  }

  if (searchFormInput) {
    searchFormInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        handleSearch();
      }
    });
  }
});

async function handleSearch() {
  const query = document.getElementById("searchForm").value.trim();
  if (!query) return;

  const section = document.getElementById("searchSection");
  const searchContainer = document.getElementById("searchResultsContainer");
  const spinner = document.getElementById("searchLoading");

  document.getElementById("searchScrollRight")?.classList.add("d-none");
  document.getElementById("searchScrollLeft")?.classList.add("d-none");
  document.getElementById("searchFadeRight")?.classList.add("d-none");

  // Bắt đầu tìm kiếm
  spinner.classList.remove("d-none");
  searchContainer.classList.add("d-none");
  section.style.display = "block";

  try {
    const res = await fetch("/search_movies", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ query }),
    });

    const data = await res.json();
    searchContainer.innerHTML = "";

    if (!data.results || data.results.length === 0) {
      spinner.classList.add("d-none");
      searchContainer.innerHTML = `<p class="text-center text-white mt-3">❌ Không có phim phù hợp, bạn thử tìm phim khác nhé!</p>`;
      searchContainer.classList.remove("d-none");
      return;
    }

    // Hiển thị danh sách phim
    data.results.forEach((movie) => {
      // ✅ Ưu tiên lấy đúng poster_path từ API
      let poster = movie.poster_path;
      if (!poster || !poster.startsWith("http")) {
        poster = "https://via.placeholder.com/200x280?text=No+Image";
      }

      const card = document.createElement("div");
      card.className = "movie-card";
      card.innerHTML = `<img src="${poster}" alt="${movie.title}" loading="lazy">`;

      card.addEventListener("click", () => {
        if (movie.movieId) {
          openMovieModal(movie.movieId);
        } else {
          console.warn("Không có movieId cho phim này");
        }
      });

      searchContainer.appendChild(card);
    });

    // Hiện kết quả
    spinner.classList.add("d-none");
    searchContainer.classList.remove("d-none");
    document.getElementById("searchFadeRight")?.classList.remove("d-none");
    updateSearchScrollButtons();
    document.getElementById("searchForm")?.focus();

  } catch (error) {
    console.error("Lỗi tìm kiếm:", error);
    spinner.classList.add("d-none");
  }
}

const searchInput = document.getElementById("searchForm");
const suggestionBox = document.getElementById("autocompleteList");
const searchButton = document.getElementById("searchButton");

// Cập nhật vị trí gợi ý dưới input-group
function positionAutocompleteBox() {
  const rect = searchInput.getBoundingClientRect();
  suggestionBox.style.top = `${rect.bottom + window.scrollY}px`;
  suggestionBox.style.left = `${rect.left + window.scrollX}px`;
  suggestionBox.style.width = `${rect.width + searchButton.offsetWidth}px`;
}

searchInput.addEventListener("input", async () => {
  positionAutocompleteBox();
  const query = searchInput.value.trim();
  if (!query) {
    suggestionBox.classList.add("d-none");
    return;
  }

  const res = await fetch(`/autocomplete?q=${encodeURIComponent(query)}`);
  const suggestions = await res.json();

  suggestionBox.innerHTML = "";
  if (suggestions.length === 0) {
    suggestionBox.classList.add("d-none");
    return;
  }

  suggestions.forEach(title => {
    const item = document.createElement("li");
    item.className = "list-group-item list-group-item-action";
    item.textContent = title;

    item.addEventListener("click", () => {
      searchInput.value = title;
      suggestionBox.classList.add("d-none");
      handleSearch(); // Hàm bạn đã viết để thực hiện tìm kiếm
    });

    suggestionBox.appendChild(item);
  });

  suggestionBox.classList.remove("d-none");
});

// Ẩn khi click ra ngoài
document.addEventListener("click", (e) => {
  const isInside = e.target.closest("#autocompleteList") || e.target.closest("#searchForm") || e.target.closest("#searchButton");
  if (!isInside) {
    suggestionBox.classList.add("d-none");
  }
});


const searchLeftBtn = document.getElementById("searchScrollLeft");
const searchRightBtn = document.getElementById("searchScrollRight");
const searchContainer = document.getElementById("searchResultsContainer");

function updateSearchScrollButtons() {
  const maxScrollLeft = searchContainer.scrollWidth - searchContainer.clientWidth;
  const currentScroll = searchContainer.scrollLeft;

  searchLeftBtn.classList.toggle("d-none", currentScroll <= 10);
  searchRightBtn.classList.toggle("d-none", currentScroll >= maxScrollLeft - 10);
}

searchContainer.addEventListener("scroll", updateSearchScrollButtons);

searchLeftBtn.addEventListener("click", () => {
  searchContainer.scrollBy({ left: -500, behavior: "smooth" });
});
searchRightBtn.addEventListener("click", () => {
  searchContainer.scrollBy({ left: 500, behavior: "smooth" });
});


function toggleDropdown(event) {
    event.preventDefault();
    const dropdown = document.getElementById("dropdownMenu");
    dropdown.style.display = dropdown.style.display === "block" ? "none" : "block";
  }

document.addEventListener("DOMContentLoaded", async () => {
  try {
    const res = await fetch("/get_username", { credentials: "include" });
    const data = await res.json();

    const display = document.getElementById("usernameDisplay");

    if (data.logged_in) {
      display.textContent = data.username;
      display.removeAttribute("href");
      display.style.cursor = "default";
    } else {
      display.textContent = "Sign In";
      display.setAttribute("href", "/login");
    }
  } catch (err) {
    console.error("Lỗi khi lấy thông tin đăng nhập:", err);
  }
});

document.addEventListener("DOMContentLoaded", async () => {
  const display = document.getElementById("usernameDisplay");

  try {
    const res = await fetch("/get_user_info");
    const data = await res.json();

    if (data.logged_in) {
      display.textContent = data.username;
      display.style.cursor = "pointer";

      // Gán thông tin vào modal khi nhấn
      display.addEventListener("click", () => {
        document.getElementById("modalUsername").textContent = data.username;
        document.getElementById("modalEmail").textContent = data.email;
        document.getElementById("modalRole").textContent = data.role;
        document.getElementById("modalCreatedAt").textContent = new Date(data.created_at).toLocaleString();
        new bootstrap.Modal(document.getElementById("userInfoModal")).show();
      });
    } else {
      display.textContent = "Sign In";
      display.setAttribute("href", "/login");
    }
  } catch (err) {
    console.error("Lỗi khi lấy thông tin người dùng:", err);
  }
});
function openEditInfoModal() {
  fetch("/get_user_info")
    .then(res => res.json())
    .then(data => {
      if (data.logged_in) {
        document.getElementById("editUsername").value = data.username || "";
        document.getElementById("editEmail").value = data.email || "";
        document.getElementById("editRole").textContent = data.role || "";
        document.getElementById("editCreatedAt").textContent = data.created_at || "";

        new bootstrap.Modal(document.getElementById("editInfoModal")).show();
      } else {
        alert("Không thể tải thông tin người dùng!");
      }
    })
    .catch(err => {
      console.error("Lỗi khi tải user info:", err);
      alert("Lỗi server khi lấy thông tin.");
    });
}

function openChangePasswordModal() {
  new bootstrap.Modal(document.getElementById("changePasswordModal")).show();
}

function deleteAccount() {
  new bootstrap.Modal(document.getElementById("deleteAccountModal")).show();
}

function submitEditInfo() {
  const username = document.getElementById("editUsername").value.trim();
  const email = document.getElementById("editEmail").value.trim();

  if (!username || !email) {
    alert("Vui lòng nhập đầy đủ thông tin.");
    return;
  }

  fetch("/update_user_info", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ username, email })
  })
    .then(res => res.json())
    .then(data => {
      if (data.success) {
        alert(data.message);
        location.reload(); // Tải lại trang để hiển thị thông tin mới
      } else {
        alert(data.message);
      }
    })
    .catch(err => {
      console.error("Lỗi khi gửi yêu cầu cập nhật:", err);
      alert("Lỗi server khi cập nhật thông tin.");
    });
}
function submitChangePassword() {
  const current = document.getElementById("currentPassword").value.trim();
  const newPass = document.getElementById("newPassword").value.trim();
  const confirm = document.getElementById("confirmPassword").value.trim();

  if (!current || !newPass || !confirm) {
    alert("Vui lòng điền đầy đủ thông tin.");
    return;
  }

  fetch("/change_password", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      current_password: current,
      new_password: newPass,
      confirm_password: confirm
    })
  })
    .then(res => res.json())
    .then(data => {
      if (data.success) {
        alert(data.message);
        document.getElementById("changePasswordModal").querySelector("form")?.reset();
        bootstrap.Modal.getInstance(document.getElementById("changePasswordModal")).hide();
      } else {
        alert(data.message);
      }
    })
    .catch(err => {
      console.error("Lỗi:", err);
      alert("Lỗi server khi đổi mật khẩu.");
    });
}

function confirmDeleteAccount() {
  // Hiển thị loading
  const deleteBtn = document.querySelector('#deleteAccountModal .btn-danger');
  const originalText = deleteBtn.textContent;
  deleteBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang xóa...';
  deleteBtn.disabled = true;

  fetch("/delete_account", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm: true })
  })
  .then(res => res.json())
  .then(data => {
    // Đóng modal xác nhận xóa
    const deleteModal = bootstrap.Modal.getInstance(document.getElementById('deleteAccountModal'));
    deleteModal.hide();

    if (data.success) {
      // Hiển thị modal success (đã có trong HTML)
      const successModal = new bootstrap.Modal(document.getElementById('deleteAccountSuccessModal'));
      successModal.show();

      // Chuyển hướng sau 2 giây
      setTimeout(() => {
        window.location.href = "/";
      }, 2000);
    } else {
      // Hiển thị thông báo lỗi đơn giản
      const errorModal = document.getElementById('errorModal') || createErrorModal();
      const modal = new bootstrap.Modal(errorModal);
      modal.show();

      deleteBtn.textContent = originalText;
      deleteBtn.disabled = false;
    }
  })
  .catch(err => {
    console.error("Lỗi khi xoá tài khoản:", err);

    const errorModal = document.getElementById('errorModal') || createErrorModal();
    const modal = new bootstrap.Modal(errorModal);
    modal.show();

    deleteBtn.textContent = originalText;
    deleteBtn.disabled = false;
  });
}

function createErrorModal() {
  const modalHtml = `
    <div class="modal fade" id="errorModal" tabindex="-1">
      <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content bg-dark text-danger border border-danger">
          <div class="modal-body p-5 text-center">
            <i class="bi bi-x-circle-fill fs-1 mb-3"></i>
            <h5 class="mb-3">Error</h5>
            <p class="text-white">An error occurred. Please try again.</p>
            <button class="btn btn-outline-light rounded-pill" data-bs-dismiss="modal">Close</button>
          </div>
        </div>
      </div>
    </div>
  `;

  document.body.insertAdjacentHTML('beforeend', modalHtml);
  return document.getElementById('errorModal');
}


document.addEventListener("DOMContentLoaded", () => {
  const backToTopBtn = document.getElementById("backToTopBtn");

  // Hiện/ẩn nút khi cuộn
  window.addEventListener("scroll", () => {
    if (window.scrollY > 500) {
      backToTopBtn.style.display = "block";
    } else {
      backToTopBtn.style.display = "none";
    }
  });

  // Cuộn mượt lên đầu trang khi bấm nút
  backToTopBtn.addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
});














