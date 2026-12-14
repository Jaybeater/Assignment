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
  // Gắn nút sao chép cho cả email đã có sẵn và bản nháp vừa tải về.
  const enableEmailCopy = root => {
    root.querySelectorAll("[data-copy-target]").forEach(button => {
      button.hidden = false;
      button.addEventListener("click", async () => {
        try { await copyText(document.getElementById(button.dataset.copyTarget).textContent); showToast("Đã sao chép nội dung email."); }
        catch { showToast("Chưa sao chép được. Bạn có thể chọn văn bản và nhấn Ctrl+C."); }
      });
    });
  };
  enableEmailCopy(document);

  // Mỗi dòng chờ theo dõi đúng một nhật ký. GET chỉ đọc kết quả, không gọi lại Gemini.
  const watchDraft = row => {
    const deadline = Date.now() + 120_000; // Dừng sau khoảng 2 phút nếu tác vụ nền bị gián đoạn.
    const message = row.querySelector("[data-draft-message]");
    const orderLabel = row.querySelector("strong").textContent;
    const stopWaiting = text => {
      row.querySelector(".email-item-icon").hidden = true; // Ngừng hiển thị vòng quay.
      message.textContent = text;
    };
    const checkDraft = async () => {
      if (!row.isConnected) return;
      try {
        const response = await fetch(row.dataset.draftUrl, {
          cache: "no-store", signal: AbortSignal.timeout(10_000), // Giới hạn thời gian chờ từng lần đọc.
        });
        if (response.status === 404) {
          stopWaiting("Nhật ký email không còn tồn tại.");
          return;
        }
        if (response.status === 200) {
          // Chỉ lấy mục email đã được Jinja dựng và escape trên máy chủ.
          const fragment = document.createElement("template");
          fragment.innerHTML = await response.text();
          const item = fragment.content.querySelector("details.email-item");
          if (!item) throw new Error("Không tìm thấy bản nháp.");
          enableEmailCopy(item);
          row.replaceWith(item); // Giữ nguyên bộ lọc, bảng đơn và các email khác đang mở.
          showToast(orderLabel + (item.classList.contains("email-failed") ? " chưa soạn được email." : " đã có bản nháp email."));
          return; // Dừng theo dõi cả khi Gemini trả lỗi đã ghi vào nhật ký.
        }
        if (response.status !== 202) throw new Error("Chưa đọc được nhật ký.");
        message.textContent = "Gemini đang soạn email xác nhận…";
      } catch {
        message.textContent = "Chưa tải được kết quả. Đang thử lại…";
      }
      if (Date.now() >= deadline) {
        stopWaiting("Chưa có kết quả. Bạn có thể chọn “Cập nhật kết quả” để kiểm tra lại.");
        return;
      }
      setTimeout(checkDraft, 3000); // Chờ lần đọc trước kết thúc để không gửi yêu cầu chồng nhau.
    };
    setTimeout(checkDraft, 3000); // Lần đầu kiểm tra sau 3 giây.
  };
  document.querySelectorAll("[data-draft-url]").forEach(watchDraft);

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
