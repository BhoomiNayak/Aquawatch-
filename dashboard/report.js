const form = document.querySelector('#photo-form');
const lake = document.querySelector('#lake');
const result = document.querySelector('#analysis-result');
const state = document.querySelector('#submission-state');
let submission = 0;

async function loadLakes() {
    try {
        const response = await fetch(API_BASE + '/water-bodies?limit=200');
        if (!response.ok) throw new Error();
        const data = await response.json();
        for (const body of data.water_bodies.sort((a, b) => a.name.localeCompare(b.name))) {
            const option = new Option(body.name, body.id);
            option.dataset.lat = body.latitude;
            option.dataset.lon = body.longitude;
            lake.add(option);
        }
    } catch {
        state.textContent = 'The water body list is unavailable. You can enter coordinates.';
    }
}
lake.addEventListener('change', () => {
    const option = lake.selectedOptions[0];
    form.elements.latitude.value = option.dataset.lat || '';
    form.elements.longitude.value = option.dataset.lon || '';
});
for (const field of [form.elements.latitude, form.elements.longitude]) {
    field.addEventListener('input', () => { lake.value = ''; });
}

async function satellite(id, generation) {
    const output = document.querySelector('#result-satellite');
    output.textContent = 'Checking satellite observations…';
    for (let i = 0; i < 40; i++) {
        await new Promise(resolve => setTimeout(resolve, 3000));
        if (generation !== submission) return;
        try {
            const response = await fetch(API_BASE + '/reports/' + encodeURIComponent(id), {signal: AbortSignal.timeout(10000)});
            if (!response.ok) continue;
            const verdict = (await response.json()).satellite_verdict;
            if (generation !== submission) return;
            if (verdict.status === 'done') {
                output.textContent = verdict.spatial_confidence === 'low' ? 'Satellite observation has low spatial confidence.' :
                    'Satellite observation: ' + verdict.corroboration + ' · NDCI ' + (verdict.ndci ?? 'unavailable') +
                    (verdict.mode === 'cached_lake' ? ' · cached lake series' : verdict.mode === 'capture_window_lake' ? ' · mapped lake' : ' · live point lookup');
                const evidence = verdict.evidence || {};
                if (evidence.supports_algae_review) output.textContent += ' · Earlier algae inspection suggested';
                else if (evidence.review_reason) output.textContent += ' · Context only (' + evidence.review_reason.replaceAll('_', ' ') + ')';
                if (evidence.latest_date) output.textContent += ' · observation month ' + evidence.latest_date;
                if (evidence.window_days) output.textContent += ' · ' + evidence.window_days + '-day composite ending before ' + evidence.window_end_exclusive + (evidence.buffer_m ? ' · ' + evidence.buffer_m + ' m radius' : '');
                return;
            }
            if (['error', 'unavailable'].includes(verdict.status)) {
                output.textContent = 'Satellite observation unavailable.';
                return;
            }
        } catch { /* Retry the read after transient connection failures. */ }
    }
    if (generation === submission) output.textContent = 'Satellite check timed out. Reopen the report on the map for updates.';
}

async function showBoxes(file, objects, generation) {
    const canvas = document.querySelector('#object-preview');
    if (!objects.length || !window.createImageBitmap) return;
    try {
        const bitmap = await createImageBitmap(file);
        try {
            if (generation !== submission) return;
            const scale = Math.min(720 / bitmap.width, 720 / bitmap.height, 1);
            canvas.width = Math.max(1, Math.round(bitmap.width * scale));
            canvas.height = Math.max(1, Math.round(bitmap.height * scale));
            const ctx = canvas.getContext('2d');
            ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
            for (const item of objects) {
                const [x1,y1,x2,y2] = item.box_xyxy;
                ctx.strokeStyle = item.label === 'floating_waste' ? '#fcab39' : '#4de3af';
                ctx.lineWidth = 3;
                ctx.strokeRect(x1*canvas.width, y1*canvas.height, (x2-x1)*canvas.width, (y2-y1)*canvas.height);
            }
            canvas.hidden = false;
        } finally { bitmap.close(); }
    } catch { /* The counts remain available on browsers without a photo preview. */ }
}

form.addEventListener('submit', async event => {
    event.preventDefault();
    if (form.elements.image.files[0].size > 10 * 1024 * 1024) {
        state.textContent = 'Choose a photo smaller than 10 MB.';
        return;
    }
    const generation = ++submission;
    const submit = form.querySelector('button');
    submit.disabled = true;
    result.hidden = true;
    document.querySelector('#object-preview').hidden = true;
    const photo = form.elements.image.files[0];
    state.textContent = 'Analyzing photo…';
    try {
        const body = new FormData(form);
        const capture = document.querySelector("#capture-time").value;
        if (capture) body.set("captured_at", new Date(capture).toISOString());
        const response = await fetch(API_BASE + '/analyze-water', {method: 'POST', body, signal: AbortSignal.timeout(90000)});
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the photo and coordinates.');
        document.querySelector('#result-lake').textContent = data.water_body.name;
        const level = data.review_estimate?.level;
        document.querySelector('#result-score').textContent = level && level !== 'needs_review'
            ? 'Suggested review priority: ' + level : 'Human review needed';
        const colour = data.analysis.forel_ule;
        const colourText = colour.fu_index == null ? 'Unavailable (' + (colour.status || 'unknown').replace(/_/g, ' ') + ')'
            : colour.fu_index + ' of 21 (' + colour.fu_color_name + ')';
        document.querySelector('#result-estimate').textContent = 'Apparent Forel-Ule colour: ' + colourText +
            ' · Visual indicator index: ' + data.risk.composite_score + '/100';
        const detections = data.analysis.river_objects;
        const items = detections?.objects || [];
        document.querySelector('#result-objects').textContent = detections?.status === 'assessed'
            ? 'Possible objects for review · Floating waste (orange): ' + items.filter(o => o.label === 'floating_waste').length +
              ' · River vegetation (green): ' + items.filter(o => o.label === 'river_vegetation').length
            : 'Floating waste and vegetation detector unavailable.';
        showBoxes(photo, items, generation);
        result.hidden = false;
        state.textContent = 'Report saved.';
        satellite(data.report_id, generation);
    } catch (error) {
        state.textContent = 'Submission could not be confirmed. ' + error.message;
    } finally { submit.disabled = false; }
});
loadLakes();
