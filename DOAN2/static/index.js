

    document.addEventListener("DOMContentLoaded", function () {
        // Kiểm tra trạng thái đăng nhập
        fetch("/check_login")
            .then(response => response.json())
            .then(data => {
                if (data.logged_in === true) {
                    document.getElementById("login-section").style.display = "none";
                    document.getElementById("ratingForm").style.display = "block";
                    document.getElementById("logout-form").style.display = "block";
                } else {
                    document.getElementById("login-section").style.display = "block";
                    document.getElementById("ratingForm").style.display = "block";
                    document.getElementById("logout-form").style.display = "none";
                }
            })
            .catch(error => console.error("Lỗi khi kiểm tra đăng nhập:", error));

        // Toggle form login khi click nút
        const loginToggle = document.getElementById("login-toggle");
        const loginForm = document.getElementById("loginForm");

        loginToggle.addEventListener("click", function () {
            if (loginForm.classList.contains("hidden")) {
                // Nếu form đang ẩn thì hiện ra
                loginForm.classList.remove("hidden");
            } else {
                // Nếu form đang hiển thị thì thực hiện đăng nhập
                const username = document.getElementById("username").value.trim();
                const password = document.getElementById("password").value.trim();

                if (!username || !password) {
                    alert("⚠️ Vui lòng nhập đầy đủ Username và Password.");
                    return;
                }

                // Gửi thông tin đăng nhập về server
                fetch("/login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ username: username, password: password })
                })
                .then(response => response.json())
                .then(data => {
                    alert(data.message);
                    if (data.success) {
                        document.getElementById("login-section").style.display = "none";
                        document.getElementById("ratingForm").style.display = "block";
                        document.getElementById("logout-form").style.display = "block";
                        location.reload();
                    }
                });
            }
        });
    });


document.addEventListener('DOMContentLoaded', function () {
    document.getElementById('searchForm').addEventListener('submit', function (event) {
        event.preventDefault();
        const movieQuery = document.getElementById('search-input').value;

        const resultDiv = document.getElementById('search-results');


        resultDiv.innerHTML = '<p style="text-align:center; font-weight: bold; color: white;">🔄 Searching movies...</p>';
        resultDiv.style.display = 'block';

        fetch('/search_movies', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: new URLSearchParams({
                'query': movieQuery
            })
        })
        .then(response => response.json())
        .then(data => {
            displaySearchResults(data.results);
        })
        .catch(error => {
            console.error('Error during search:', error);
            resultDiv.innerHTML = '<p style="color: red; text-align:center;">❌ Có lỗi xảy ra khi tìm kiếm phim.</p>';
        });
    });

});

function displaySearchResults(results) {
    const resultDiv = document.getElementById('search-results');
    resultDiv.innerHTML = '';

    if (!results || results.length === 0) {
        resultDiv.innerHTML = '<p style="text-align:center; color:white;">❗Không tìm thấy phim nào.</p>';
        return;
    }

    const moviesToShow = results.slice(0, 10);

    let currentPage = 0;

    function renderPage(page) {
        resultDiv.innerHTML = '';

        const carousel = document.createElement('div');
        carousel.classList.add("search-carousel-container");

        const moviesForPage = moviesToShow.slice(page * 5, page * 5 + 5);

        moviesForPage.forEach(movie => {
            const card = document.createElement('div');
            card.classList.add('search-card');
            card.setAttribute("data-movieid", movie.movieId);

            card.innerHTML = `
                <img src="${movie.poster_path || 'https://via.placeholder.com/180'}"
                     alt="${movie.title}" class="search-poster" data-movieid="${movie.movieId}">
                <h3 class="search-title" data-movieid="${movie.movieId}">${movie.title}</h3>
                <p>${movie.genres || 'No genres'}</p>
            `;

            card.addEventListener("click", function () {
                showMovieDetailsWithRating(movie.movieId);
            });

            card.querySelector(".search-poster").addEventListener("click", function (e) {
                e.stopPropagation();
                showMovieDetailsWithRating(movie.movieId);
            });

            card.querySelector(".search-title").addEventListener("click", function (e) {
                e.stopPropagation();
                showMovieDetailsWithRating(movie.movieId);
            });

            carousel.appendChild(card);
        });

        const prevBtn = document.createElement('button');
        prevBtn.textContent = '<';
        prevBtn.classList.add('search-carousel-btn', 'prev');
        prevBtn.addEventListener('click', () => {
            currentPage = currentPage === 0 ? 1 : 0;
            renderPage(currentPage);
        });

        const nextBtn = document.createElement('button');
        nextBtn.textContent = '>';
        nextBtn.classList.add('search-carousel-btn', 'next');
        nextBtn.addEventListener('click', () => {
            currentPage = currentPage === 0 ? 1 : 0;
            renderPage(currentPage);
        });

        const navDiv = document.createElement('div');
        navDiv.classList.add('search-carousel-nav');
        navDiv.appendChild(prevBtn);
        navDiv.appendChild(nextBtn);

        resultDiv.appendChild(carousel);
        resultDiv.appendChild(navDiv);
    }

    renderPage(currentPage);
}

