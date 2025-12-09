//document.addEventListener("DOMContentLoaded", () => {
//  const searchInput = document.querySelector('input[name="search"]');
//  const searchButton = document.getElementById("searchButton");
//  const form = searchInput ? searchInput.closest("form") : null;
//  const userRows = Array.from(document.querySelectorAll("tbody tr"));
//  const noUserMessage = document.getElementById("noUserMessage");
//
//  if (!searchInput || !searchButton || userRows.length === 0 || !noUserMessage) {
//    return;
//  }
//
//  // Hàm chuẩn hóa: bỏ dấu, giữ nguyên hoa/thường
//  function normalizeText(str) {
//    if (!str) return "";
//    return str
//      .normalize("NFD")
//      .replace(/[\u0300-\u036f]/g, "") // bỏ dấu
//      .replace(/\s+/g, " ") // gộp khoảng trắng
//      .trim();
//  }
//
//  function filterUsers(showMessage = false) {
//    const rawKeyword = searchInput.value || "";
//    const keyword = normalizeText(rawKeyword);
//
//    if (!keyword) {
//      userRows.forEach(row => row.style.display = "");
//      noUserMessage.classList.add("d-none");
//      return;
//    }
//
//    let visibleCount = 0;
//
//    userRows.forEach(row => {
//      const usernameEl = row.querySelector(".username") || row.cells[2];
//      const roleEl = row.querySelector(".role") || row.cells[4];
//
//      const username = normalizeText(usernameEl?.textContent || "");
//      const role = normalizeText(roleEl?.textContent || "");
//
//      // So khớp phân biệt hoa/thường và cho phép tìm theo chuỗi con
//      if (username.includes(keyword) || role.includes(keyword)) {
//        row.style.display = "";
//        visibleCount++;
//      } else {
//        row.style.display = "none";
//      }
//    });
//
//    if (showMessage && visibleCount === 0) {
//      noUserMessage.classList.remove("d-none");
//    } else {
//      noUserMessage.classList.add("d-none");
//    }
//  }
//
//  searchInput.addEventListener("input", () => filterUsers(false));
//
//  searchButton.addEventListener("click", (e) => {
//    e.preventDefault();
//    filterUsers(true);
//  });
//
//  searchInput.addEventListener("keydown", (e) => {
//    if (e.key === "Enter") {
//      e.preventDefault();
//      filterUsers(true);
//    }
//  });
//
//  if (form) {
//    form.addEventListener("submit", (e) => {
//      e.preventDefault();
//      filterUsers(true);
//    });
//  }
//});
document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.querySelector('input[name="search"]');
    const tableRows = document.querySelectorAll("tbody tr");

    if (!searchInput) return;

    searchInput.addEventListener("input", () => {
        const keyword = searchInput.value.trim().toLowerCase();
        tableRows.forEach(row => {
            const username = row.querySelector(".username")?.textContent.toLowerCase() || "";
            if (username.includes(keyword)) {
                row.style.display = "";
            } else {
                row.style.display = "none";
            }
        });
    });
});







function openEditForm(userId, currentUsername, currentEmail, currentRole) {
    // Reset modal
    document.getElementById("editUserId").value = userId;
    document.getElementById("newUsername").value = currentUsername;
    document.getElementById("newEmail").value = currentEmail;
    document.getElementById("newRole").value = currentRole;

    document.getElementById("editUsernameRadio").checked = true;

    document.getElementById("usernameField").classList.remove("d-none");
    document.getElementById("emailField").classList.add("d-none");
    document.getElementById("roleField").classList.add("d-none");

    document.getElementById("editResult").innerText = "";

    // Show modal
    const modal = new bootstrap.Modal(document.getElementById("editModal"));
    modal.show();
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('input[name="editType"]').forEach((radio) => {
    radio.addEventListener("change", function () {
      const type = this.value;
      document.getElementById("usernameField").classList.toggle("d-none", type !== "username");
      document.getElementById("emailField").classList.toggle("d-none", type !== "email");
      document.getElementById("roleField").classList.toggle("d-none", type !== "role");
    });
  });
});

