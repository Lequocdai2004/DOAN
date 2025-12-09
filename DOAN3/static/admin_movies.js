function openEditMovieModal(movieId, title, genres, poster, overview = '', release_date = '', runtime = '', companies = '', countries = '', video_url = '') {
  document.getElementById("renameMovieId").value = movieId;
  document.getElementById("newMovieTitle").value = title || '';
  document.getElementById("newMovieGenres").value = genres || '';

  // Nếu dùng input file thì reset
  const posterInput = document.getElementById("newMoviePosterFile");
  if (posterInput) posterInput.value = "";

  document.getElementById("newMovieOverview").value = overview || '';
  document.getElementById("newMovieReleaseDate").value = release_date || '';
  document.getElementById("newMovieRuntime").value = runtime || '';
  document.getElementById("newMovieCompanies").value = companies || '';
  document.getElementById("newMovieCountries").value = countries || '';

  const videoInput = document.getElementById("newMovieVideoFile");
  if (videoInput) videoInput.value = "";

  document.getElementById("renameMovieMsg").textContent = "";

  const modal = new bootstrap.Modal(document.getElementById("renameModal"));
  modal.show();
}

async function renameMovie() {
  const movieId = document.getElementById("renameMovieId").value;
  const newTitle = document.getElementById("newMovieTitle").value.trim();
  const newPoster = document.getElementById("newMoviePoster").value.trim();
  const msg = document.getElementById("renameMovieMsg");

  if (!newTitle) {
    msg.textContent = "⚠️ Vui lòng nhập tên mới!";
    return;
  }

  const res = await fetch("/admin/rename_movie", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ movieId, newTitle, newPoster })
  });

  const result = await res.json();

  if (result.success) {
    location.reload(); // Reload để cập nhật bảng
  } else {
    msg.textContent = result.message || "❌ Có lỗi xảy ra!";
  }
}

async function saveMovieChanges() {
  const formData = new FormData();
  formData.append("movieId", document.getElementById("renameMovieId").value);
  formData.append("title", document.getElementById("newMovieTitle").value.trim());
  formData.append("genres", document.getElementById("newMovieGenres").value.trim());
  formData.append("overview", document.getElementById("newMovieOverview").value.trim());
  formData.append("release_date", document.getElementById("newMovieReleaseDate").value);
  formData.append("runtime", document.getElementById("newMovieRuntime").value);
  formData.append("production_companies", document.getElementById("newMovieCompanies").value.trim());
  formData.append("production_countries", document.getElementById("newMovieCountries").value.trim());

  // Poster file
  const posterFile = document.getElementById("newMoviePosterFile").files[0];
  if (posterFile) {
    formData.append("poster_file", posterFile);
  }

  // Video file
  const videoFile = document.getElementById("newMovieVideoFile").files[0];
  if (videoFile) {
    formData.append("video_file", videoFile);
  }

  const msg = document.getElementById("renameMovieMsg");

  const res = await fetch("/admin/update_movie", {
    method: "POST",
    body: formData
  });

  const result = await res.json();
  if (result.success) {
    msg.textContent = "✅ Cập nhật thành công!";
    msg.classList.remove("text-warning", "text-danger");
    msg.classList.add("text-success");
    setTimeout(() => location.reload(), 1000);
  } else {
    msg.textContent = result.message || "❌ Có lỗi xảy ra!";
    msg.classList.remove("text-success", "text-warning");
    msg.classList.add("text-danger");
  }
}