document.getElementById('genreSelect').addEventListener('change', function () {
    const selectedGenre = this.value;
    const resultDiv = document.getElementById('search-results');

    if (!selectedGenre) {
        resultDiv.innerHTML = '';
        return;
    }

    // 🔄 Hiển thị loading
    resultDiv.innerHTML = '<p style="text-align:center; font-weight: bold; color: white;">🔄 Loading genres: ' + selectedGenre + '...</p>';
    resultDiv.style.display = 'block';

    fetch('/search_by_genre', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: new URLSearchParams({
            'genre': selectedGenre
        })
    })
    .then(response => response.json())
    .then(data => {
        // Chỉ lấy 10 phim đầu tiên
        const limitedResults = data.results.slice(0, 10);
        displaySearchResults(limitedResults);
    })
    .catch(error => {
        console.error('Error during genre search:', error);
        resultDiv.innerHTML = '<p style="color: red; text-align:center;">❌ Có lỗi xảy ra khi tải phim theo thể loại.</p>';
    });
});




document.getElementById("ratingForm").addEventListener("submit", async function (event) {
    event.preventDefault();

    let movie = document.getElementById("movie_title").value.trim();
    let rating = parseFloat(document.getElementById("rating").value);
    let comment = document.getElementById("comment").value.trim();

    if (!movie) {
        alert("❌ Vui lòng nhập tên phim!");
        return;
    }
    if (isNaN(rating) || rating < 0.5 || rating > 5) {
        alert("❌ Điểm đánh giá không hợp lệ! (Chỉ nhận từ 0.5 - 5)");
        return;
    }

    try {
        // ⛔️ Kiểm tra người dùng đã đăng nhập chưa
        let loginStatus = await fetch("/check_login");
        let loginData = await loginStatus.json();

        if (!loginData.logged_in) {
            alert("🔒 Bạn cần đăng nhập để đánh giá phim!");
            return;
        }

        // ✅ Nếu đã login → tiếp tục gửi đánh giá
        let response = await fetch("/rate_movie", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                movie: movie,
                rating: rating,
                comment: comment
            })
        });

        let data = await response.json();
        alert(data.message);

        if (data.success) {
            await loadTopRatedMovies();
            await loadRecommendations();
            setTimeout(() => {
                loadReviews();
            }, 1000);
        }
    } catch (error) {
        console.error("❌ Lỗi khi gửi đánh giá:", error);
        alert("❌ Đã xảy ra lỗi! Vui lòng thử lại.");
    }
});


function loadTopRatedMovies() {
    fetch('/top_rated_movies')
        .then(response => response.json())
        .then(data => displayRecommendations(data, 'topRatedMovies'));
}

