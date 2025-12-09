function toggleGenres() {
    const extraGenres = document.querySelectorAll(".genre-item");
    const showMoreCol = document.getElementById("showMoreCol");

    // Ẩn nút "Xem tất cả"
    showMoreCol.classList.add("d-none");

    // Hiện các thể loại còn lại
    extraGenres.forEach((el, i) => {
      setTimeout(() => {
        el.classList.remove("d-none");
        void el.offsetWidth; // kích hoạt reflow để CSS transition hoạt động
        el.classList.add("show");
      }, i * 50); // hiệu ứng stagger nhỏ cho mượt
    });
  }

function searchByGenre(element) {
  const genre = element.getAttribute('data-genre');

  // Hiện spinner, ẩn container
  document.getElementById('genreSection').classList.remove('d-none');
  document.getElementById('genreLoading').classList.remove('d-none');
  document.getElementById('genreScrollRight').classList.add('d-none');
  document.getElementById('genreMovieContainer').classList.add('d-none');

  fetch('/search_by_genre', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded'
    },
    body: `genre=${encodeURIComponent(genre)}`
  })
  .then(response => response.json())
  .then(data => {
    displayGenreMovies(data.results, genre);
  })
  .catch(error => {
    console.error('Lỗi tìm kiếm thể loại:', error);
  });
}

function displayGenreMovies(movies, genre) {
  const section = document.getElementById('genreSection');
  const container = document.getElementById('genreMovieContainer');
  const title = document.getElementById('genreTitle');

  const scrollLeftBtn = document.getElementById('genreScrollLeft');
  const scrollRightBtn = document.getElementById('genreScrollRight');
  const spinner = document.getElementById('genreLoading');

  // Ẩn spinner, hiện container
  spinner.classList.add('d-none');
  container.classList.remove('d-none');

  title.textContent = `Genres: ${genre}`;
  container.innerHTML = '';
  section.classList.remove('d-none');
  container.scrollLeft = 0;
  scrollLeftBtn.classList.add('d-none');
  scrollRightBtn.classList.remove('d-none');

  if (movies.length === 0) {
    container.innerHTML = '<p class="text-white">Không tìm thấy phim nào.</p>';
    return;
  }

  movies.forEach(movie => {
    const cardWrapper = document.createElement('div');
    cardWrapper.className = 'genre-card-wrapper';

    const card = document.createElement('div');
    card.className = 'genre-card rounded-4 overflow-hidden shadow-sm';

    card.addEventListener('click', () => {
      if (movie.movieId) {
        openMovieModal(movie.movieId);
      }
    });

    const img = document.createElement('img');
    img.src = movie.poster_path;
    img.alt = movie.title;
    img.className = 'img-fluid rounded-4 genre-img';

    card.appendChild(img);
    cardWrapper.appendChild(card);
    container.appendChild(cardWrapper);
  });

  const fade = document.querySelector("#genreSection .fade-right-genres");
  if (fade) {
    fade.style.height = container.offsetHeight + "px";
    fade.classList.remove("d-none");
  }
}

// Cuộn trái: về đầu → ẩn nút <, hiện nút >
document.getElementById('genreScrollLeft').addEventListener('click', () => {
  const container = document.getElementById('genreMovieContainer');
  const scrollLeftBtn = document.getElementById('genreScrollLeft');
  const scrollRightBtn = document.getElementById('genreScrollRight');

  container.scrollTo({ left: 0, behavior: 'smooth' });

  scrollLeftBtn.classList.add('d-none');
  scrollRightBtn.classList.remove('d-none');
});

// Cuộn phải: đến cuối → ẩn nút >, hiện nút <
document.getElementById('genreScrollRight').addEventListener('click', () => {
  const container = document.getElementById('genreMovieContainer');
  const scrollLeftBtn = document.getElementById('genreScrollLeft');
  const scrollRightBtn = document.getElementById('genreScrollRight');

  const maxScrollLeft = container.scrollWidth - container.clientWidth;
  container.scrollTo({ left: maxScrollLeft, behavior: 'smooth' });

  scrollLeftBtn.classList.remove('d-none');
  scrollRightBtn.classList.add('d-none');
});
