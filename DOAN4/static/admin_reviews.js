// Mở modal cho 1 review
function openToggleReviewModal(ratingId, action) {
  const confirmBtn = document.getElementById("confirmToggleReview");
  confirmBtn.dataset.mode = "single";
  confirmBtn.dataset.id = ratingId;
  confirmBtn.dataset.action = action;

  document.getElementById("toggleReviewModalTitle").innerText =
    action === "hide" ? "Hide Review" : "Show Review";
  document.getElementById("toggleReviewModalMsg").innerText =
    action === "hide"
      ? "Are you sure you want to hide this review?"
      : "Are you sure you want to show this review?";

  new bootstrap.Modal(document.getElementById("toggleReviewModal")).show();
}

// Mở modal cho nhiều review
function openBulkToggleReviewsModal(action) {
  const selected = Array.from(document.querySelectorAll(".review-checkbox:checked")).map(cb => cb.value);
  if (selected.length === 0) {
    alert("⚠️ Vui lòng chọn ít nhất 1 review!");
    return;
  }

  const confirmBtn = document.getElementById("confirmToggleReview");
  confirmBtn.dataset.mode = "bulk";
  confirmBtn.dataset.ids = JSON.stringify(selected);
  confirmBtn.dataset.action = action;

  document.getElementById("toggleReviewModalTitle").innerText =
    action === "hide" ? "Hide Reviews" : "Show Reviews";
  document.getElementById("toggleReviewModalMsg").innerText =
    `Are you sure you want to ${action} ${selected.length} review(s)?`;

  new bootstrap.Modal(document.getElementById("toggleReviewModal")).show();
}

// Xác nhận từ modal
document.getElementById("confirmToggleReview")?.addEventListener("click", async function () {
  const mode = this.dataset.mode;
  const action = this.dataset.action;

  if (mode === "single") {
    const ratingId = this.dataset.id;
    await fetch("/admin/toggle_review_visibility", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rating_ids: [ratingId], action })
    }).then(res => res.json()).then(data => {
      if (data.success) location.reload();
      else alert("❌ " + (data.message || "Thao tác thất bại!"));
    });
  } else if (mode === "bulk") {
    const ids = JSON.parse(this.dataset.ids || "[]");
    await fetch("/admin/toggle_review_visibility", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rating_ids: ids, action })
    }).then(res => res.json()).then(data => {
      if (data.success) location.reload();
      else alert("❌ " + (data.message || "Thao tác thất bại!"));
    });
  }
});

// Chọn tất cả
function toggleSelectAll(className, source) {
  document.querySelectorAll("." + className).forEach(cb => cb.checked = source.checked);
}