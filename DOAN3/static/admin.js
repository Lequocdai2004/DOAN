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

document.addEventListener("DOMContentLoaded", async () => {
  try {
    const res = await fetch("/get_username", { credentials: "include" });
    const data = await res.json();

    const display = document.getElementById("usernameDisplay");

    if (data.logged_in) {
      display.textContent = data.username;
      display.removeAttribute("href");  // Không cho chuyển trang khi đã đăng nhập
      display.style.cursor = "default"; // Đổi chuột thành bình thường
    } else {
      display.textContent = "Sign In";
      display.setAttribute("href", "/login"); // Chuyển đến trang login
    }
  } catch (err) {
    console.error("Lỗi khi lấy thông tin đăng nhập:", err);
  }
});


 document.addEventListener("DOMContentLoaded", () => {
    const notis = document.querySelectorAll("#notificationList .list-group-item");
    notis.forEach((n, i) => {
      n.style.opacity = 0;
      setTimeout(() => {
        n.style.transition = "opacity 0.5s ease-in-out";
        n.style.opacity = 1;
      }, 100 * i);
    });
  });

 document.addEventListener("DOMContentLoaded", () => {
    const items = document.querySelectorAll("#activityLogList .list-group-item");
    items.forEach((item, i) => {
      item.style.opacity = 0;
      setTimeout(() => {
        item.style.transition = "opacity 0.5s ease-in-out";
        item.style.opacity = 1;
      }, 100 * i);
    });
  });