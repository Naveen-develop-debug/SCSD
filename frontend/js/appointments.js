const API_BASE = "http://127.0.0.1:8000";
const CHANGE_WINDOW_MS = 24 * 60 * 60 * 1000;

let currentUser = null;
try {
    currentUser = JSON.parse(localStorage.getItem("user"));
} catch (_) {
    currentUser = null;
}
const userId = currentUser ? (currentUser.id ?? currentUser.user_id) : null;

if (!userId) {
    window.location.replace("index.html");
}

let state = { upcoming: [], past: [], openAction: null, timer: null };

function showBanner(text, isError = false) {
    const el = document.getElementById("statusMessage");
    el.textContent = text;
    el.className = isError
        ? "mb-6 px-4 py-3 rounded-xl text-sm font-semibold bg-red-100 text-red-700"
        : "mb-6 px-4 py-3 rounded-xl text-sm font-semibold bg-green-100 text-green-700";
    if (state.timer) clearTimeout(state.timer);
    state.timer = setTimeout(() => { el.className = "hidden"; }, 4500);
}

function escapeHTML(val) {
    return String(val ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
}

async function api(path, options = {}) {
    const res = await fetch(API_BASE + path, {
        headers: { "Content-Type": "application/json" },
        ...options
    });
    let data = null;
    try { data = await res.json(); } catch (_) { data = null; }
    if (!res.ok) {
        throw new Error(data?.detail || `Request failed (${res.status})`);
    }
    return data;
}

function toSlotDate(b) {
    const d = String(b.booking_date).slice(0, 10);
    const t = String(b.time_slot || "00:00:00").slice(0, 8);
    return new Date(`${d}T${t}`);
}

function canModify(b) {
    if (typeof b.can_modify === "boolean") return b.can_modify;
    const status = String(b.status || "").toUpperCase();
    if (status === "CANCELLED" || status === "COMPLETED") return false;
    return (toSlotDate(b).getTime() - Date.now()) >= CHANGE_WINDOW_MS;
}

function formatSlot(b) {
    return toSlotDate(b).toLocaleString([], {
        weekday: "short", year: "numeric", month: "short",
        day: "numeric", hour: "numeric", minute: "2-digit"
    });
}

function formatTime(slotStr) {
    const [h, m] = String(slotStr).split(":").map(Number);
    return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}

function toInputDate(date) {
    const p = n => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}`;
}

function badgeHTML(status, isUpcoming) {
    const s = String(status || "PENDING").toUpperCase();
    const map = {
        CONFIRMED: ["Confirmed", "bg-blue-100 text-blue-700"],
        CANCELLED: ["Cancelled", "bg-red-100 text-red-700"],
        COMPLETED: ["Completed", "bg-green-100 text-green-700"]
    };
    const [label, cls] = map[s] || (isUpcoming ? ["Pending", "bg-amber-100 text-amber-700"] : ["Past", "bg-slate-100 text-slate-600"]);
    return `<span class="text-xs font-semibold px-3 py-1 rounded-full ${cls}">${label}</span>`;
}

function actionPanelHTML(b) {
    const id = b.booking_id ?? b.id;
    const act = state.openAction;
    if (!act || act.id !== id) return "";

    if (act.type === "reschedule") {
        const today = new Date();
        const max = new Date();
        max.setDate(today.getDate() + 60);

        const slots = (act.slots || []).map(slot => {
            const selected = slot.time === act.selectedTime;
            const cls = !slot.available
                ? "bg-slate-100 text-slate-400 line-through"
                : selected ? "bg-blue-600 text-white" : "bg-blue-50 text-blue-700 hover:bg-blue-100";
            return `<button type="button" ${slot.available ? "" : "disabled"}
                onclick="selectSlot('${escapeHTML(slot.time)}')"
                class="text-xs font-semibold py-2 px-2 rounded-lg ${cls}">${formatTime(slot.time)}</button>`;
        }).join("");

        return `
            <div class="mt-4 pt-4 border-t border-slate-100">
                <label class="block text-sm font-medium text-slate-700 mb-2">New date</label>
                <input type="date" class="input-field mb-3"
                       min="${toInputDate(today)}" max="${toInputDate(max)}"
                       value="${escapeHTML(act.date)}"
                       onchange="changeRescheduleDate(${id}, this.value)">
                <div class="grid grid-cols-3 gap-2">${slots || '<span class="col-span-3 text-xs text-slate-400">Loading slots...</span>'}</div>
                <div class="flex gap-3 mt-4">
                    <button type="button" onclick="submitReschedule(${id})" ${act.selectedTime ? "" : "disabled"}
                            class="blue-button text-white flex-1 py-2 rounded-lg font-semibold">Save new slot</button>
                    <button type="button" onclick="closeAction()"
                            class="flex-1 bg-slate-100 text-slate-700 py-2 rounded-lg font-semibold hover:bg-slate-200">Close</button>
                </div>
            </div>`;
    }

    return `
        <div class="mt-4 pt-4 border-t border-slate-100">
            <p class="text-sm font-medium text-slate-700">Cancel this appointment? This cannot be undone.</p>
            <div class="flex gap-3 mt-3">
                <button type="button" onclick="submitCancel(${id})"
                        class="flex-1 bg-red-600 text-white py-2 rounded-lg font-semibold hover:bg-red-700">Confirm cancel</button>
                <button type="button" onclick="closeAction()"
                        class="flex-1 bg-slate-100 text-slate-700 py-2 rounded-lg font-semibold hover:bg-slate-200">Keep</button>
            </div>
        </div>`;
}

function cardHTML(b, isUpcoming) {
    const id = b.booking_id ?? b.id;
    const allowed = canModify(b);
    const title = b.package_name || `Service Package #${b.package_id}`;
    const dateStr = String(b.booking_date).slice(0, 10);

    const actions = isUpcoming ? `
        <div class="flex gap-3 mt-5">
            <button type="button" onclick="openReschedule(${id}, '${escapeHTML(dateStr)}')" ${allowed ? "" : "disabled"}
                    class="flex-1 bg-blue-50 text-blue-600 py-2 rounded-lg font-semibold hover:bg-blue-100">Reschedule</button>
            <button type="button" onclick="openCancel(${id})" ${allowed ? "" : "disabled"}
                    class="flex-1 bg-red-50 text-red-600 py-2 rounded-lg font-semibold hover:bg-red-100">Cancel</button>
        </div>
        ${allowed ? "" : `<p class="text-xs text-slate-500 mt-3">Locked within 24 hours of appointment</p>`}
        ${actionPanelHTML(b)}` : "";

    return `
        <div class="bg-white rounded-2xl shadow-md p-6">
            <div class="flex justify-between items-start gap-3">
                <div>
                    <h3 class="text-lg font-bold text-slate-900">${escapeHTML(title)}</h3>
                    <p class="text-slate-500 text-sm mt-1">${formatSlot(b)}</p>
                </div>
                ${badgeHTML(b.status, isUpcoming)}
            </div>
            <p class="text-slate-500 text-xs mt-4">Appointment #${escapeHTML(id)}</p>
            ${actions}
        </div>`;
}