async function loadMovies() {
      const response = await fetch('/admin/get_movies');
      const movies = await response.json();

      const movieList = document.getElementById("movieList");
      movieList.innerHTML = "";

      movies.forEach(movie => {
      const posterUrl = movie.poster_update?.trim() || movie.poster;

      const row = document.createElement("tr");
      row.innerHTML = `
        <td>${movie.movieId}</td>
        <td>${movie.title}</td>
        <td>${movie.genres}</td>
        <td><img src="${posterUrl}?v=${Date.now()}" alt="poster" width="80"></td>
        <td>
            <button class="btn btn-sm btn-warning"
              onclick="openEditMovieModal(
              ${movie.movieId},
              ${JSON.stringify(movie.title)},
              ${JSON.stringify(movie.genres)},
              ${JSON.stringify(posterUrl)},
              ${JSON.stringify(movie.overview)},
              ${JSON.stringify(movie.release_date)},
              ${JSON.stringify(movie.runtime)},
              ${JSON.stringify(movie.production_companies)},
              ${JSON.stringify(movie.production_countries)},
              ${JSON.stringify(movie.video_url)},
            )">
              ✏️
            </button>
        </td>
      `;
      movieList.appendChild(row);
    });
}
async function updatePosterOnly(movieId, newPoster) {
  try {
    const res = await fetch(`/admin/update_poster`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movieId, poster: newPoster })
    });

    const result = await res.json();
    if (result.success) {
      alert("✅ Đổi poster thành công!");
      loadMovies(); // cập nhật lại danh sách
    } else {
      alert("❌ " + (result.message || "Đổi thất bại!"));
    }
  } catch (err) {
    console.error("Lỗi khi đổi poster:", err);
    alert("🚨 Lỗi máy chủ!");
  }
}
  async function submitNewMovie() {
  const formData = new FormData();
  formData.append("title", document.getElementById("addTitle").value.trim());
  formData.append("genres", document.getElementById("addGenres").value.trim());
  formData.append("overview", document.getElementById("addOverview").value.trim());
  formData.append("release_date", document.getElementById("addReleaseDate").value);
  formData.append("runtime", document.getElementById("addRuntime").value);
  formData.append("production_companies", document.getElementById("addProductionCompanies").value.trim());
  formData.append("production_countries", document.getElementById("addProductionCountries").value.trim());

  // ✅ Lấy file poster
  const posterFile = document.getElementById("addPosterFile").files[0];
  if (posterFile) {
    formData.append("poster_file", posterFile);
  }

  // ✅ Lấy file video
  const videoFile = document.getElementById("addVideoFile").files[0];
  if (videoFile) {
    formData.append("video_file", videoFile);
  }

  const msg = document.getElementById("addMovieMsg");

  const res = await fetch("/admin/add_movie", {
    method: "POST",
    body: formData
  });

  const result = await res.json();

  if (result.success) {
    msg.textContent = "✅ Thêm phim thành công!";
    msg.classList.remove("text-warning", "text-danger");
    msg.classList.add("text-success");
    setTimeout(() => location.reload(), 1000);
  } else {
    msg.textContent = result.message || "❌ Có lỗi xảy ra!";
    msg.classList.remove("text-success", "text-warning");
    msg.classList.add("text-danger");
  }
}

// Tick chọn tất cả
document.getElementById("selectAllMovies")?.addEventListener("change", function () {
  const checkboxes = document.querySelectorAll(".movie-checkbox");
  checkboxes.forEach(cb => cb.checked = this.checked);
});

// Mở modal khi bấm nút xóa 1 phim
function openDeleteMovieModal(movieId) {
  const confirmBtn = document.getElementById("confirmDeleteMovie");
  confirmBtn.dataset.mode = "single";   // chế độ xóa 1
  confirmBtn.dataset.id = movieId;

  const modal = new bootstrap.Modal(document.getElementById("deleteMovieModal"));
  modal.show();
}

// Mở modal khi bấm nút xóa nhiều phim
function openBulkDeleteMoviesModal() {
  const selected = Array.from(document.querySelectorAll(".movie-checkbox:checked")).map(cb => cb.value);
  if (selected.length === 0) {
    alert("⚠️ Vui lòng chọn ít nhất một phim để xoá!");
    return;
  }

  const confirmBtn = document.getElementById("confirmDeleteMovie");
  confirmBtn.dataset.mode = "bulk";     // chế độ xóa nhiều
  confirmBtn.dataset.ids = JSON.stringify(selected);

  const modal = new bootstrap.Modal(document.getElementById("deleteMovieModal"));
  modal.show();
}

// Khi bấm nút "Xoá" trong modal
document.getElementById("confirmDeleteMovie")?.addEventListener("click", async function () {
  const mode = this.dataset.mode;

  if (mode === "single") {
    const movieId = this.dataset.id;
    await fetch("/admin/delete_movie", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movie_id: movieId })
    }).then(res => res.json())
      .then(data => {
        if (data.success) location.reload();
        else alert("❌ " + (data.message || "Xoá thất bại!"));
      });

  } else if (mode === "bulk") {
    const movieIds = JSON.parse(this.dataset.ids || "[]");
    await fetch("/admin/bulk_delete_movies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movie_ids: movieIds })
    }).then(res => res.json())
      .then(data => {
        if (data.success) location.reload();
        else alert("❌ " + (data.message || "Xoá thất bại!"));
      });
  }
});