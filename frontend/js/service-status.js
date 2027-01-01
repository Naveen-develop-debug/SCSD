
const SERVICE_STAGES = [
    { id: "BOOKED", label: "Booked" },
    { id: "IN_SERVICE", label: "In Service" },
    { id: "QUALITY_CHECK", label: "Quality Check" },
    { id: "READY_FOR_PICKUP", label: "Ready for Pickup" }
];

function getServiceStage(status) {
    const value = String(status || "").toUpperCase();

    if (value === "CONFIRMED") return "BOOKED";

    return value;
}

function renderServiceProgress(booking) {
    const currentStatus = getServiceStage(
        booking.service_status || booking.status
    );

    const currentIndex = SERVICE_STAGES.findIndex(
        stage => stage.id === currentStatus
    );

    if (currentIndex === -1) return "";

    return `
        <div class="mt-5 p-4 bg-blue-50 rounded-xl">
            <div class="flex justify-between items-center mb-4">
                <h4 class="font-bold text-slate-800">
                    Service Progress
                </h4>
                <span class="text-xs font-semibold text-blue-700">
                    ${SERVICE_STAGES[currentIndex].label}
                </span>
            </div>

            <div class="flex items-center gap-1 mb-3">
                ${SERVICE_STAGES.map((stage, index) => `
                    <div class="flex-1 h-2 rounded-full ${
                        index <= currentIndex
                            ? "bg-blue-600"
                            : "bg-slate-200"
                    }"></div>
                `).join("")}
            </div>

            <div class="grid grid-cols-4 gap-1">
                ${SERVICE_STAGES.map((stage, index) => `
                    <div class="text-center">
                        <p class="text-xs font-semibold ${
                            index <= currentIndex
                                ? "text-blue-700"
                                : "text-slate-400"
                        }">
                            ${stage.label}
                        </p>
                    </div>
                `).join("")}
            </div>
        </div>
    `;
}

function showServiceStatusAlert(title, message) {
    let banner = document.getElementById("serviceStatusAlert");

    if (!banner) {
        banner = document.createElement("div");
        banner.id = "serviceStatusAlert";
        banner.className =
            "mb-6 p-4 bg-blue-100 border border-blue-200 rounded-xl";

        const main = document.querySelector("main");

        if (!main) return;

        main.prepend(banner);
    }

    const heading = document.createElement("p");
    heading.className = "font-bold text-blue-900";
    heading.textContent = title;

    const description = document.createElement("p");
    description.className = "text-sm text-blue-800 mt-1";
    description.textContent = message;

    banner.replaceChildren(heading, description);
}
