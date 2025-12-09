function openWatchMovieModalFromDB(videoUrl) {
  const video = document.getElementById("watchMoviePlayer");
  const source = document.getElementById("watchMovieSource");

  source.src = videoUrl;
  video.load();
  video.play();

  const modal = new bootstrap.Modal(document.getElementById("watchMovieModal"));
  modal.show();
}

document.getElementById("watchMovieModal").addEventListener("hidden.bs.modal", () => {
  const video = document.getElementById("watchMoviePlayer");
  if (video) {
    video.pause();
    video.currentTime = 0;
  }
});