function displayRecommendations(movies, containerId) {
    const container = document.getElementById(containerId);
    if (!container) {
        console.error(`❌ Không tìm thấy container: ${containerId}`);
        return;
    }

    container.innerHTML = '';

    if (movies.length === 0) {
        container.innerHTML = '<p>Không tìm thấy phim nào.</p>';
        return;
    }

    movies.forEach(movie => {
        console.log("🔍 Debug phim:", movie);
        const item = document.createElement('div');
        item.className = 'recommendation-items';
        item.innerHTML = `
            <img src="${movie.poster}" alt="${movie.title}" class="movie-poster" data-movieid="${movie.movieId}">
            <p class="movie-title" data-movieid="${movie.movieId}">${movie.title}</p>
            <p>⭐ IMDb: ${movie.rating}</p>
        `;

        item.addEventListener("click", function () {
            showMovieDetailsWithRating(movie.movieId); // ✅ Chỉ truyền movieId, không truyền cả object
        });


        // 🆕 Khi nhấn vào ảnh hoặc tiêu đề phim -> mở popup
        item.querySelector(".movie-poster").addEventListener("click", function () {
            showMovieDetailsWithRating(movie);
        });

        item.querySelector(".movie-title").addEventListener("click", function () {
            showMovieDetailsWithRating(movie);
        });

        container.appendChild(item);
    });
}

// 🆕 Hiển thị popup thông tin phim kèm form đánh giá
async function showMovieDetailsWithRating(movieId) {
    if (!movieId || isNaN(movieId)) {
        console.error("❌ MovieId không hợp lệ:", movieId);
        return;
    }

    console.log(`📌 Đang lấy chi tiết phim cho movieId: ${movieId}`);

    try {
        let response = await fetch(`/movie_details/${movieId}`);
        if (!response.ok) {
            throw new Error(`Server trả về lỗi: ${response.status}`);
        }

        let data = await response.json();
        if (!data || data.error) {
            alert("Không tìm thấy thông tin phim!");
            return;
        }

        // ✅ Lấy modal và các phần tử bên trong
        let modal = document.getElementById("movie-detail-rating-modal");
        let titleElement = document.getElementById("movie-title-rating");
        let genresElement = document.getElementById("movie-genres-rating");
        let descriptionElement = document.getElementById("movie-description-rating");
        let ratingFormContainer = document.getElementById("rating-form-container");

        if (!modal || !titleElement || !genresElement || !descriptionElement || !ratingFormContainer) {
            console.error("❌ Không tìm thấy một hoặc nhiều phần tử trong modal! Kiểm tra ID và cấu trúc HTML.");
            return;
        }

        // ✅ Cập nhật thông tin phim
        titleElement.textContent = data.title;
        genresElement.textContent = data.genres;
        descriptionElement.textContent = data.description;

        // ✅ Cập nhật form đánh giá với class 'rating-form'
        ratingFormContainer.innerHTML = `
            <div class="rating-form">
                <h3>Rating</h3>
                <input type="number" min="0.5" max="5" step="0.5" id="rating-${movieId}" placeholder="0 - 5 ⭐ ">
                <textarea id="comment-${movieId}" placeholder="Comment..."></textarea>
                <button onclick="submitRating('${movieId}', '${data.title}')">⭐ Rating</button>
            </div>
        `;

        // ✅ Đặt poster làm nền modal
        let modalContent = modal.querySelector(".modal-content");
        modalContent.style.backgroundImage = `url(${data.poster})`;

        // ✅ Hiển thị popup
        modal.classList.remove("hidden");
    } catch (error) {
        console.error("❌ Lỗi khi lấy chi tiết phim:", error);
    }
}

function closeMovieDetailWithRating() {
    document.getElementById("movie-detail-rating-modal").classList.add("hidden");
}

document.getElementById("movie-detail-rating-modal").addEventListener("click", function (event) {
    if (event.target === this) {
        closeMovieDetailWithRating();
    }
});

function toggleRatingForm(movieId) {
    let form = document.getElementById(`rating-form-${movieId}`);
    form.style.display = (form.style.display === "none" || form.style.display === "") ? "block" : "none";
}

