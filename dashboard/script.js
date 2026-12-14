/**
 * AquaWatch Dashboard
 * Leaflet map + side panel for water body health monitoring.
 */


const MAP_CENTER = [12.97, 77.59]; // Bengaluru
const MAP_ZOOM = 12;
const REFRESH_INTERVAL = 30000;
const RISK_COLORS = { low: '#28a745', moderate: '#ffc107', high: '#dc3545' };

let map;
let markersLayer;
let selectedId = null;
let refreshTimer = null;
let isLoading = false;

// ===== INIT =====
document.addEventListener('DOMContentLoaded', function () {
    initMap();
    fetchWaterBodies();
    document.getElementById('btn-refresh').addEventListener('click', function () {
        fetchWaterBodies();
    });
    document.getElementById('panel-close').addEventListener('click', closePanel);
    map.on('click', closePanel);
    refreshTimer = setInterval(fetchWaterBodies, REFRESH_INTERVAL);
});

function initMap() {
    map = L.map('map').setView(MAP_CENTER, MAP_ZOOM);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 18
    }).addTo(map);
    markersLayer = L.layerGroup().addTo(map);
}

// ===== FETCH DATA =====
function fetchWaterBodies() {
    if (isLoading) return;
    isLoading = true;
    showLoading(true);
    hideError();

    fetch(API_BASE + '/water-bodies')
        .then(function (res) {
            if (!res.ok) throw new Error('Server returned ' + res.status);
            return res.json();
        })
        .then(function (data) {
            isLoading = false;
            showLoading(false);
            if (data.water_bodies && data.water_bodies.length > 0) {
                renderMarkers(data.water_bodies);
                updateStats(data.count, data.water_bodies);
                if (selectedId) { fetchDetail(selectedId); fetchReports(selectedId); }
                hideEmpty();
            } else {
                showEmpty();
            }
        })
        .catch(function (err) {
            isLoading = false;
            showLoading(false);
            showError('Cannot connect to backend. Is the server running on port 8002?');
            console.error('Fetch failed:', err);
        });
}

function fetchDetail(id) {
    fetch(API_BASE + '/water-bodies/' + id)
        .then(function (res) { return res.json(); })
        .then(function (data) { if (selectedId === id) showDetail(data); })
        .catch(function (err) { console.error('Detail fetch failed:', err); });
}

function fetchReports(id) {
    fetch(API_BASE + '/water-bodies/' + id + '/reports?limit=5')
        .then(function (res) { return res.json(); })
        .then(function (data) { if (selectedId === id) renderReports(data.reports); })
        .catch(function (err) { console.error('Reports fetch failed:', err); });
}

// ===== RENDER MAP =====
function renderMarkers(waterBodies) {
    markersLayer.clearLayers();

    waterBodies.forEach(function (wb) {
        var color = RISK_COLORS[wb.risk_level] || '#999';
        var marker = L.circleMarker([wb.latitude, wb.longitude], {
            radius: 12,
            fillColor: color,
            color: '#333',
            weight: 2,
            opacity: 1,
            fillOpacity: 0.8
        });

        const tooltip = document.createElement('span');
        tooltip.textContent = wb.name + ' · ' + wb.risk_level.replace(/_/g, ' ') + ' (' + wb.risk_score.toFixed(1) + ')';
        marker.bindTooltip(
            tooltip,
            { direction: 'top' }
        );

        marker.on('click', function (e) {
            L.DomEvent.stopPropagation(e);
            selectedId = wb.id;
            fetchDetail(wb.id);
            fetchReports(wb.id);
        });

        markersLayer.addLayer(marker);
    });

    // Fit map to markers
    if (waterBodies.length > 0) {
        var bounds = L.latLngBounds(waterBodies.map(function (wb) {
            return [wb.latitude, wb.longitude];
        }));
        map.fitBounds(bounds, { padding: [50, 50] });
    }
}

// ===== DETAIL PANEL =====
function showDetail(data) {
    var panel = document.getElementById('detail-panel');
    panel.classList.add('open');

    document.getElementById('panel-title').textContent = data.name;

    var badge = document.getElementById('panel-risk-badge');
    badge.textContent = data.risk_level.replace(/_/g, ' ').toUpperCase();
    badge.className = 'risk-badge ' + data.risk_level;

    var scoreEl = document.getElementById('panel-score');
    scoreEl.textContent = data.risk_score.toFixed(1);
    scoreEl.style.color = RISK_COLORS[data.risk_level] || '#333';

    // Breakdown
    var breakdownEl = document.getElementById('panel-breakdown');
    breakdownEl.innerHTML = '';

    if (data.latest_analysis) {
        var items = [
            { label: 'Algae', value: data.latest_analysis.algae_percentage || 0, color: '#28a745' },
            { label: 'Foam', value: data.latest_analysis.foam_coverage_percentage || 0, color: '#6c757d' },
            { label: 'Clarity', value: data.latest_analysis.turbidity_score || 0, color: '#17a2b8' },
        ];

        items.forEach(function (item) {
            var pct = Math.min(100, item.value);
            breakdownEl.innerHTML +=
                '<div class="breakdown-item">' +
                '<span class="breakdown-label">' + item.label + '</span>' +
                '<div class="breakdown-bar-bg"><div class="breakdown-bar" style="width:' + pct + '%;background:' + item.color + '"></div></div>' +
                '<span class="breakdown-value">' + item.value.toFixed(1) + '%</span>' +
                '</div>';
        });
    } else {
        breakdownEl.innerHTML = '<p style="font-size:0.8rem;color:#999">No analysis data yet</p>';
    }

    // Meta
    var meta = document.getElementById('panel-meta');
    meta.textContent = data.total_reports + ' total reports | ' + (data.reports_last_7_days || 0) + ' in last 7 days';
}

