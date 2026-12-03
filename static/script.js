const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { localStorage.setItem(k, JSON.stringify(v)); },
};

/* ---------- STATE ---------- */
let records = [];                       // gikan na sa server (data.json)
let session = store.get("bc_session", null);   // token gikan sa server
let user = store.get("bc_user", { name: "Guest", email: "", address: "" });
let notifs = store.get("bc_notifs", [
  { text: "Welcome to BarangayConnect!", time: "Just now", unread: true },
]);

function applyAuth() {
  document.body.classList.toggle("logged-in", !!session);
  document.body.classList.toggle("staff-user", !!session && user.role === "staff");
}

/* ---------- API HELPER ---------- */
const API_BASE = "http://127.0.0.1:8000";
async function api(path, method = "GET", body) {
  const res = await fetch(API_BASE + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(session ? { Authorization: "Bearer " + session } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  const data = await res.json().catch(() => ({}));

  if (res.status === 401 && session) {
    // nawala ang login (pananglitan, na-restart ang server)
    session = null;
    store.set("bc_session", null);
    applyAuth();
  }

  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function loadRecords() {
  if (!session) {
    records = [];
    renderRecords();
    return;
  }
  try {
    const data = await api("/api/records");
    records = data.records || [];
  } catch (err) {
    records = [];
    toast("Error", err.message, "error");
  }
  renderRecords();
}

async function deleteRecord(id) {
  if (!confirm("Delete record " + id + "?")) return;
  try {
    await api("/api/records/" + encodeURIComponent(id), "DELETE");
    toast("Deleted", "Record " + id + " was removed.");
    loadRecords();
  } catch (err) {
    toast("Error", err.message, "error");
  }
}

/* ---------- LOGOUT ---------- */
function logout() {
  api("/api/logout", "POST", {}).catch(() => {});
  session = null;
  store.set("bc_session", null);
  records = [];
  user = { name: "Guest", email: "", address: "", role: "guest" };
  applyAuth();
  toast("Logged out", "See you again soon!");
  history.pushState(null, "", "#home");
  showPage("home");
  $("#gateRegister").style.display = "none";
  $("#gateLogin").style.display = "block";
}

/* ---------- PAGES ---------- */
function showPage(name) {
  if (!document.getElementById("page-" + name)) name = "home";
  $$(".page").forEach((p) => p.classList.remove("active"));
  document.getElementById("page-" + name).classList.add("active");
  $$("[data-page]").forEach((a) =>
    a.classList.toggle("active", a.dataset.page === name && !a.classList.contains("btn"))
  );
  if (name === "records") loadRecords();
  if (name === "staff") loadStaffRecords();
  if (name === "profile") renderProfile();
  window.scrollTo({ top: 0, behavior: "smooth" });
  closeSidebar();
}

document.addEventListener("click", (e) => {
  const link = e.target.closest("[data-page]");
  if (!link) return;
  e.preventDefault();
  history.pushState(null, "", "#" + link.dataset.page);
  showPage(link.dataset.page);
});
window.addEventListener("popstate", () => showPage(location.hash.slice(1) || "home"));

/* ---------- SIDEBAR ---------- */
const sidebar = $("#sidebar"), overlay = $("#overlay");
function closeSidebar() { sidebar.classList.remove("open"); overlay.classList.remove("show"); }
$("#menuBtn").addEventListener("click", () => { sidebar.classList.add("open"); overlay.classList.add("show"); });
overlay.addEventListener("click", closeSidebar);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeSidebar(); $("#notifPanel").classList.remove("open"); }
});

/* ---------- NOTIFICATIONS ---------- */
function renderNotifs() {
  $("#notifList").innerHTML =
    notifs.map((n) =>
      `<li class="${n.unread ? "unread" : ""}">
        ${n.text}
        <small>${n.time}</small>
      </li>`
    ).join("") || "<li>No notifications</li>";

  const count = notifs.filter((n) => n.unread).length;
  const badge = $("#notifBadge");
  badge.textContent = count;
  badge.classList.toggle("hidden", count === 0);

  store.set("bc_notifs", notifs);
}

function addNotif(text) {
  notifs.unshift({ text, time: "Just now", unread: true });
  renderNotifs();
  const b = $("#notifBadge");
  b.classList.remove("bump"); void b.offsetWidth; b.classList.add("bump");
}

