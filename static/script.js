let currentQrObjectUrl = null;

function setFeedback(id, message, type = '') {
    const el = document.getElementById(id);
    el.textContent = message;
    el.className = type ? `feedback ${type}` : 'feedback';
}

function updateExportLink(eventId) {
    const exportLink = document.getElementById('export-link');
    const query = eventId ? `?event_id=${encodeURIComponent(eventId)}` : '';
    exportLink.href = `/attendance/export${query}`;
}

async function generateQRCode(event) {
    event.preventDefault();
    const eventId = document.getElementById('event-id').value.trim();
    const ttlMinutes = Number(document.getElementById('ttl-minutes').value || 0);
    if (!eventId) {
        setFeedback('qr-feedback', '이벤트 ID를 입력하세요.', 'error');
        return;
    }

    setFeedback('qr-feedback', 'QR 코드를 생성하는 중...');
    try {
        const response = await fetch('/generate_qr', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ event_id: eventId, ttl_minutes: ttlMinutes }),
        });

        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            setFeedback('qr-feedback', err.message || 'QR 코드 생성에 실패했습니다.', 'error');
            return;
        }

        const checkinUrl = response.headers.get('X-Checkin-Url');
        const blob = await response.blob();
        if (currentQrObjectUrl) {
            URL.revokeObjectURL(currentQrObjectUrl);
        }
        currentQrObjectUrl = URL.createObjectURL(blob);

        const qrCode = document.getElementById('qr-code');
        qrCode.innerHTML = '';
        const img = document.createElement('img');
        img.src = currentQrObjectUrl;
        img.alt = `${eventId} 출석 QR 코드`;
        qrCode.appendChild(img);

        const downloadLink = document.getElementById('download-link');
        downloadLink.href = currentQrObjectUrl;
        downloadLink.download = `qr_${eventId}.png`;

        const checkinLink = document.getElementById('checkin-link');
        if (checkinUrl) {
            checkinLink.href = checkinUrl;
            checkinLink.hidden = false;
        } else {
            checkinLink.hidden = true;
        }

        document.getElementById('qr-actions').hidden = false;
        document.getElementById('filter-event-id').value = eventId;
        updateExportLink(eventId);
        setFeedback('qr-feedback', 'QR 코드가 생성되었습니다.', 'success');
        await fetchAttendance();
    } catch (error) {
        console.error('Error:', error);
        setFeedback('qr-feedback', '서버와 통신 중 오류가 발생했습니다.', 'error');
    }
}

async function fetchEventsSummary() {
    try {
        const response = await fetch('/events');
        if (!response.ok) return;
        const events = await response.json();
        const container = document.getElementById('events-summary');
        container.innerHTML = '';

        events.forEach((ev) => {
            const chip = document.createElement('button');
            chip.type = 'button';
            chip.className = 'chip';
            chip.textContent = `${ev.event_id} (${ev.count})`;
            chip.addEventListener('click', () => {
                document.getElementById('filter-event-id').value = ev.event_id;
                fetchAttendance();
            });
            container.appendChild(chip);
        });
    } catch (error) {
        console.error('Error loading events:', error);
    }
}

async function deleteRecord(id) {
    try {
        const response = await fetch(`/attendance/${id}`, { method: 'DELETE' });
        if (!response.ok) {
            setFeedback('attendance-feedback', '삭제에 실패했습니다.', 'error');
            return;
        }
        setFeedback('attendance-feedback', '출석 기록을 삭제했습니다.', 'success');
        await fetchAttendance();
    } catch (error) {
        console.error('Error deleting record:', error);
        setFeedback('attendance-feedback', '삭제 요청 중 오류가 발생했습니다.', 'error');
    }
}

async function fetchAttendance() {
    const eventId = document.getElementById('filter-event-id').value.trim();
    updateExportLink(eventId);
    const query = eventId ? `?event_id=${encodeURIComponent(eventId)}` : '';

    try {
        const response = await fetch(`/attendance${query}`);
        if (!response.ok) {
            setFeedback('attendance-feedback', '출석 데이터를 불러오지 못했습니다.', 'error');
            return;
        }

        const data = await response.json();
        document.getElementById('attendance-count').textContent = String(data.count);

        const list = document.getElementById('attendance-list');
        list.innerHTML = '';

        if (!data.records.length) {
            const empty = document.createElement('li');
            empty.className = 'empty';
            empty.textContent = '아직 출석 기록이 없습니다.';
            list.appendChild(empty);
        } else {
            data.records.forEach((item) => {
                const li = document.createElement('li');
                li.className = 'attendance-item';

                const info = document.createElement('div');
                const mainText = document.createElement('strong');
                mainText.textContent = item.attendee;
                const meta = document.createElement('div');
                meta.className = 'meta';
                meta.textContent = `${item.event_id} · ${item.checked_in_at.replace('T', ' ')}`;
                info.appendChild(mainText);
                info.appendChild(meta);

                const delBtn = document.createElement('button');
                delBtn.type = 'button';
                delBtn.className = 'danger small';
                delBtn.textContent = '삭제';
                delBtn.addEventListener('click', () => deleteRecord(item.id));

                li.appendChild(info);
                li.appendChild(delBtn);
                list.appendChild(li);
            });
        }

        await fetchEventsSummary();
    } catch (error) {
        console.error('Error:', error);
        setFeedback('attendance-feedback', '서버와 통신 중 오류가 발생했습니다.', 'error');
    }
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('qr-form').addEventListener('submit', generateQRCode);
    document.getElementById('refresh-btn').addEventListener('click', fetchAttendance);
    document.getElementById('filter-btn').addEventListener('click', fetchAttendance);
    document.getElementById('filter-event-id').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') fetchAttendance();
    });
    fetchAttendance();
});