async function submitRating(movieId, title) {
    let rating = parseFloat(document.getElementById(`rating-${movieId}`).value);
    let comment = document.getElementById(`comment-${movieId}`).value.trim();

    if (isNaN(rating) || rating < 0.5 || rating > 5) {
        alert("❌ Điểm đánh giá không hợp lệ! (Chỉ nhận từ 0.5 - 5)");
        return;
    }

    try {
        let response = await fetch("/rate_movie", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                movie: title,
                rating: rating,
                comment: comment
            })
        });

        let data = await response.json();
        alert(data.message);

        if (data.success) {
            console.log("✅ Đánh giá thành công, tải lại danh sách phim...");

            loadRecommendations();

            loadTopRatedMovies();

            loadReviews();

            closeMovieDetailWithRating();
        }
    } catch (error) {
        console.error("❌ Lỗi khi gửi đánh giá:", error);
        alert("❌ Đã xảy ra lỗi! Vui lòng thử lại.");
    }
}

let currentIndex = 0;
const moviesPerPage = 5;

function setupCarousel() {
    let container = document.querySelector(".carousel-inner");
    let movies = Array.from(document.querySelectorAll(".recommendation-items"));

    if (movies.length <= moviesPerPage) return;

    let clones = movies.slice(0, moviesPerPage).map(movie => movie.cloneNode(true));
    clones.forEach(clone => container.appendChild(clone));
}

function moveCarousel(direction) {
    let container = document.querySelector(".carousel-inner");
    let totalMovies = document.querySelectorAll(".recommendation-items").length;
    let totalGroups = Math.ceil(totalMovies / moviesPerPage);

    currentIndex += direction;

    if (currentIndex >= totalGroups) {
        currentIndex = 0;
    }

    container.style.transition = "transform 0.5s ease-in-out";
    container.style.transform = `translateX(-${currentIndex * 100}%)`;
}

setupCarousel();

document.addEventListener("DOMContentLoaded", loadTopRatedMovies);

function loadReviews() {
    fetch("/get_reviews")
    .then(response => response.json())
    .then(data => {
        let reviewsContainer = document.getElementById("reviewsContainer");


        if (!reviewsContainer) return; // Kiểm tra nếu không có phần tử này trên trang

        reviewsContainer.innerHTML = ""; // Xóa danh sách cũ

        if (!data.success || data.reviews.length === 0) {
            reviewsContainer.innerHTML = "";
            return;
        }

        data.reviews.forEach(review => {
            let reviewItem = document.createElement("div");
            reviewItem.classList.add("review-item");
            reviewItem.setAttribute("data-movie-id", review.movieId);

            reviewItem.innerHTML = `
                <img src="${review.poster}" alt="Poster của ${review.title}" class="poster">
                <div class="review-info">
                    <h3>${review.title}</h3>
                    <p>⭐ Reviewed: ${review.rating} </br> 📝 Commented: ${review.comment || "No comments!"}</p>
                </div>
            `;

            reviewItem.addEventListener("click", function() {
                let movieId = this.getAttribute("data-movie-id");
                showMovieDetails(movieId);
            });

            reviewsContainer.appendChild(reviewItem);
        });
    })
    .catch(error => console.error("❌ Lỗi khi tải đánh giá:", error));
}

document.addEventListener("DOMContentLoaded", loadReviews);