$("#bellBtn").addEventListener("click", (e) => { e.stopPropagation(); $("#notifPanel").classList.toggle("open"); });
$("#markRead").addEventListener("click", () => { notifs.forEach((n) => (n.unread = false)); renderNotifs(); });
document.addEventListener("click", (e) => { if (!e.target.closest(".notif-wrap")) $("#notifPanel").classList.remove("open"); });

/* ---------- TOAST ---------- */
function toast(title, msg, type = "success") {
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.innerHTML = `
    <span>${type === "success" ? "✅" : "⚠️"}</span>
    <div>
      <b>${title}</b>
      <p>${msg}</p>
    </div>
  `;
  $("#toasts").appendChild(el);
  setTimeout(() => {
    el.classList.add("out");
    setTimeout(() => el.remove(), 350);
  }, 3500);
}

/* ---------- RECORDS TABLE ---------- */
let query = "";

function esc(t) {
  return String(t ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function highlight(t) {
  const safe = esc(t);
  if (!query) return safe;
  const q = esc(query).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return safe.replace(new RegExp(`(${q})`, "gi"), "<mark>$1</mark>");
}

function renderRecords() {
  const q = query.toLowerCase();

  const list = records.filter((r) =>
    !q || Object.values(r).join(" ").toLowerCase().includes(q)
  );

  $("#recordsBody").innerHTML = list.map((r) =>
    `<tr>
      <td>${highlight(r.id)}</td>
      <td>${highlight(r.type)}</td>
      <td>${highlight(r.item)}</td>
      <td>${esc(r.date)}</td>
      <td><span class="pill ${esc(r.status)}">${esc(r.status)}</span></td>
      <td><button type="button" class="btn-edit" data-id="${esc(r.id)}">Edit</button> <button type="button" class="btn-delete" data-id="${esc(r.id)}">Delete</button></td>
    </tr>`
  ).join("");

  $("#emptyMsg").style.display = list.length ? "none" : "block";

  $("#searchNote").textContent = q
    ? `${list.length} result(s) for "${query}"`
    : "";

  $("#stTotal").textContent = records.length;
  $("#stPending").textContent = records.filter((r) => r.status === "Pending").length;
  $("#stApproved").textContent = records.filter((r) => r.status === "Approved").length;
  const appt = $("#stAppt");
  if (appt) appt.textContent = records.filter((r) => r.type === "Appointment").length;
}

async function loadStaffRecords() {
  if (!session || user.role !== "staff") {
    toast("Staff access only", "Please log in using the staff account.", "error");
    history.replaceState(null, "", "#home");
    showPage("home");
    return;
  }
  try {
    const data = await api("/api/records");
    records = data.records || [];
    renderStaffRecords();
  } catch (err) {
    toast("Error", err.message, "error");
  }
}

function renderStaffRecords() {
  const body = $("#staffRecordsBody");
  if (!body) return;
  body.innerHTML = records.map((r) => `
    <tr>
      <td>${esc(r.id)}</td><td>${esc(r.name)}</td><td>${esc(r.type)}</td>
      <td>${esc(r.item)}<br><small>${esc(r.notes || "")}</small></td>
      <td>${esc(r.date)}</td><td><span class="pill ${esc(r.status)}">${esc(r.status)}</span></td>
      <td><div class="staff-actions">
        ${r.status === "Pending" ? `<button class="accept" data-staff-action="Approved" data-id="${esc(r.id)}">Accept</button><button class="reject" data-staff-action="Rejected" data-id="${esc(r.id)}">Reject</button>` : r.status === "Approved" || r.status === "Scheduled" ? `<button class="accept" data-staff-action="Completed" data-id="${esc(r.id)}">Complete</button>` : esc(r.status)}
      </div></td>
    </tr>`).join("");
  $("#staffEmpty").style.display = records.length ? "none" : "block";
  $("#staffTotal").textContent = records.length;
  $("#staffPending").textContent = records.filter(r => r.status === "Pending").length;
  $("#staffApproved").textContent = records.filter(r => r.status === "Approved").length;
  $("#staffAppointments").textContent = records.filter(r => r.type === "Appointment").length;
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-staff-action]");
  if (!button) return;
  const status = button.dataset.staffAction;
  const id = button.dataset.id;
  if (!confirm(`${status} request ${id}?`)) return;
  try {
    await api("/api/records/" + encodeURIComponent(id), "PUT", { status });
    toast("Request updated", `${id} is now ${status}.`);
    await loadStaffRecords();
  } catch (error) {
    toast("Error", error.message, "error");
  }
});

