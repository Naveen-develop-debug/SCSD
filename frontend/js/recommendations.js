(() => {
    const form = document.getElementById("recommendation-form");
    const status = document.getElementById("request-status");
    const card = document.getElementById("recommendation-card");
    const patternLabels = {
        city_stop_go: "Frequent starts and stops can increase wear between services.",
        highway: "Steady highway driving is considered alongside mileage and vehicle age.",
        mixed: "A mix of city and highway use is considered alongside mileage and age."
    };

    // Keep selection explicit so the recommendation does not silently book a service.
    window.bookingState = window.bookingState || { selectedPackageId: null };

    function addText(parent, tag, className, value) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        element.textContent = value;
        parent.appendChild(element);
        return element;
    }

    function addPackageDetails(parent, packageInfo, buttonLabel) {
        addText(parent, "h3", "", packageInfo.name);
        addText(
            parent,
            "p",
            "package-price",
            `${packageInfo.currency} ${Number(packageInfo.price).toLocaleString()}`
        );
        const list = document.createElement("ul");
        list.className = "package-inclusions";
        packageInfo.inclusions.forEach((inclusion) => addText(list, "li", "", inclusion));
        parent.appendChild(list);

        const select = document.createElement("button");
        select.type = "button";
        select.className = "select-package";
        select.textContent = buttonLabel;
        select.addEventListener("click", () => {
            window.bookingState.selectedPackageId = packageInfo.id;
            status.textContent = `${packageInfo.name} selected for your booking.`;
        });
        parent.appendChild(select);
    }

    function renderRecommendation(result) {
        card.replaceChildren();
        card.hidden = false;

        const heading = document.createElement("div");
        heading.className = "recommendation-heading";
        const isAiRecommendation = result.source === "gemini";
        addText(
            heading,
            "h2",
            "",
            isAiRecommendation ? "AI Recommended For You" : "Recommended For You"
        );
        const badge = addText(
            heading,
            "span",
            `recommendation-badge${isAiRecommendation ? "" : " fallback"}`,
            isAiRecommendation ? "AI Recommended" : "Rule-Based Fallback"
        );
        badge.setAttribute("aria-label", `Recommendation source: ${badge.textContent}`);
        card.appendChild(heading);
        addPackageDetails(card, result.recommended_package, "Select this package");

        addText(card, "p", "", patternLabels[result.driving_pattern]);
        const why = document.createElement("div");
        why.className = "why-box";
        addText(why, "h3", "", "Why this?");
        addText(
            why,
            "p",
            "",
            `${result.current_mileage.toLocaleString()} current miles − ` +
                `${result.last_service_mileage.toLocaleString()} miles at last service = ` +
                `${result.mileage_delta.toLocaleString()} miles since service.`
        );
        addText(why, "p", "", result.reason);
        addText(why, "p", "", `Assessment basis: ${result.confidence_or_basis}`);
        addText(why, "p", "", `Urgency: ${result.urgency}`);
        card.appendChild(why);

        if (result.alternative_package) {
            const alternative = document.createElement("div");
            alternative.className = "alternative";
            addText(alternative, "h3", "", "Alternative");
            addPackageDetails(alternative, result.alternative_package, "Select alternative");
            card.appendChild(alternative);
        }
        addText(card, "p", "catalog-notice", result.catalog_notice);
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const data = new FormData(form);
        const symptoms = String(data.get("symptoms") || "")
            .split(/\r?\n/)
            .map((symptom) => symptom.trim())
            .filter(Boolean);
        if (symptoms.length > 5) {
            card.hidden = true;
            status.textContent = "Please enter up to 5 symptoms";
            return;
        }
        const payload = {
            current_mileage: Number(data.get("current_mileage")),
            last_service_mileage: Number(data.get("last_service_mileage")),
            driving_pattern: data.get("driving_pattern"),
            vehicle_age_years: Number(data.get("vehicle_age_years")),
            symptoms
        };

        status.textContent = "Preparing your recommendation…";
        card.hidden = true;
        const submit = form.querySelector('button[type="submit"]');
        submit.disabled = true;
        try {
            const response = await fetch("/api/recommend", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const result = await response.json();
            if (!response.ok) {
                const detail = Array.isArray(result.detail)
                    ? result.detail.map((issue) => issue.msg).join("; ")
                    : result.detail;
                throw new Error(detail || "Recommendation request failed.");
            }
            renderRecommendation(result);
            status.textContent = "";
        } catch (error) {
            status.textContent = `Unable to get a recommendation: ${error.message}`;
        } finally {
            submit.disabled = false;
        }
    });
})();