function submitEdit() {
  const userId = document.getElementById("editUserId").value;
  const type = document.querySelector('input[name="editType"]:checked').value;
  const result = document.getElementById("editResult");

  let value;
  let url;
  let body;

  if (type === "username") {
    value = document.getElementById("newUsername").value.trim();
    if (!value) return showError("⚠️ Username không được để trống!");
    url = "/admin/rename_user";
    body = { user_id: userId, new_username: value };
  } else if (type === "email") {
    value = document.getElementById("newEmail").value.trim();
    if (!value) return showError("⚠️ Email không được để trống!");
    url = "/admin/update_email";
    body = { user_id: userId, new_email: value };
  } else if (type === "role") {
    value = document.getElementById("newRole").value;
    url = "/admin/update_role";
    body = { user_id: userId, new_role: value };
  }

  fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  })
    .then(res => res.json())
    .then(data => {
      result.innerText = data.message;
      result.className = data.success ? "text-success" : "text-danger";
      if (data.success) setTimeout(() => location.reload(), 800);
    })
    .catch(err => {
      result.innerText = "❌ Có lỗi xảy ra!";
      result.className = "text-danger";
      console.error(err);
    });

  function showError(msg) {
    result.innerText = msg;
    result.className = "text-danger";
  }
}
function toggleLock(userId, lock) {
  fetch("/admin/toggle_lock", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId, lock: lock })
  })
    .then(res => res.json())
    .then(data => {
      if (data.success) {
        location.reload();
      } else {
        alert("❌ Thao tác thất bại: " + (data.message || ""));
      }
    })
    .catch(err => {
      console.error("❌ Lỗi khi gọi toggleLock:", err);
      alert("❌ Lỗi máy chủ!");
    });
}
function getSelectedUsers() {
  return Array.from(document.querySelectorAll(".user-checkbox:checked")).map(cb => cb.value);
}

let bulkActionType = null;  // lưu loại hành động đang chọn

function openBulkConfirm(action) {
  const checkboxes = document.querySelectorAll(".user-checkbox:checked");
  if (checkboxes.length === 0) {
    alert("⚠️ Vui lòng chọn ít nhất 1 user!");
    return;
  }

  bulkActionType = action;
  const title = document.getElementById("bulkConfirmTitle");
  const msg = document.getElementById("bulkConfirmMessage");
  const btn = document.getElementById("bulkConfirmBtn");

  if (action === "delete") {
    title.textContent = "Confirm account deletion";
    msg.textContent = `Are you sure you want to delete  ${checkboxes.length} this account?`;
    btn.className = "btn btn-danger rounded-pill fw-bold";
  } else if (action === "lock") {
    title.textContent = "Confirm account lock";
    msg.textContent = `Are you sure you want to lock  ${checkboxes.length} this account?`;
    btn.className = "btn btn-success rounded-pill fw-bold";
  } else if (action === "unlock") {
    title.textContent = "Confirm account unlock";
    msg.textContent = `Are you sure you want to unlock ${checkboxes.length} this account?`;
    btn.className = "btn btn-secondary rounded-pill fw-bold";
  }

  const modal = new bootstrap.Modal(document.getElementById("bulkConfirmModal"));
  modal.show();
}

// Khi bấm "Xác nhận"
document.getElementById("bulkConfirmBtn").addEventListener("click", () => {
  const selected = [...document.querySelectorAll(".user-checkbox:checked")].map(cb => cb.value);
  if (selected.length === 0 || !bulkActionType) return;

  fetch("/admin/bulk_action_users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: bulkActionType, user_ids: selected })
  })
    .then(res => res.json())
    .then(data => {
      if (data.success) {
        location.reload();
      } else {
        alert("❌ " + (data.message || "Thất bại!"));
      }
    })
    .catch(err => {
      console.error("❌ Lỗi:", err);
      alert("❌ Lỗi máy chủ!");
    });
});

function toggleSelectAll(source) {
  const checkboxes = document.querySelectorAll(".user-checkbox");
  checkboxes.forEach(cb => cb.checked = source.checked);
}

function changeEmail(userId, currentEmail = "") {
  const newEmail = prompt("Nhập email mới:", currentEmail);
  if (!newEmail) return;

  fetch("/admin/update_email", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId, new_email: newEmail })
  })
  .then(res => res.json())
  .then(data => {
    alert(data.message);
    if (data.success) location.reload();
  });
}
let userIdToDelete = null;

function openDeleteUserModal(userId) {
  userIdToDelete = userId;
  const modal = new bootstrap.Modal(document.getElementById("deleteUserConfirmModal"));
  modal.show();
}

document.getElementById("confirmDeleteUserBtn").addEventListener("click", async () => {
  if (!userIdToDelete) return;

  try {
    const res = await fetch("/admin/delete_user", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userIdToDelete })
    });
    const result = await res.json();

    if (result.success) {
      location.reload(); // reload lại danh sách user
    } else {
      alert("❌ " + (result.message || "Delete failed!"));
    }
  } catch (err) {
    console.error("❌ Error deleting user:", err);
    alert("🚨 Server error!");
  }
});