function loadRecommendations() {
    let recommendContainer = document.getElementById("recommendations");

    recommendContainer.innerHTML = "<p style='text-align: center; font-weight: bold; color: white;'>🔄 Loading suggestions...</p>";
    recommendContainer.style.display = "block";

    fetch("/recommend")
        .then(response => response.json())
        .then(data => {
            console.log("🎬 Gợi ý phim:", data);


            recommendContainer.innerHTML = "<h2>📌 Suggestions for you:</h2>";

            if (!data.success) {
                recommendContainer.innerHTML += `<p>${data.message}</p>`;
                return;
            }

            if (data.movies.length === 0) {
                recommendContainer.innerHTML += "<p>Không có gợi ý nào!</p>";
                return;
            }

            let movieList = document.createElement("div");
            movieList.classList.add("movie-container");

            data.movies.forEach(movie => {
                let movieCard = document.createElement("div");
                movieCard.classList.add("movie-card");

                movieCard.innerHTML = `
                    <img src="${movie.details.poster || 'https://via.placeholder.com/180'}"
                         alt="${movie.title}" class="movie-poster" data-tmdbid="${movie.tmdbId}">
                    <h3 data-tmdbid="${movie.tmdbId}">${movie.title}</h3>
                    <p>⭐ Dự đoán rating: ${movie.predicted_rating.toFixed(2)}</p>
                `;

                movieCard.querySelector(".movie-poster").addEventListener("click", function () {
                    showMovieDetailsByTmdb(this.dataset.tmdbid);
                });
                movieCard.querySelector("h3").addEventListener("click", function () {
                    showMovieDetailsByTmdb(this.dataset.tmdbid);
                });

                movieList.appendChild(movieCard);
            });

            recommendContainer.appendChild(movieList);
        })
        .catch(error => {
            console.error("❌ Lỗi khi tải gợi ý phim:", error);
            recommendContainer.innerHTML = "<p style='color: red; text-align: center;'>⚠️ Lỗi khi tải dữ liệu!</p>";
        });
}

document.addEventListener("DOMContentLoaded", function () {
    const logoutForm = document.getElementById("logout-form");

    if (logoutForm) {
        logoutForm.addEventListener("submit", function (event) {
            event.preventDefault();

            const confirmLogout = confirm("Bạn có chắc chắn muốn đăng xuất không?");

            if (confirmLogout) {
                fetch("/logout", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" }
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        window.location.href = "/";
                    } else {
                        alert("Đăng xuất thất bại, thử lại!");
                    }
                })
                .catch(error => console.error("❌ Lỗi đăng xuất:", error));
            }
        });
    }
});

function showMovieDetails(movieId) {
    console.log(`📌 Đã nhấn vào phim, movieId = ${movieId}`);

    if (!movieId || movieId === "undefined") {
        console.error("❌ Không tìm thấy movieId!");
        return;
    }

    fetch(`/movie_details/${movieId}`)
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                alert("Không tìm thấy thông tin phim!");
                return;
            }

            document.getElementById("movie-title").textContent = data.title;
            document.getElementById("movie-genres").textContent = data.genres;
            document.getElementById("movie-description").textContent = data.description;

            // ✅ Đặt poster làm background cho `.modal-content`
            const modalContent = document.querySelector(".modal-content");
            modalContent.style.backgroundImage = `url(${data.poster})`;

            document.getElementById("movie-detail-modal").classList.remove("hidden");

        })
        .catch(error => console.error("❌ Lỗi khi lấy chi tiết phim:", error));
}


function showMovieDetailsByTmdb(tmdbId) {
    console.log(`📌 Đã nhấn vào phim, tmdbId = ${tmdbId}`);

    if (!tmdbId || tmdbId === "undefined") {
        console.error("❌ Không tìm thấy tmdbId!");
        return;
    }

    fetch(`/movie_details_by_tmdb/${tmdbId}`)
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                alert("Không tìm thấy thông tin phim!");
                return;
            }

            document.getElementById("movie-title").textContent = data.title;
            document.getElementById("movie-genres").textContent = data.genres;
            document.getElementById("movie-description").textContent = data.description;

            // ✅ Đặt poster làm background cho `.modal-content`
            const modalContent = document.querySelector(".modal-content");
            modalContent.style.backgroundImage = `url(${data.poster})`;

            document.getElementById("movie-detail-modal").classList.remove("hidden");
        })
        .catch(error => console.error("❌ Lỗi khi lấy chi tiết phim:", error));
}

// Đóng modal
function closeMovieDetail() {
    document.getElementById("movie-detail-modal").classList.add("hidden");
}

// Đóng modal khi nhấn ra ngoài
document.getElementById("movie-detail-modal").addEventListener("click", function (e) {
    if (e.target.classList.contains("modal")) {
        closeMovieDetail();
    }
});