function render() {
    for (const [key, isUpcoming] of [["upcoming", true], ["past", false]]) {
        const list = state[key] || [];
        document.getElementById(`${key}List`).innerHTML = list.map(b => cardHTML(b, isUpcoming)).join("");
        document.getElementById(`${key}Empty`).classList.toggle("hidden", list.length > 0);
        document.getElementById(`${key}Count`).textContent = list.length ? `(${list.length})` : "";
    }
}

async function loadAppointments() {
    try {
        const data = await api(`/appointments?user_id=${encodeURIComponent(userId)}`);
        state.upcoming = data.upcoming || [];
        state.past = data.past || [];
        render();
    } catch (err) {
        showBanner(err.message, true);
    }
}

async function openReschedule(id, dateStr) {
    state.openAction = { id, type: "reschedule", date: dateStr, slots: [], selectedTime: null };
    render();
    await changeRescheduleDate(id, dateStr);
}

async function changeRescheduleDate(id, dateStr) {
    if (!state.openAction || state.openAction.id !== id) return;
    state.openAction.date = dateStr;
    state.openAction.selectedTime = null;
    try {
        const data = await api(`/slots?date=${encodeURIComponent(dateStr)}`);
        state.openAction.slots = data.slots || [];
    } catch (err) {
        showBanner(err.message, true);
        state.openAction.slots = [];
    }
    render();
}

function selectSlot(time) {
    if (!state.openAction) return;
    state.openAction.selectedTime = time;
    render();
}

function openCancel(id) {
    state.openAction = { id, type: "cancel" };
    render();
}

function closeAction() {
    state.openAction = null;
    render();
}

async function submitReschedule(id) {
    const act = state.openAction;
    if (!act || !act.date || !act.selectedTime) return;
    try {
        await api(`/appointments/${id}/reschedule?user_id=${encodeURIComponent(userId)}`, {
            method: "PATCH",
            body: JSON.stringify({ booking_date: act.date, time_slot: act.selectedTime })
        });
        state.openAction = null;
        await loadAppointments();
        showBanner("Appointment rescheduled.");
    } catch (err) {
        showBanner(err.message, true);
    }
}

async function submitCancel(id) {
    try {
        await api(`/appointments/${id}/cancel?user_id=${encodeURIComponent(userId)}`, {
            method: "PATCH"
        });
        state.openAction = null;
        await loadAppointments();
        showBanner("Appointment cancelled.");
    } catch (err) {
        showBanner(err.message, true);
    }
}

document.getElementById("logoutButton").addEventListener("click", () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    window.location.href = "index.html";
});

loadAppointments();
