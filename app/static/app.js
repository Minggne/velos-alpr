(() => {
  'use strict';
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const state = { page: 'dashboard', recordsPage: 1, recordsTotal: 0, liveTimer: null, dashboardTimer: null, jobTimer: null, lastEvent: 0, events: [], selectedImage: null, selectedVideo: null, toastTimer: null };
  const labels = { dashboard: 'Tổng quan', live: 'Camera trực tiếp', image: 'Phân tích hình ảnh', video: 'Xử lý video', records: 'Lịch sử nhận diện', analytics: 'Thống kê' };
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const fmt = n => Number(n || 0).toLocaleString('vi-VN');
  const dateTime = value => { if (!value) return '—'; const d = new Date(String(value).replace(' ', 'T')); return Number.isNaN(d.getTime()) ? value : d.toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }); };
  const shortTime = value => { if (!value) return '—'; const d = new Date(String(value).replace(' ', 'T')); return Number.isNaN(d.getTime()) ? value : d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }); };
  async function api(url, options = {}) {
    const res = await fetch(url, options);
    if (!res.ok) { let message = `${res.status} ${res.statusText}`; try { const data = await res.json(); message = data.detail || data.message || message; } catch {} throw new Error(message); }
    if (res.status === 204) return null;
    return res.json();
  }
  function toast(message, isError = false) { const el = $('#toast'); el.textContent = message; el.classList.toggle('error', isError); el.classList.add('show'); clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => el.classList.remove('show'), 3200); }
  function go(page) { if (!labels[page]) return; state.page = page; $$('.page').forEach(p => p.classList.toggle('active', p.id === `page-${page}`)); $$('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.page === page)); $('#breadcrumb-title').textContent = labels[page]; if (page === 'records') loadRecords(); if (page === 'analytics') loadAnalytics(); if (page === 'video') loadJobs(); if (page === 'dashboard') loadDashboard(); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  function sourceName(type) { return ({ live: 'Camera trực tiếp', video: 'Video', image: 'Hình ảnh' })[type] || type || 'Khác'; }
  function sourceTag(type) { return `<span class="source-tag">${esc(sourceName(type))}</span>`; }
  function cameraTag(name) { return `<span class="source-tag">${esc(name || 'Camera chưa đặt tên')}</span>`; }
  function statusTag(row) { if (row.flagged) return '<span class="state-tag warn">Cần kiểm tra</span>'; return row.plate_text ? '<span class="state-tag good">Đã nhận diện</span>' : '<span class="state-tag muted">Chưa đọc được</span>'; }
  function plateBadge(plate) { return plate ? `<span class="plate-badge">${esc(plate)}</span>` : '<span class="state-tag muted">Không có</span>'; }
  async function loadDashboard() {
    try {
      const now = new Date(), today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
      const [s, todaySummary, recent] = await Promise.all([
        api('/api/analytics/summary?source_type=live'),
        api(`/api/analytics/summary?source_type=live&date_from=${today}`),
        api('/api/records?source_type=live&page=1&size=8')
      ]);
      const todayData = todaySummary || {}, rows = recent.items || [];
      $('#stat-total').textContent = fmt(s.total); $('#stat-plates').textContent = fmt(s.with_plate); $('#stat-unique').textContent = fmt(s.unique_plates); $('#stat-today').textContent = fmt(todayData.total); $('#stat-flagged').textContent = fmt(s.flagged);
      $('#recent-rows').innerHTML = rows.length ? rows.map(r => `<tr><td><div class="vehicle-cell">${r.vehicle_url ? `<img class="tiny-thumb" src="${esc(r.vehicle_url)}" alt="">` : '<span class="tiny-thumb"></span>'}<span>${esc(r.vehicle_no ? `Phương tiện #${r.vehicle_no}` : 'Phương tiện')}</span></div></td><td>${plateBadge(r.plate_text)}</td><td>${cameraTag(r.source_name)}</td><td>${esc(dateTime(r.first_seen))}</td><td>${statusTag(r)}</td></tr>`).join('') : '<tr><td colspan="5" class="empty-cell">Chưa có dữ liệu camera trực tiếp</td></tr>';
    } catch (e) { $('#recent-rows').innerHTML = `<tr><td colspan="5" class="empty-cell">${esc(e.message)}</td></tr>`; }
  }
  function setLiveUI(running, status = {}) {
    $('#live-indicator').classList.toggle('ok', running); $('#live-indicator').classList.toggle('bad', !!status.error);
    $('#live-state-text').textContent = running ? 'Đang giám sát' : status.error ? 'Mất kết nối' : 'Chưa kết nối';
    $('#live-tag').textContent = running ? 'LIVE' : 'OFFLINE'; $('#live-tag').classList.toggle('on', running);
    $('#live-start').disabled = running; $('#live-stop').disabled = !running;
    if (running) {
      $('#live-camera-name').textContent = status.name || status.source || 'Camera đang hoạt động';
      $('#live-stream').hidden = false; $('.stage-empty').hidden = true; $('#stream-overlay').hidden = false;
      if ($('#live-stream').dataset.streaming !== 'true') {
        $('#live-stream').dataset.streaming = 'true';
        $('#live-stream').src = `/api/live/stream?time=${Date.now()}`;
      }
    } else {
      $('#live-stream').hidden = true; $('#live-stream').removeAttribute('src'); $('#live-stream').dataset.streaming = 'false';
      $('.stage-empty').hidden = false; $('#stream-overlay').hidden = true;
      if (!status.error) $('#live-camera-name').textContent = 'Chưa có nguồn video';
    }
    $('#live-fps').innerHTML = `${running ? Number(status.fps || 0).toFixed(1) : '—'} <small>FPS</small>`;
    $('#stream-fps').textContent = `${Number(status.fps || 0).toFixed(1)} FPS`;
    $('#live-latency').innerHTML = `${running ? fmt(status.latency_ms) : '—'} <small>ms</small>`;
    $('#live-vehicles').textContent = running ? fmt(status.in_view) : '—'; $('#live-frames').textContent = running ? fmt(status.frames) : '—';
    if (status.error) $('#live-message').textContent = status.error;
  }
  async function pollLive() {
    try {
      const s = await api(`/api/live/status?after=${state.lastEvent}`); setLiveUI(!!s.running, s);
      let receivedEvent = false;
      for (const ev of (s.events || [])) { state.events.unshift(ev); state.lastEvent = Math.max(state.lastEvent, ev.id || 0); receivedEvent = true; }
      if (state.events.length > 50) state.events.length = 50;
      renderEvents();
      if (receivedEvent) {
        if (state.page === 'dashboard') loadDashboard();
        else if (state.page === 'records') loadRecords();
        else if (state.page === 'analytics') loadAnalytics();
      }
    } catch {}
  }
  function renderEvents() {
    $('#event-count').textContent = state.events.length;
    $('#live-events').innerHTML = state.events.length ? state.events.map(e => `<div class="event-item"><span class="event-marker ${e.type === 'plate' ? 'plate' : ''}">${e.type === 'plate' ? '⌗' : '◉'}</span><div class="event-copy"><b>${e.type === 'plate' ? esc(e.plate || 'Không rõ biển số') : `Phương tiện #${esc(e.vehicle_no ?? '—')}`}</b><small>${e.type === 'plate' ? `${esc(e.cls || 'Xe')} · ${e.flagged ? 'Cần kiểm tra' : 'Đã nhận diện'}` : `${esc(e.cls || 'Phương tiện')} được phát hiện`}</small></div><span class="event-time">${esc(e.time || '')}</span></div>`).join('') : '<div class="event-empty">Sự kiện sẽ xuất hiện tại đây.</div>';
  }
  async function startLive(event) { event.preventDefault(); const source = $('#live-source').value.trim(); if (!source) return; const message = $('#live-message'); message.textContent = 'Đang kết nối camera…'; $('#live-start').disabled = true;
    try { const s = await api('/api/live/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source, name: $('#live-name').value.trim() || null }) }); state.events = []; state.lastEvent = 0; renderEvents(); setLiveUI(true, s); message.textContent = 'Camera đã kết nối.'; clearInterval(state.liveTimer); state.liveTimer = setInterval(pollLive, 900); pollLive(); }
    catch (e) { message.textContent = e.message; $('#live-start').disabled = false; toast(e.message, true); }
  }
  async function stopLive() { $('#live-stop').disabled = true; try { const s = await api('/api/live/stop', { method: 'POST' }); setLiveUI(false, s); $('#live-message').textContent = 'Đã dừng giám sát.'; clearInterval(state.liveTimer); } catch (e) { $('#live-message').textContent = e.message; $('#live-stop').disabled = false; } }
  function attachDropzone(zone, input, onFile) { zone.addEventListener('click', () => input.click()); input.addEventListener('change', () => input.files[0] && onFile(input.files[0])); ['dragenter', 'dragover'].forEach(type => zone.addEventListener(type, e => { e.preventDefault(); zone.classList.add('dragover'); })); ['dragleave', 'drop'].forEach(type => zone.addEventListener(type, e => { e.preventDefault(); zone.classList.remove('dragover'); })); zone.addEventListener('drop', e => { const file = e.dataTransfer.files[0]; if (file) onFile(file); }); }
  function selectImage(file) { if (!file.type.startsWith('image/')) return toast('Vui lòng chọn tệp hình ảnh.', true); state.selectedImage = file; $('#image-preview-img').src = URL.createObjectURL(file); $('#image-preview-img').hidden = false; $('.preview-placeholder').hidden = true; $('#image-result-caption').textContent = file.name; $('#analyze-image').disabled = false; $('#image-message').textContent = ''; $('#image-summary').hidden = true; $('#image-detections').innerHTML = ''; }
  async function analyzeImage() { if (!state.selectedImage) return; const button = $('#analyze-image'); button.disabled = true; button.innerHTML = '<span>◌</span> Đang phân tích…'; $('#image-message').textContent = 'Đang chạy mô hình nhận diện…';
    const body = new FormData(); body.append('file', state.selectedImage); body.append('save', 'true');
    try { const data = await api('/api/image/analyze', { method: 'POST', body }); if (data.image_url) $('#image-preview-img').src = data.image_url + `?t=${Date.now()}`; $('#image-elapsed').hidden = false; $('#image-elapsed').textContent = `${fmt(data.elapsed_ms)} ms`;
      $('#image-result-caption').textContent = data.filename || state.selectedImage.name; const vehicles = data.vehicles || [], plates = data.plates || [], recognized = plates.filter(p => p.text).length;
      $('#image-summary').hidden = false; $('#image-summary').innerHTML = `<span class="summary-chip"><b>${vehicles.length}</b> phương tiện</span><span class="summary-chip"><b>${plates.length}</b> biển số phát hiện</span><span class="summary-chip"><b>${recognized}</b> biển số đọc được</span>${(data.record_ids || []).length ? `<span class="summary-chip"><b>${data.record_ids.length}</b> bản ghi đã lưu</span>` : ''}`;
      const cards = plates.map((p, i) => `<div class="detection-card"><span class="detection-index">${String(i + 1).padStart(2, '0')}</span><div class="detection-meta"><b>${esc(p.text || 'Không đọc được biển số')}</b><small>${p.vehicle_idx == null ? 'Không gắn với phương tiện' : `Phương tiện #${p.vehicle_idx + 1}`} · ${p.valid === false ? 'Chưa xác thực' : p.valid ? 'Hợp lệ' : 'Đã phát hiện'}</small></div><span class="confidence">${p.score != null ? `${Math.round(p.score * 100)}%` : `${Math.round((p.det_conf || 0) * 100)}%`}</span></div>`);
      $('#image-detections').innerHTML = cards.length ? cards.join('') : '<div class="event-empty">Không phát hiện biển số trong hình ảnh.</div>'; $('#image-message').textContent = 'Phân tích hoàn tất.'; if ((data.record_ids || []).length) loadDashboard();
    } catch (e) { $('#image-message').textContent = e.message; toast(e.message, true); }
    finally { button.disabled = !state.selectedImage; button.innerHTML = '<span>⌕</span> Phân tích hình ảnh'; }
  }
  function selectVideo(file) { if (!file.type.startsWith('video/') && !/\.(mp4|mov|avi|mkv|webm)$/i.test(file.name)) return toast('Vui lòng chọn tệp video.', true); state.selectedVideo = file; $('#video-selected').hidden = false; $('#video-selected').textContent = `Đã chọn: ${file.name} · ${(file.size / 1048576).toFixed(1)} MB`; $('#submit-video').disabled = false; $('#video-message').textContent = ''; }
  async function submitVideo() { if (!state.selectedVideo) return; const b = $('#submit-video'); b.disabled = true; b.innerHTML = '<span>◌</span> Đang tải lên…'; const fd = new FormData(); fd.append('file', state.selectedVideo);
    try { const job = await api('/api/video/jobs', { method: 'POST', body: fd }); toast('Đã tạo tác vụ xử lý video.'); $('#video-message').textContent = 'Video đã được tải lên, đang chờ xử lý.'; state.selectedVideo = null; $('#video-file').value = ''; $('#video-selected').hidden = true; loadJobs(); }
    catch (e) { $('#video-message').textContent = e.message; toast(e.message, true); }
    finally { b.disabled = !state.selectedVideo; b.innerHTML = '<span>▷</span> Tải lên và xử lý'; }
  }
  const jobLabel = status => ({ queued: 'Đang chờ', running: 'Đang xử lý', done: 'Hoàn tất', error: 'Lỗi', cancelled: 'Đã dừng' })[status] || status;
  async function loadJobs() { try { const jobs = await api('/api/video/jobs'); $('#jobs-list').innerHTML = jobs.length ? jobs.map(j => `<div class="job-item"><div class="job-top"><span class="job-icon">▷</span><div class="job-info"><b title="${esc(j.filename)}">${esc(j.filename)}</b><small>${esc(j.id)} · ${esc(dateTime(j.created_at))}</small></div><span class="job-status ${esc(j.status)}">${esc(jobLabel(j.status))}</span></div>${['running', 'queued'].includes(j.status) ? `<div class="job-progress"><i style="width:${Math.max(2, Math.min(100, (j.progress || 0) * 100))}%"></i></div>` : ''}${j.error ? `<div class="form-message">${esc(j.error)}</div>` : ''}${j.status === 'done' ? `<div class="job-actions"><a href="${esc(j.video_url)}" target="_blank" rel="noopener">▶ Xem video kết quả</a><a href="${esc(j.source_url)}" target="_blank" rel="noopener">Video gốc</a><button data-delete-job="${esc(j.id)}">Xóa</button></div>` : j.status === 'running' || j.status === 'queued' ? `<div class="job-actions"><button data-cancel-job="${esc(j.id)}">Dừng tác vụ</button></div>` : `<div class="job-actions"><button data-delete-job="${esc(j.id)}">Xóa tác vụ</button></div>`}</div>`).join('') : '<div class="empty-state">Chưa có tác vụ video nào.</div>'; }
    catch (e) { $('#jobs-list').innerHTML = `<div class="empty-state">${esc(e.message)}</div>`; }
  }
  async function cancelJob(id) { try { await api(`/api/video/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }); toast('Đã gửi yêu cầu dừng tác vụ.'); loadJobs(); } catch (e) { toast(e.message, true); } }
  async function deleteJob(id) { if (!confirm('Xóa tác vụ video và các bản ghi liên quan?')) return; try { await api(`/api/video/jobs/${encodeURIComponent(id)}`, { method: 'DELETE' }); toast('Đã xóa tác vụ video.'); loadJobs(); } catch (e) { toast(e.message, true); } }
  function recordsParams() { const p = new URLSearchParams({ page: String(state.recordsPage), size: '15', source_type: 'live' }); const q = $('#filter-q').value.trim(); if (q) p.set('q', q); [['has_plate', '#filter-plate'], ['flagged', '#filter-flagged']].forEach(([k, s]) => { if ($(s).value !== '') p.set(k, $(s).value); }); return p; }
  async function loadRecords() { const tbody = $('#records-rows'); tbody.innerHTML = '<tr><td colspan="8" class="empty-cell">Đang tải dữ liệu…</td></tr>'; const p = recordsParams(); const exportParams = new URLSearchParams(p); exportParams.delete('page'); exportParams.delete('size'); $('#export-records').href = `/api/records/export.csv?${exportParams}`;
    try { const data = await api(`/api/records?${p}`); state.recordsTotal = data.total || 0; const items = data.items || []; const pages = Math.max(1, Math.ceil(state.recordsTotal / 15));
      tbody.innerHTML = items.length ? items.map(r => `<tr><td><div class="photo-pair">${r.vehicle_url ? `<img class="record-photo" src="${esc(r.vehicle_url)}" alt="Phương tiện" loading="lazy">` : '<span class="record-photo"></span>'}${r.plate_url ? `<img class="record-photo" src="${esc(r.plate_url)}" alt="Biển số" loading="lazy">` : ''}</div></td><td>${plateBadge(r.plate_text)}</td><td><span class="type-tag">${esc(r.vehicle_class || 'Khác')}</span></td><td>${cameraTag(r.source_name)}</td><td>${esc(dateTime(r.first_seen))}</td><td>${fmt(r.reads)}</td><td>${statusTag(r)}</td><td><button class="delete-record" data-record-id="${r.id}" title="Xem chi tiết">↗</button></td></tr>`).join('') : '<tr><td colspan="8" class="empty-cell">Không tìm thấy bản ghi camera trực tiếp</td></tr>';
      $('#records-count').textContent = `${fmt(state.recordsTotal)} bản ghi`; $('#records-page').textContent = `${state.recordsPage} / ${pages}`; $('#records-prev').disabled = state.recordsPage <= 1; $('#records-next').disabled = state.recordsPage >= pages;
    } catch (e) { tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">${esc(e.message)}</td></tr>`; }
  }
  async function showRecord(id) { try { const r = await api(`/api/records/${id}`); $('#record-detail').innerHTML = `<div class="eyebrow">CHI TIẾT GHI NHẬN #${r.id}</div><h2>${r.plate_text ? esc(r.plate_text) : 'Chưa đọc được biển số'}</h2><div class="detail-images">${r.vehicle_url ? `<img src="${esc(r.vehicle_url)}" alt="Phương tiện">` : ''}${r.plate_url ? `<img src="${esc(r.plate_url)}" alt="Biển số">` : ''}</div><div class="detail-grid"><div class="detail-field"><small>Loại phương tiện</small><b>${esc(r.vehicle_class || 'Khác')}</b></div><div class="detail-field"><small>Nguồn ghi nhận</small><b>${esc(sourceName(r.source_type))} · ${esc(r.source_name || '')}</b></div><div class="detail-field"><small>Thời điểm đầu</small><b>${esc(dateTime(r.first_seen))}</b></div><div class="detail-field"><small>Thời điểm cuối</small><b>${esc(dateTime(r.last_seen))}</b></div><div class="detail-field"><small>Số lượt đọc</small><b>${fmt(r.reads)}</b></div><div class="detail-field"><small>Độ tin cậy biển số</small><b>${r.plate_conf == null ? '—' : `${Math.round(r.plate_conf * 100)}%`}</b></div><div class="detail-field"><small>Phiên</small><b>${esc(r.session_id || '—')}</b></div><div class="detail-field"><small>Trạng thái</small><b>${r.flagged ? 'Cần kiểm tra' : r.plate_text ? 'Đã nhận diện' : 'Chưa đọc được'}</b></div></div>`; $('#record-modal').hidden = false; } catch (e) { toast(e.message, true); } }
  function analyticsParams() { const p = new URLSearchParams({ source_type: 'live' }); if ($('#analytics-from').value) p.set('date_from', $('#analytics-from').value); if ($('#analytics-to').value) p.set('date_to', $('#analytics-to').value); return p.toString(); }
  async function loadAnalytics() { const params = analyticsParams(), suffix = `?${params}`; const seriesParams = new URLSearchParams(params); seriesParams.set('bucket', $('#timeseries-bucket').value); const topParams = new URLSearchParams(params); topParams.set('n', '8'); try {
      const [summary, series, classes, hours, top, sources] = await Promise.all([api(`/api/analytics/summary${suffix}`), api(`/api/analytics/timeseries?${seriesParams}`), api(`/api/analytics/by-class${suffix}`), api(`/api/analytics/by-hour${suffix}`), api(`/api/analytics/top-plates?${topParams}`), api(`/api/analytics/by-source${suffix}`)]);
      $('#analytics-total').textContent = fmt(summary.total); $('#analytics-unique').textContent = fmt(summary.unique_plates); $('#analytics-with-plate').textContent = fmt(summary.with_plate); $('#analytics-flagged').textContent = fmt(summary.flagged);
      renderTimeseries(series || []); renderClasses(classes || []); renderHours(hours || []); renderTop(top || []); renderSources(sources || []);
    } catch (e) { toast(e.message, true); }
  }
  function renderTimeseries(rows) { const root = $('#timeseries-chart'); if (!rows.length) { root.innerHTML = '<span class="chart-empty">Không có dữ liệu trong khoảng thời gian này</span>'; $('.chart-labels', root.parentElement)?.remove(); return; }
    const max = Math.max(1, ...rows.map(x => x.n || 0)); const step = Math.max(1, Math.ceil(rows.length / 9)); root.innerHTML = rows.map((r, i) => `<div class="chart-bar-wrap" title="${esc(r.t)} · ${fmt(r.n)} lượt"><i class="chart-bar" data-value="${fmt(r.n)}" style="height:${Math.max(2, (r.n / max) * 100)}%"></i></div>`).join('');
    let labelsEl = $('.chart-labels', root.parentElement); if (!labelsEl) { labelsEl = document.createElement('div'); labelsEl.className = 'chart-labels'; root.after(labelsEl); } const selected = rows.filter((_, i) => i % step === 0); labelsEl.innerHTML = selected.map(r => `<span>${esc(String(r.t).slice(5))}</span>`).join('');
  }
  function renderClasses(rows) { const root = $('#class-chart'); if (!rows.length) return root.innerHTML = '<div class="empty-state">Chưa có dữ liệu phân loại.</div>'; const max = Math.max(1, ...rows.map(r => r.n || 0)); root.innerHTML = rows.map(r => `<div class="bar-row"><label>${esc(r.label)}</label><span class="bar-track"><i style="width:${Math.max(2, r.n / max * 100)}%"></i></span><b>${fmt(r.n)}</b></div>`).join(''); }
  function renderSources(rows) { const root = $('#camera-chart'); if (!root) return; if (!rows.length) return root.innerHTML = '<div class="empty-state">Chưa có dữ liệu camera.</div>'; const max = Math.max(1, ...rows.map(r => r.n || 0)); root.innerHTML = rows.map(r => `<div class="bar-row"><label title="${esc(r.label || '')}">${esc(r.label || 'Camera chưa đặt tên')}</label><span class="bar-track"><i style="width:${Math.max(2, r.n / max * 100)}%"></i></span><b>${fmt(r.n)}</b></div>`).join(''); }
  function renderHours(rows) { const root = $('#hour-chart'); const max = Math.max(1, ...rows.map(r => r.n || 0)); root.innerHTML = rows.map((r, i) => `<i class="hour-bar ${r.n === max && max > 0 ? 'peak' : ''}" style="height:${Math.max(2, r.n / max * 100)}%" data-title="${String(r.hour).padStart(2, '0')}:00 · ${fmt(r.n)} lượt"></i>`).join(''); let labels = $('.hour-labels', root.parentElement); if (!labels) { labels = document.createElement('div'); labels.className = 'hour-labels'; root.after(labels); } labels.innerHTML = [0, 4, 8, 12, 16, 20, 23].map(h => `<span>${String(h).padStart(2, '0')}</span>`).join(''); }
  function renderTop(rows) { $('#top-plates').innerHTML = rows.length ? rows.map((r, i) => `<div class="top-plate-row"><span class="rank">${String(i + 1).padStart(2, '0')}</span>${plateBadge(r.plate_text)}<small>${fmt(r.n)} lượt · ${esc(shortTime(r.last_seen))}</small></div>`).join('') : '<div class="empty-state">Chưa có biển số được ghi nhận.</div>'; }
  function init() {
    $('#today-label').textContent = new Date().toLocaleDateString('vi-VN', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' });
    $('#live-stream').addEventListener('error', () => {
      if ($('#live-stream').dataset.streaming === 'true') $('#live-message').textContent = 'Không tải được luồng hình ảnh. Kiểm tra kết nối camera rồi thử lại.';
    });
    $$('[data-page]').forEach(b => b.addEventListener('click', () => go(b.dataset.page)));
    $$('[data-goto]').forEach(b => b.addEventListener('click', () => go(b.dataset.goto)));
    $('#refresh-dashboard').addEventListener('click', loadDashboard); $('#live-form').addEventListener('submit', startLive); $('#live-stop').addEventListener('click', stopLive);
    attachDropzone($('#image-dropzone'), $('#image-file'), selectImage); $('#analyze-image').addEventListener('click', analyzeImage);
    attachDropzone($('#video-dropzone'), $('#video-file'), selectVideo); $('#submit-video').addEventListener('click', submitVideo); $('#refresh-jobs').addEventListener('click', loadJobs);
    $('#jobs-list').addEventListener('click', e => { const cancel = e.target.closest('[data-cancel-job]'), del = e.target.closest('[data-delete-job]'); if (cancel) cancelJob(cancel.dataset.cancelJob); if (del) deleteJob(del.dataset.deleteJob); });
    $('#apply-filters').addEventListener('click', () => { state.recordsPage = 1; loadRecords(); }); $('#filter-q').addEventListener('keydown', e => { if (e.key === 'Enter') { state.recordsPage = 1; loadRecords(); } });
    $('#records-prev').addEventListener('click', () => { if (state.recordsPage > 1) { state.recordsPage--; loadRecords(); } }); $('#records-next').addEventListener('click', () => { if (state.recordsPage * 15 < state.recordsTotal) { state.recordsPage++; loadRecords(); } });
    $('#records-rows').addEventListener('click', e => { const btn = e.target.closest('[data-record-id]'); if (btn) showRecord(btn.dataset.recordId); });
    $('#apply-analytics').addEventListener('click', loadAnalytics); $('#timeseries-bucket').addEventListener('change', loadAnalytics);
    $('#close-modal').addEventListener('click', () => $('#record-modal').hidden = true); $('#record-modal').addEventListener('click', e => { if (e.target === $('#record-modal')) $('#record-modal').hidden = true; }); document.addEventListener('keydown', e => { if (e.key === 'Escape') $('#record-modal').hidden = true; });
    loadDashboard(); state.dashboardTimer = setInterval(() => { if (state.page === 'dashboard') loadDashboard(); }, 15000); state.liveTimer = setInterval(pollLive, 1500); state.jobTimer = setInterval(() => { if (state.page === 'video') loadJobs(); }, 5000); pollLive();
  }
  document.addEventListener('DOMContentLoaded', init);
})();
