document.addEventListener("DOMContentLoaded", function () {
  const selectableItems = document.querySelectorAll('.subform .selectable');
  const searchSection = document.getElementById('searchSection');
  const searchResultsContainer = document.getElementById('searchResultsContainer');
  const searchLoading = document.getElementById('searchLoading');

  function showLoading() {
    searchLoading.classList.remove('d-none');
  }

  function hideLoading() {
    searchLoading.classList.add('d-none');
  }

function handleFetch(url) {
  // 1. Hiện khu vực kết quả nếu đang ẩn
  searchSection.style.display = 'block';

  // 2. Xóa kết quả cũ để tránh nhấp nháy
  searchResultsContainer.innerHTML = '';

  // 3. Ẩn hiệu ứng fade-right & nút cuộn khi loading
  document.getElementById('searchFadeRight')?.classList.add('d-none');
  document.getElementById('searchScrollLeft')?.classList.add('d-none');
  document.getElementById('searchScrollRight')?.classList.add('d-none');

  // 4. Hiện loading
  searchLoading.classList.remove('d-none');

  // 5. Bắt đầu fetch sau khi spinner được render
  requestAnimationFrame(() => {
    fetch(url)
      .then(response => {
        if (!response.ok) throw new Error("Lỗi phản hồi từ server");
        return response.json();
      })
      .then(data => {
        renderSearchResults(data);
      })
      .catch(error => {
        console.error("Lỗi khi lấy dữ liệu phim:", error);
        showError("Không thể tải phim.");
      })
      .finally(() => {
        searchLoading.classList.add('d-none');
      });
  });
}




  selectableItems.forEach(item => {
    item.addEventListener('click', function () {
      const parentForm = this.closest('.subform');

      // Highlight trong cùng nhóm
      parentForm.querySelectorAll('.selectable').forEach(el => el.classList.remove('selected'));
      this.classList.add('selected');

      const value = this.dataset.value;

      if (parentForm.querySelector('#release-input')) {
        document.getElementById('release-input').value = value;
        handleFetch(`/api/movies/by_release?group=${encodeURIComponent(value)}`);
      } else if (parentForm.querySelector('#duration-input')) {
        document.getElementById('duration-input').value = value;
        handleFetch(`/api/movies/by_duration?group=${encodeURIComponent(value)}`);
      } else if (parentForm.querySelector('#studio-input')) {
        document.getElementById('studio-input').value = value;
        handleFetch(`/api/movies/by_studio?group=${encodeURIComponent(value)}`);
      } else if (parentForm.querySelector('#country-input')) {
        document.getElementById('country-input').value = value;
        handleFetch(`/api/movies/by_country?group=${encodeURIComponent(value)}`);
      }
    });
  });

  function renderSearchResults(movies) {
    searchResultsContainer.innerHTML = '';
    searchSection.style.display = 'block';

    if (!movies || movies.length === 0) {
      searchResultsContainer.innerHTML = '<p class="text-light">Không tìm thấy phim nào.</p>';
      return;
    }

    movies.forEach(movie => {
      const card = document.createElement('div');
      card.className = 'movie-card position-relative';
      card.innerHTML = `<img src="${movie.poster_path}" alt="${movie.title}" loading="lazy">`;

      card.addEventListener("click", () => {
        if (movie.movieId) {
          openMovieModal(movie.movieId);
        } else {
          console.warn("❗ Không có movieId để mở modal.");
        }
      });

      searchResultsContainer.appendChild(card);
    });

    updateSearchScrollButtons?.();
  }
});

  function showError(message) {
    searchResultsContainer.innerHTML = `<p class="text-danger">${message}</p>`;
    searchSection.style.display = 'block';
  }

  function updateSearchScrollButtons() {
    const maxScrollLeft = searchResultsContainer.scrollWidth - searchResultsContainer.clientWidth;
    const currentScroll = searchResultsContainer.scrollLeft;

    const scrollLeftBtn = document.getElementById("searchScrollLeft");
    const scrollRightBtn = document.getElementById("searchScrollRight");

    if (scrollLeftBtn && scrollRightBtn) {
      scrollLeftBtn.classList.toggle("d-none", currentScroll <= 10);
      scrollRightBtn.classList.toggle("d-none", currentScroll >= maxScrollLeft - 10);
    }
  }

  searchResultsContainer.addEventListener("scroll", updateSearchScrollButtons);

  document.getElementById("searchScrollLeft")?.addEventListener("click", () => {
    searchResultsContainer.scrollTo({ left: 0, behavior: "smooth" });
  });

  document.getElementById("searchScrollRight")?.addEventListener("click", () => {
      const maxScrollLeft = searchResultsContainer.scrollWidth - searchResultsContainer.clientWidth;
      searchResultsContainer.scrollTo({ left: maxScrollLeft, behavior: "smooth" });
  });


