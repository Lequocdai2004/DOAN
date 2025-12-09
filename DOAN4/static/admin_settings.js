document.addEventListener("DOMContentLoaded", () => {
  const toggles = [
    {
      id: "recommendationToggle",
      getUrl: "/api/recommendation-status",
      postUrl: "/api/recommendation-status",
      label: "gợi ý",
    },
    {
      id: "topRatedToggle",
      getUrl: "/admin/api/get_top_rated_status",
      postUrl: "/admin/api/set_top_rated_status",
      label: "Top Rated",
    },
    {
      id: "recentReviewsToggle",
      getUrl: "/admin/api/get_recent_reviews_status",
      postUrl: "/admin/api/set_recent_reviews_status",
      label: "Recent Reviews",
    },
    {
      id: "ratingFormToggle",
      getUrl: "/api/rating-form-status",
      postUrl: "/api/rating-form-status",
      label: "Rating Form",
    }
  ];

  toggles.forEach(async ({ id, getUrl, postUrl, label }) => {
    const toggle = document.getElementById(id);
    if (!toggle) return;

    try {
      const res = await fetch(getUrl);
      const data = await res.json();
      toggle.checked = data.status === "on";
    } catch (err) {
      console.error(`⚠️ Lỗi khi tải trạng thái ${label}:`, err);
    }

    toggle.addEventListener("change", async () => {
      const newStatus = toggle.checked ? "on" : "off";
      try {
        const res = await fetch(postUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: newStatus }),
        });
        const data = await res.json();

        if (!data.success) {
          alert(`❌ Không thể cập nhật trạng thái ${label}`);
        } else {
          console.log(`✅ Đã cập nhật ${label} → ${newStatus}`);
        }
      } catch (err) {
        console.error(`❌ Lỗi khi cập nhật ${label}:`, err);
      }
    });
  });
});