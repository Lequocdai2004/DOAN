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

      // ✅ Cập nhật lại phần đánh giá
      await loadReviews();

      // ✅ Gọi API gợi ý phim và render bằng hàm chung
      const recRes = await fetch("/recommend");
      const recData = await recRes.json();

      if (recData.success && recData.movies && recData.movies.length > 0) {
        renderRecommendations(recData.movies);
      } else {
        const recContainer = document.getElementById("recommendationContainer");
        const recSection = document.getElementById("recommendationSection");
        recSection.style.display = "none";
        recContainer.innerHTML = "";
      }
    }
  } catch (err) {
    alertBox.classList.remove("d-none", "alert-success");
    alertBox.classList.add("alert-danger");
    alertBox.textContent = "❌ Lỗi khi gửi đánh giá. Hãy thử lại sau!";
  } finally {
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

      setTimeout(() => {
        checkAndShowRecommendations('rating');
      }, 1000);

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
      }, { once: true });

      // ✅ Gọi API gợi ý phim với force reload
      await loadRecommendations(true, true); // 🔥 THAY ĐỔI: scrollIntoView = true, forceReload = true

    }

  } catch (err) {
    alertBox.classList.remove("d-none", "alert-success");
    alertBox.classList.add("alert-danger");
    alertBox.textContent = "❌ Error submitting rating.";
  }
});

