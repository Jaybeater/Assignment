(() => { // Gom mã giao diện vào phạm vi riêng, tránh trùng biến với thư viện khác.
  "use strict";
  document.documentElement.classList.add("js-ready"); // Chỉ rút gọn mô tả khi đã có JS để mở lại.

  // Menu mobile: đóng bằng nền mờ/Escape; quản lý focus và inert cho người dùng bàn phím.
  const sidebar = document.getElementById("sidebar");
  const menuButton = document.querySelector(".mobile-menu");
  const backdrop = document.querySelector(".sidebar-backdrop");
  const mobile = window.matchMedia("(max-width: 980px)");
  const setMenuOpen = (open, restoreFocus = true) => {
    const active = mobile.matches && open; // Sidebar desktop luôn hiển thị và không cần overlay.
    document.body.classList.toggle("nav-open", active);
    menuButton.setAttribute("aria-expanded", String(active));
    menuButton.setAttribute("aria-label", active ? "Đóng menu" : "Mở menu");
    backdrop.hidden = !active;
    sidebar.inert = mobile.matches && !active; // Không Tab vào sidebar đang nằm ngoài màn hình.
    if (active) sidebar.querySelector("a").focus();
    else if (restoreFocus && mobile.matches) menuButton.focus();
  };
  menuButton.addEventListener("click", () => setMenuOpen(!document.body.classList.contains("nav-open")));
  backdrop.addEventListener("click", () => setMenuOpen(false));
  sidebar.querySelectorAll("a").forEach(link => link.addEventListener("click", () => setMenuOpen(false, false)));
  mobile.addEventListener("change", () => setMenuOpen(false, false));
  setMenuOpen(false, false); // Cập nhật trạng thái inert ngay khi trang được nạp.
  document.addEventListener("keydown", event => {
    if (!document.body.classList.contains("nav-open")) return;
    if (event.key === "Escape") setMenuOpen(false);
    if (event.key === "Tab") { // Giữ vòng Tab trong menu đang mở.
      const links = [...sidebar.querySelectorAll("a[href]")];
      const first = links[0], last = links[links.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  });

  // Tìm kiếm tiếng Việt: bỏ dấu, đổi đ thành d và chuẩn hóa chữ thường.
  const normalize = text => text.toLocaleLowerCase("vi").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").trim();
  const search = document.getElementById("order-search");
  if (search) {
    const priority = document.getElementById("priority-filter");
    const status = document.getElementById("status-filter");
    const rows = [...document.querySelectorAll("[data-order-row]")];
    const searchableRows = rows.map(row => ({ row, text: normalize([...row.querySelectorAll("[data-search-text]")].map(cell => cell.textContent).join(" ")) }));
    const filterOrders = () => {
      const query = normalize(search.value); // Tìm trên mã đơn, tên khách và mô tả của từng dòng.
      let count = 0;
      searchableRows.forEach(({ row, text }) => {
        const visible = text.includes(query) && (!priority.value || row.dataset.priority === priority.value) && (!status.value || row.dataset.status === status.value);
        row.hidden = !visible;
        if (visible) count += 1;
      });
      document.getElementById("no-filter-results").hidden = count !== 0;
      document.getElementById("order-result-count").textContent = `Hiển thị ${count} / ${rows.length} đơn hàng`;
    };
    search.addEventListener("input", filterOrders);
    priority.addEventListener("change", filterOrders);
    status.addEventListener("change", filterOrders);
    document.querySelector("[data-reset-filters]").addEventListener("click", () => {
      search.value = ""; priority.value = ""; status.value = ""; // Đặt lại cả ba điều kiện cùng lúc.
      filterOrders(); search.focus();
    });
    document.querySelector("[data-filter-toolbar]").hidden = false;
    filterOrders(); // Khớp số lượng hiển thị với giá trị được trình duyệt khôi phục khi Back.
  }

  document.querySelectorAll("[data-description-toggle]").forEach(button => {
    const description = document.getElementById(button.getAttribute("aria-controls"));
    button.hidden = false;
    button.addEventListener("click", () => {
      const expanded = button.getAttribute("aria-expanded") !== "true";
      description.classList.toggle("is-expanded", expanded);
      button.setAttribute("aria-expanded", String(expanded));
      button.textContent = expanded ? "Thu gọn" : "Đọc thêm";
    });
  });

  // Dialog xóa giữ nguyên form POST cũ; chỉ gọi requestSubmit khi đã xác nhận.
  const dialog = document.getElementById("delete-dialog");
  const deleteForms = document.querySelectorAll("[data-delete-form]");
  let pendingDelete = null;
  if (dialog) {
    deleteForms.forEach(form => form.addEventListener("submit", event => {
      if (form.dataset.confirmed === "true") return; // Cho phép đúng form đã xác nhận đi qua.
      event.preventDefault();
      if (typeof dialog.showModal !== "function") { // Trình duyệt cũ dùng hộp thoại có sẵn.
        if (window.confirm("Xóa đơn hàng và toàn bộ nhật ký email liên quan?")) { form.dataset.confirmed = "true"; form.requestSubmit(); }
        return;
      }
      pendingDelete = form;
      document.getElementById("delete-order-label").textContent = `Đơn #${form.dataset.orderId} · ${form.dataset.customer}`; // textContent không thực thi HTML từ tên khách.
      dialog.showModal();
    }));
    dialog.addEventListener("close", () => { pendingDelete = null; }); // Hủy/Escape không gửi yêu cầu xóa.
    document.getElementById("confirm-delete").addEventListener("click", () => {
      const form = pendingDelete;
      if (!form) return;
      dialog.close();
      form.dataset.confirmed = "true";
      form.requestSubmit();
    });
  }
  window.orderUIReady = true; // Tắt confirm dự phòng trong HTML sau khi đã gắn sự kiện.

  // Sao chép email chỉ đọc văn bản đang hiển thị; không gửi dữ liệu tới dịch vụ khác.
  const toast = document.getElementById("ui-toast");
  let toastTimer;
  const showToast = message => {
    clearTimeout(toastTimer);
    toast.textContent = message; toast.hidden = false;
    toastTimer = setTimeout(() => { toast.hidden = true; }, 3500);
  };
  const copyText = async text => {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return; }
    const field = document.createElement("textarea"); // Dự phòng cho trình duyệt chưa hỗ trợ Clipboard API.
    field.value = text; field.style.position = "fixed"; field.style.opacity = "0";
    document.body.appendChild(field); field.select();
    try { if (!document.execCommand("copy")) throw new Error("copy failed"); }
    finally { field.remove(); }
  };
  document.querySelectorAll("[data-copy-target]").forEach(button => {
    button.hidden = false;
    button.addEventListener("click", async () => {
      try { await copyText(document.getElementById(button.dataset.copyTarget).textContent); showToast("Đã sao chép nội dung email."); }
      catch { showToast("Chưa sao chép được. Bạn có thể chọn văn bản và nhấn Ctrl+C."); }
    });
  });

  // Form vẫn được kiểm tra bởi HTML/Pydantic; JS chỉ đếm ký tự và báo trạng thái đang gửi.
  const description = document.getElementById("product_description");
  const counter = document.getElementById("description-count");
  if (description && counter) {
    const updateCount = () => { counter.textContent = `${description.value.length.toLocaleString("vi-VN")} / 10.000`; };
    description.addEventListener("input", updateCount); counter.hidden = false; updateCount();
  }
  const orderForm = document.querySelector("[data-order-form]");
  if (orderForm) {
    const submitButton = orderForm.querySelector("[data-submit-button]");
    const label = submitButton.querySelector("span");
    const originalLabel = label.textContent;
    orderForm.addEventListener("submit", () => {
      submitButton.disabled = true; submitButton.setAttribute("aria-busy", "true"); label.textContent = "Đang lưu…";
    });
    window.addEventListener("pageshow", () => { // Mở lại nút nếu người dùng quay về trang từ bộ nhớ Back/Forward.
      submitButton.disabled = false; submitButton.removeAttribute("aria-busy"); label.textContent = originalLabel;
    });
    document.querySelector(".form-errors")?.focus(); // Khi server báo lỗi, đưa focus tới phần cần xem lại.
  }
})();
