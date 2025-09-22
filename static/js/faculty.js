// static/js/faculty.js
(() => {
  const signalingUrl = 'http://localhost:3001';
  const socket = io(signalingUrl);
  let pc = null;
  let localStream = null;

  const startBtn = document.getElementById('startClass');
  const stopBtn = document.getElementById('stopClass');
  const classStatus = document.getElementById('classStatus');
  const classIdInput = document.getElementById('classId');
  const micToggle = document.getElementById('micToggle');

  const uploadForm = document.getElementById('uploadFormFaculty');
  const uploadStatus = document.getElementById('uploadStatusFaculty');
  const lessonsList = document.getElementById('lessonsListFaculty');

  function setLiveState(on) {
    startBtn.disabled = on;
    stopBtn.disabled = !on;
    classStatus.innerText = on ? 'Live' : 'Not live';
  }

  async function createPeerConnection(roomId) {
    pc = new RTCPeerConnection({ iceServers: [{ urls: 'stun:stun.l.google.com:19302' }] });
    try {
      localStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      console.warn('Mic access failed', err);
      localStream = null;
    }
    if (localStream) localStream.getTracks().forEach(t => pc.addTrack(t, localStream));
    pc.onicecandidate = (e) => {
      if (e.candidate) socket.emit('signal', { roomId, data: { type: 'ice', candidate: e.candidate }});
    };
    socket.on('signal', async ({ data }) => {
      if (!pc) return;
      if (data.type === 'answer') { await pc.setRemoteDescription(new RTCSessionDescription(data)); }
      else if (data.type === 'ice') { try { await pc.addIceCandidate(new RTCIceCandidate(data.candidate)); } catch(e){console.warn(e);} }
    });
    return pc;
  }

  startBtn && startBtn.addEventListener('click', async () => {
    const roomId = classIdInput.value || 'class1';
    socket.emit('join-room', { roomId, userType: 'faculty', userId: 'faculty-' + Date.now() });
    await createPeerConnection(roomId);
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    socket.emit('signal', { roomId, data: offer });
    setLiveState(true);
  });

  stopBtn && stopBtn.addEventListener('click', () => {
    const roomId = classIdInput.value || 'class1';
    if (localStream) localStream.getTracks().forEach(t => t.stop());
    if (pc) { pc.close(); pc = null; }
    socket.emit('leave-room', { roomId });
    setLiveState(false);
  });

  if (uploadForm) {
    uploadForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      uploadStatus.innerText = 'Uploading...';
      const fd = new FormData(uploadForm);
      try {
        const res = await fetch('/upload', { method: 'POST', body: fd });
        const j = await res.json();
        if (j.ok) uploadStatus.innerText = `Uploaded OK — lectureId: ${j.lectureId}`;
        else uploadStatus.innerText = `Upload failed: ${j.error || 'unknown'}`;
        loadLessons();
      } catch (err) {
        uploadStatus.innerText = `Upload error: ${err.message}`;
      }
    });
  }

  async function loadLessons() {
    if (!lessonsList) return;
    lessonsList.innerHTML = '<li class="text-sm text-black/60 dark:text-white/60">Loading lessons...</li>';
    try {
      const res = await fetch('/api/lectures');
      const arr = await res.json();
      lessonsList.innerHTML = '';
      if (!arr.length) lessonsList.innerHTML = '<li class="text-sm text-black/60 dark:text-white/60">No lessons yet</li>';
      for (const lec of arr) {
        const li = document.createElement('li');
        li.className = 'flex items-center justify-between';
        li.innerHTML = `<div><div class="font-medium text-black dark:text-white">${lec.title}</div>
                        <div class="text-sm text-black/60 dark:text-white/60">${lec.id}</div></div>
                        <div class="flex gap-2"><a class="text-sm text-primary" href="${lec.metadataUrl}" target="_blank">metadata</a>
                        <a class="text-sm text-primary" href="${lec.downloadUrl}">download</a></div>`;
        lessonsList.appendChild(li);
      }
    } catch (err) {
      lessonsList.innerHTML = '<li class="text-sm text-black/60 dark:text-white/60">Error loading lessons</li>';
    }
  }

  loadLessons();
  setLiveState(false);
})();