function renderReports(reports) {
    var list = document.getElementById('panel-reports');
    list.innerHTML = '';

    if (!reports || reports.length === 0) {
        list.innerHTML = '<li style="color:#999">No reports yet</li>';
        return;
    }

    reports.forEach(function (r) {
        var timeAgo = getTimeAgo(r.created_at);
        var name = document.createElement('span');
        name.textContent = r.reporter_name || 'Anonymous';
        var type = r.contamination_type.replace(/_/g, ' ');
        type = type.charAt(0).toUpperCase() + type.slice(1);
        var li = document.createElement('li');
        li.innerHTML =
            '<span class="report-type">' + type + '</span>' +
            '<br><span class="report-meta">' + name.innerHTML + ' &middot; ' + timeAgo + ' &middot; Score: ' + r.composite_score.toFixed(1) + '</span>' +
            satelliteBadge(r.satellite_verdict);
        list.appendChild(li);
    });
}

// Render a compact satellite corroboration badge for a report row.
function satelliteBadge(v) {
    var base = 'display:inline-block;margin-top:4px;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;';
    if (!v || v.status === 'processing' || v.status === 'pending') {
        return '<br><span style="' + base + 'background:#eceff1;color:#607d8b">\uD83D\uDEF0 Processing satellite data\u2026</span>';
    }
    // Unavailable: not done, low spatial confidence, or no open water
    if (v.status !== 'done' || v.spatial_confidence === 'low') {
        return '<br><span style="' + base + 'background:#f0f0f0;color:#888" ' +
            'title="Sub-pixel target / no open water">\uD83D\uDEF0 Satellite unavailable</span>';
    }
    var label, color, bg;
    if (v.corroboration === 'elevated' || v.corroboration === 'watch') {
        if (v.corroboration === 'elevated') { label = 'Elevated'; color = '#dc3545'; bg = '#fdecee'; }
        else { label = 'Watch'; color = '#b8860b'; bg = '#fdf6e3'; }
    } else {
        label = 'Nominal'; color = '#28a745'; bg = '#eaf7ee';
    }
    var mode = v.mode === 'cached_lake' ? 'Tracked Lake' : 'Point Buffer';
    var conf = v.spatial_confidence
        ? v.spatial_confidence.charAt(0).toUpperCase() + v.spatial_confidence.slice(1)
        : '-';
    var ndci = (typeof v.ndci === 'number') ? v.ndci.toFixed(3) : '-';
    return '<br><span style="' + base + 'background:' + bg + ';color:' + color + '" ' +
        'title="NDCI ' + ndci + ' \u00b7 confidence ' + conf + ' \u00b7 ' + mode + '">' +
        '\uD83D\uDEF0 Satellite: ' + label + ' (NDCI ' + ndci + ')</span>';
}

function closePanel() {
    document.getElementById('detail-panel').classList.remove('open');
    selectedId = null;
}

// ===== UI STATE =====
function showLoading(show) {
    var btn = document.getElementById('btn-refresh');
    btn.textContent = show ? 'Loading...' : 'Refresh';
    btn.disabled = show;
}

function showError(message) {
    document.getElementById('stats-text').textContent = message;
    document.getElementById('stats-text').style.color = '#dc3545';
}

function hideError() {
    document.getElementById('stats-text').style.color = '#8899aa';
}

function showEmpty() {
    document.getElementById('stats-text').textContent = 'No water bodies found. Run seed.py to add demo data.';
}

function hideEmpty() {
    // handled by updateStats
}

function updateStats(count, waterBodies) {
    // Count by risk level
    var high = 0, moderate = 0, low = 0, unassigned = 0;
    if (waterBodies) {
        waterBodies.forEach(function (wb) {
            if (wb.risk_level === 'high') high++;
            else if (wb.risk_level === 'moderate') moderate++;
            else if (wb.risk_level === 'low') low++;
            else unassigned++;
        });
    }

    document.getElementById('stats-text').textContent =
        count + ' water bodies | ' + high + ' high | ' + moderate + ' moderate | ' + low + ' low | ' + unassigned + ' awaiting review';
    document.getElementById('footer-count').textContent = count + ' water bodies monitored';
    document.getElementById('footer-updated').textContent = 'Last updated: ' + new Date().toLocaleTimeString();
}

// ===== HELPERS =====
function getTimeAgo(isoString) {
    if (!isoString) return 'Unknown';
    var now = new Date();
    var then = new Date(isoString);
    var diff = Math.floor((now - then) / 1000);
    if (diff < 60) return diff + 's ago';
    if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
    if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
    return Math.floor(diff / 86400) + 'd ago';
}
