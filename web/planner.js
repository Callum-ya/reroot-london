const map = L.map("map").setView(
    [51.475, -0.033],
    15
);

const routeResults = document.getElementById("route-results");
const routeCards = document.getElementById("route-cards");

const routeClasses = {
    "Shortest": "shortest",
    "Green-aware": "green",
    "Cleanest Air": "clean"
};

const routeLabels = {
    "Shortest": "Keener",
    "Green-aware": "Greener",
    "Cleanest Air": "Cleaner"
};

L.tileLayer(
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19
    }
).addTo(map);

let startPoint = null;
let endPoint = null;

let startMarker = null;
let endMarker = null;

const statusMessage = document.getElementById("map-status");
const resetButton = document.getElementById("reset-button");

const routeLayer = L.layerGroup().addTo(map);

const routeColours = {
    "Shortest": "#e58a38",
    "Green-aware": "#16845b",
    "Cleanest Air": "#2878c8"
};

let activeRequest = null;

map.on("click", function (event) {

    if (startPoint === null) {

        startPoint = event.latlng;

        startMarker = L.marker(startPoint)
            .addTo(map)
            .bindTooltip("Start");

        statusMessage.textContent =
            "Now select your destination.";

    } else if (endPoint === null) {

        endPoint = event.latlng;

        endMarker = L.marker(endPoint)
            .addTo(map)
            .bindTooltip("Destination");

        fetchRoutes();

    }

});

function resetJourney() {

    if (activeRequest !== null) {
        activeRequest.abort();
        activeRequest = null;
    }

    routeLayer.clearLayers();

    routeCards.replaceChildren();
    routeResults.hidden = true;

    if (startMarker !== null) {
        map.removeLayer(startMarker);
    }

    if (endMarker !== null) {
        map.removeLayer(endMarker);
    }

    startPoint = null;
    endPoint = null;

    startMarker = null;
    endMarker = null;

    statusMessage.textContent =
        "Select your starting point on the map.";

}

resetButton.addEventListener("click", resetJourney);

async function fetchRoutes() {

    if (startPoint === null || endPoint === null) {
        return;
    }

    const controller = new AbortController();
    activeRequest = controller;

    statusMessage.textContent = "Calculating your routes...";

    const params = new URLSearchParams({
        start_lat: startPoint.lat,
        start_lon: startPoint.lng,
        end_lat: endPoint.lat,
        end_lon: endPoint.lng
    });

    try {

        const response = await fetch(
            `/api/routes?${params}`,
            { signal: controller.signal }
        );

        const results = await response.json();

        if (!response.ok) {
            throw new Error(
                results.error || "Unable to calculate routes."
            );
        }

        if (controller.signal.aborted) {
            return;
        }

        drawRoutes(results);
        displayResults(results);

        statusMessage.textContent =
            "Your routes are ready.";

    } catch (error) {

        if (error.name !== "AbortError") {
            statusMessage.textContent = error.message;
        }

    } finally {

        if (activeRequest === controller) {
            activeRequest = null;
        }

    }
}

function drawRoutes(results) {

    routeLayer.clearLayers();

    for (const [name, details] of Object.entries(results)) {

        const line = L.polyline(details.lines, {
            color: routeColours[name],
            weight: 5,
            opacity: 0.8
        });

        line.bindTooltip(routeLabels[name]);

        line.addTo(routeLayer);

    }

}

function displayResults(results) {

    routeCards.replaceChildren();

    for (const name of Object.keys(routeClasses)) {

        const details = results[name];

        const card = document.createElement("article");

        card.className = "route-card";

        card.innerHTML = `
            <div class="indicator ${routeClasses[name]}"></div>

                <h3>${routeLabels[name]}</h3>

            <div class="route-distance">
                ${(details.distance / 1000).toFixed(2)} km
            </div>

            <div class="route-time">
                ${details.time.toFixed(0)} min walk
            </div>

            <div class="route-statistics">

                <div class="route-stat">
                    <span>Tree canopy</span>
                    <strong>
                        ${(details.canopy * 100).toFixed(1)}%
                    </strong>
                </div>

                <div class="route-stat">
                    <span>Mean NO₂</span>
                    <strong>
                        ${details.no2.toFixed(1)} µg/m³
                    </strong>
                </div>

                <div class="route-stat">
                    <span>Pollution exposure</span>
                    <strong>
                        ${details.exposure.toFixed(1)}
                    </strong>
                </div>

            </div>
        `;

        routeCards.appendChild(card);

    }

    routeResults.hidden = false;

}