// 🔥 HÀM KIỂM TRA VÀ HIỂN THỊ GỢI Ý NGAY LẬP TỨC
async function checkAndShowRecommendations(action = 'check') {
  try {
    console.log(`🔍 Đang kiểm tra điều kiện gợi ý (action: ${action})...`);

    // 🔥 THÊM: Kiểm tra xem user đã đăng nhập chưa
    if (!document.body.classList.contains('user-logged-in') &&
        sessionStorage.getItem('userLoggedIn') !== 'true') {
      console.log("👤 User chưa đăng nhập, bỏ qua kiểm tra gợi ý");
      return false;
    }

    const response = await fetch('/api/check_and_show_recommendations', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify({ action: action })
    });

    // 🔥 THÊM: Kiểm tra response status
    if (!response.ok) {
      console.error(`❌ HTTP Error: ${response.status} ${response.statusText}`);

      // Thử load bằng GET endpoint nếu POST bị lỗi
      console.log("🔄 Thử sử dụng /api/quick_recommend thay thế...");
      await loadRecommendations();
      return false;
    }

    // 🔥 THÊM: Kiểm tra content-type
    const contentType = response.headers.get('content-type');
    if (!contentType || !contentType.includes('application/json')) {
      const text = await response.text();
      console.error("❌ Response không phải JSON:", text.substring(0, 200));
      return false;
    }

    const data = await response.json();
    console.log('📊 Kết quả kiểm tra:', data);

    if (data.success && data.show_recommendations && data.movies && data.movies.length > 0) {
      // Hiển thị gợi ý ngay lập tức
      const recSection = document.getElementById("recommendationSection");
      const recContainer = document.getElementById("recommendationContainer");
      const recTitle = document.getElementById("recommendationTitle");

      if (recSection && recContainer) {
        // Hiển thị section
        recSection.style.display = "block";

        // Render recommendations
        if (typeof renderRecommendations === 'function') {
          renderRecommendations(data.movies, true);
        } else {
          // Fallback nếu không có hàm renderRecommendations
          recContainer.innerHTML = '';
          data.movies.forEach(movie => {
            const card = document.createElement('div');
            card.className = 'movie-card';
            card.innerHTML = `
              <img src="${movie.poster || 'https://via.placeholder.com/200x280?text=No+Image'}"
                   alt="${movie.title}" loading="lazy">
            `;
            card.addEventListener('click', () => {
              if (typeof openMovieModal === 'function') {
                openMovieModal(movie.movieId, true);
              }
            });
            recContainer.appendChild(card);
          });
        }

        // Cập nhật tiêu đề
        if (recTitle && data.condition_met) {
          recTitle.textContent = `🎬 Gợi ý cho bạn (${data.condition_met})`;
        }

        // Lưu vào localStorage
        localStorage.setItem("recommendations", JSON.stringify(data.movies));
        localStorage.setItem("showRecommendations", "true");

        console.log(`✅ Đã hiển thị ${data.movies.length} gợi ý - ${data.condition_met}`);
      }
      return true;
    } else {
      // Ẩn section nếu không có gợi ý
      const recSection = document.getElementById("recommendationSection");
      const recContainer = document.getElementById("recommendationContainer");

      if (recSection) recSection.style.display = "none";
      if (recContainer) recContainer.innerHTML = "";

      localStorage.setItem("showRecommendations", "false");

      // Hiển thị console log nếu có message
      if (data.message) {
        console.log("ℹ️ " + data.message);
      }

      return false;
    }
  } catch (err) {
    console.error("❌ Lỗi kiểm tra gợi ý:", err);

    // Fallback: Thử load bằng GET endpoint
    console.log("🔄 Đang thử fallback với /api/quick_recommend...");
    await loadRecommendations();
    return false;
  }
}
// === LOAD GỢI Ý TỪ SERVER ===
async function loadRecommendations(scrollIntoView = false, forceReload = false) {
  try {
    console.log('🔄 Đang tải gợi ý từ server...');
    const url = '/api/quick_recommend';
    const recRes = await fetch(url);
    const recData = await recRes.json();

    const recContainer = document.getElementById("recommendationContainer");
    const recSection = document.getElementById("recommendationSection");
    const recTitle = document.getElementById("recommendationTitle");

    console.log('📊 Dữ liệu gợi ý:', recData);

    if (recData.success && recData.show_recommendations && recData.movies && recData.movies.length > 0) {
      // ✅ Hiển thị gợi ý
      renderRecommendations(recData.movies, scrollIntoView);
      recSection.style.display = "block";

      if (recTitle && recData.condition_met) {
        recTitle.textContent = `🎬 Gợi ý cho bạn (${recData.condition_met})`;
      }

      localStorage.setItem("recommendations", JSON.stringify(recData.movies));
      localStorage.setItem("showRecommendations", "true");

      console.log(`✅ Đã tải ${recData.movies.length} gợi ý - ${recData.condition_met}`);

    } else {
      // ❌ Ẩn gợi ý
      recSection.style.display = "none";
      recContainer.innerHTML = "";
      localStorage.setItem("showRecommendations", "false");

    }
  } catch (err) {
    console.error("❌ Không thể load gợi ý:", err);
    showNotification("Không thể tải gợi ý", 'error');
  }
}
function renderRecommendations(movies, scrollIntoView = false) {
  const recContainer = document.getElementById("recommendationContainer");
  const recSection = document.getElementById("recommendationSection");
  if (!recContainer || !recSection) return;

  if (movies && movies.length > 0) {
    recContainer.innerHTML = "";

    // 🔥 THÊM: Hiển thị số lượng gợi ý
    const titleElement = recSection.querySelector('h3');
    if (titleElement) {
      titleElement.innerHTML = `Recommended For You <small class="text-muted">(${movies.length} movies)</small>`;
    }

    movies.forEach((movie, index) => {
      const poster = movie.poster || "https://via.placeholder.com/200x280?text=No+Image";

      const card = document.createElement("div");
      card.className = "movie-card";
      card.innerHTML = `
        <img src="${poster}" alt="${movie.title}" loading="lazy">
        ${movie.inferred_rating ? `<div class="movie-badge">AI Rating: ${movie.inferred_rating}</div>` : ''}
      `;

      card.addEventListener("click", () => {
        if (movie.movieId) {
          openMovieModal(movie.movieId, true);
          // 🔥 THÊM: Ghi nhận thời gian xem để refresh gợi ý
          localStorage.setItem('lastWatchTime', Date.now().toString());

        } else {
          console.warn("⚠️ Không có movieId cho phim này");
        }
      });

      recContainer.appendChild(card);
    });

    recSection.style.display = "block";
    document.getElementById("recFadeRight")?.classList.remove("d-none");
    if (typeof updateRecScrollButtons === "function") updateRecScrollButtons();

    if (scrollIntoView) {
      setTimeout(() => {
        recSection.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 300);
    }
  } else {
    recSection.style.display = "none";
    recContainer.innerHTML = "";
  }
}

document.addEventListener("DOMContentLoaded", function() {
  // Nếu user đã đăng nhập
  if (document.body.classList.contains('user-logged-in') ||
      sessionStorage.getItem('userLoggedIn') === 'true') {

    console.log("👤 User đã đăng nhập - kiểm tra gợi ý...");

    // Kiểm tra gợi ý ngay lập tức
    setTimeout(() => {
      checkAndShowRecommendations('check');
    }, 1000);

    // 🔥 THÊM: Kiểm tra định kỳ mỗi 10 giây để đảm bảo gợi ý luôn được cập nhật
    setInterval(() => {
      checkAndShowRecommendations('check');
    }, 10000); // 10 giây

    // 🔥 THÊM: Theo dõi sự kiện click phim để kiểm tra lại gợi ý
    document.addEventListener('click', function(e) {
      if (e.target.closest('.movie-card')) {
        console.log("🎬 Click phim, kiểm tra lại gợi ý sau 2 giây...");
        setTimeout(() => {
          checkAndShowRecommendations('check');
        }, 2000);
      }
    });
  }
});



// 🔥 THÊM: Tự động load recommendations khi có watch session kết thúc
function setupWatchSessionListener() {
  // Giả sử bạn gọi hàm này khi kết thúc watch session
  window.addEventListener('watchSessionEnded', function() {
    console.log("🔄 Watch session ended - refreshing recommendations");
    setTimeout(() => {
      loadRecommendations(true, true);
    }, 1000);
  });
}

// Gọi khi trang load
document.addEventListener("DOMContentLoaded", function() {
  initializeRecommendations();
  setupWatchSessionListener();
});

// 🔥 MỚI: Hàm tự động load gợi ý sau khi xem phim
async function refreshRecommendationsAfterWatch() {
  console.log("🔄 Đang làm mới gợi ý sau khi xem phim...");

  // Đợi một chút để server có thời gian cập nhật watch history
  setTimeout(async () => {
    await loadRecommendations(false, true); // force reload
  }, 2000);
}

// 🔥 MỚI: Hàm kiểm tra và load gợi ý khi trang load
function initializeRecommendations() {
  // Chỉ load nếu user đã đăng nhập
  if (document.body.classList.contains('user-logged-in') ||
      sessionStorage.getItem('userLoggedIn') === 'true') {

    // Kiểm tra xem có nên load gợi ý không (tránh load quá nhiều)
    const lastLoad = localStorage.getItem('lastRecLoad');
    const now = Date.now();

    if (!lastLoad || (now - parseInt(lastLoad)) > 300000) { // 5 phút
      loadRecommendations();
      localStorage.setItem('lastRecLoad', now.toString());
    }
  }
}

// Gọi khi trang load
document.addEventListener("DOMContentLoaded", function() {
  initializeRecommendations();
});



// Gọi khi trang load
document.addEventListener("DOMContentLoaded", function() {
  initializeRecommendations();
  setupWatchSessionListener();
});








// === Xử lý login ===
document.addEventListener("DOMContentLoaded", () => {
  const loginForm = document.getElementById("loginForm");
  if (loginForm) {
    loginForm.addEventListener("submit", async function (e) {
      e.preventDefault();

      const username = document.getElementById("username").value.trim();
      const password = document.getElementById("password").value.trim();
      const loginMessage = document.getElementById("loginMessage");

      try {
        const response = await fetch("/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password })
        });

        const result = await response.json();
        console.log(result);

        if (result.success) {
          loginMessage.textContent = result.message;
          loginMessage.classList.remove("text-danger");
          loginMessage.classList.add("text-success");

        // ✅ Gọi loadRecommendations ngay sau khi login
          await loadRecommendations(false);

          // Chuyển hướng sau 1s
          setTimeout(() => {
            window.location.href = result.redirect;
          }, 1000);
        } else {
          loginMessage.textContent = result.message;
          loginMessage.classList.remove("text-success");
          loginMessage.classList.add("text-danger");
        }
      } catch (err) {
        console.error("❌ Lỗi login:", err);
        loginMessage.textContent = "Lỗi server khi đăng nhập!";
        loginMessage.classList.add("text-danger");
      }
    });
  }

  // ✅ Khi load trang chính
  (async () => {
    try {
      const res = await fetch("/check_login");
      const data = await res.json();
      if (data.logged_in) {
        // Nếu có cache thì render ngay lập tức
        const cachedRecs = localStorage.getItem("recommendations");
        if (cachedRecs) {
          renderRecommendations(JSON.parse(cachedRecs), false);
        }
        // Song song gọi API để update mới nhất
        await loadRecommendations(false);
      }
    } catch (err) {
      console.error("❌ Lỗi khi check_login:", err);
    }
  })();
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