// CRUD update and delete buttons (event delegation)
document.addEventListener("click", (e) => {
  const del = e.target.closest(".btn-delete");
  const edit = e.target.closest(".btn-edit");
  if (del) deleteRecord(del.dataset.id);
  if (edit) editRecord(edit.dataset.id);
});

async function editRecord(id) {
  const record = records.find(r => r.id === id);
  if (!record) return;
  const item = prompt("Update service / appointment details:", record.item);
  if (item === null) return;
  const date = prompt("Update date (YYYY-MM-DD):", record.date);
  if (date === null) return;
  const notes = prompt("Update notes:", record.notes || "");
  if (notes === null) return;
  try {
    await api("/api/records/" + encodeURIComponent(id), "PUT", {
      name: record.name, item, date, status: record.status, notes
    });
    toast("Updated", "Record " + id + " was updated.");
    await loadRecords();
  } catch (error) { toast("Error", error.message, "error"); }
}

let searchTimer;
$("#searchInput").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    query = e.target.value.trim();
    if (!$("#page-records").classList.contains("active")) {
      history.pushState(null, "", "#records");
      showPage("records");
    } else {
      renderRecords();
    }
  }, 250);
});

/* ---------- PROFILE ---------- */
function renderProfile() {
  $("#profName").textContent = user.name;
  $("#profEmail").textContent = user.email;
  $("#profAddr").textContent = user.address;
  const initials = (user.name || "G").split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  $("#profAvatar").textContent = initials;
  $(".topbar .avatar").textContent = initials;
}

/* ---------- FORMS ---------- */
$$(".form").forEach((form) => {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();

    const type = form.dataset.type;
    const data = Object.fromEntries(new FormData(form));

    if (!form.checkValidity()) {
      toast("Missing information", "Please complete all required fields.", "error");
      return;
    }
    if (type === "Register" && data.password !== data.confirm) {
      toast("Passwords don't match", "Please re-type your password.", "error");
      return;
    }
    if (type === "Appointment" && new Date(data.date + "T00:00:00") < new Date(new Date().toDateString())) {
      toast("Invalid date", "Please choose today or a future date.", "error");
      return;
    }
    if ((type === "Appointment" || type === "Service") && (!session || user.role !== "resident")) {
      toast("Resident login required", "Please log in using a resident account to submit a request.", "error");
      return;
    }

    const btn = form.querySelector(".submit");
    btn.classList.add("loading");

    try {
      if (type === "Appointment" || type === "Service") {
        const id = (type === "Service" ? "REQ-" : "APT-") + Date.now().toString().slice(-6);

        await api("/api/records", "POST", {
          id,
          type,                       // "Appointment" o "Service"
          name: user.name,
          item: data.item,
          date: data.date,
          notes: data.notes || "",
        });

        toast(
          type === "Service" ? "Request submitted!" : "Appointment booked!",
          `${data.item} • Reference ${id}`
        );
        addNotif(`${type} ${id} (${data.item}) was received.`);
        form.reset();

      } else if (type === "Login") {
        const res = await api("/api/login", "POST", {
          email: data.email,
          password: data.password,
        });

        session = res.token;
        store.set("bc_session", session);
        user = res.user;
        store.set("bc_user", user);

        applyAuth();
        renderProfile();
        toast("Welcome back!", "You are now logged in as " + user.name.split(" ")[0] + ".");
        form.reset();
        const destination = user.role === "staff" ? "staff" : "home";
        history.pushState(null, "", "#" + destination);
        showPage(destination);

      } else if (type === "Register") {
        await api("/api/register", "POST", {
          name: data.name,
          email: data.email,
          address: data.address,
          password: data.password,
        });

        toast("Account created!", "Please log in to continue.");
        form.reset();
        $("#gateRegister").style.display = "none";
        $("#gateLogin").style.display = "block";
        const t = $("#gateLoginTitle");
        if (t) t.textContent = "Welcome Back!";
      }
    } catch (err) {
      toast("Error", err.message, "error");
    } finally {
      btn.classList.remove("loading");
    }
  });
});

/* ---------- LOGIN / REGISTER SWITCH ---------- */
$("#showRegister").addEventListener("click", () => { $("#gateLogin").style.display = "none"; $("#gateRegister").style.display = "block"; });
$("#showLogin").addEventListener("click", () => { $("#gateRegister").style.display = "none"; $("#gateLogin").style.display = "block"; });
$("#logoutBtn").addEventListener("click", logout);
$("#logoutBtnSide").addEventListener("click", logout);

/* ---------- START ---------- */
applyAuth();
renderNotifs();
renderProfile();
showPage(location.hash.slice(1) || "home");