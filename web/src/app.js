(() => {
  const $ = (id) => document.getElementById(id);
  const input = $('input'), send = $('send'), messages = $('messages'), welcome = $('welcome'), typing = $('typing'), chat = $('chat');
  const voiceButton = $('voice-btn'), speakReplies = $('speak-replies');
  const inputLanguage = $('stt-language'), replyVoice = $('tts-voice'), replyRate = $('tts-rate');
  const savedRate = localStorage.getItem('mate-reply-rate');
  if ([...replyRate.options].some(option => option.value === savedRate)) replyRate.value = savedRate;
  replyRate.addEventListener('change', () => localStorage.setItem('mate-reply-rate', replyRate.value));
  const savedLanguage = localStorage.getItem('mate-input-language');
  if ([...inputLanguage.options].some(option => option.value === savedLanguage)) inputLanguage.value = savedLanguage;
  inputLanguage.addEventListener('change', () => localStorage.setItem('mate-input-language', inputLanguage.value));
  const requestedSession = new URLSearchParams(location.search).get('session');
  const sessionId = requestedSession && /^[a-zA-Z0-9_-]{1,100}$/.test(requestedSession)
    ? requestedSession
    : (localStorage.getItem('mate-session') || (crypto.randomUUID ? crypto.randomUUID() : String(Date.now())));
  localStorage.setItem('mate-session', sessionId);
  let busy = false;
  let serverReachable = false;
  let modelReachable = false;
  let recorder = null;
  let recordingStream = null;
  let audioChunks = [];

  function syncControls() {
    send.disabled = busy || !serverReachable || !modelReachable;
    voiceButton.disabled = !serverReachable || !modelReachable || (busy && recorder?.state !== 'recording');
  }
  syncControls();

  function scrollBottom() { chat.scrollTop = chat.scrollHeight; }
  function cleanAssistantText(text) {
    return String(text)
      .replace(/^#{1,6}\s*/gm, '')
      .replace(/\*\*(.+?)\*\*/gs, '$1')
      .replace(/__(.+?)__/gs, '$1');
  }

  function addResponseTiming(bubble, streamState) {
    if (streamState.timingAdded) return;
    streamState.timingAdded = true;
    const elapsed = (performance.now() - streamState.startedAt) / 1000;
    const first = streamState.firstTokenMs === null ? '—' : `${(streamState.firstTokenMs / 1000).toFixed(1)}s`;
    const timing = document.createElement('small');
    timing.className = 'response-timing';
    timing.textContent = `First token ${first} · Total ${elapsed.toFixed(1)}s`;
    bubble.appendChild(timing);
  }

  function refreshReplyVoices() {
    if (!('speechSynthesis' in window) || !replyVoice) return;
    const saved = localStorage.getItem('mate-reply-voice') || '';
    const options = [new Option('System voice', '')];
    window.speechSynthesis.getVoices()
      .sort((a, b) => `${a.lang} ${a.name}`.localeCompare(`${b.lang} ${b.name}`))
      .forEach((voice) => options.push(new Option(`${voice.name} · ${voice.lang}`, voice.name)));
    replyVoice.replaceChildren(...options);
    replyVoice.value = options.some(option => option.value === saved) ? saved : '';
  }
  refreshReplyVoices();
  if ('speechSynthesis' in window) window.speechSynthesis.addEventListener('voiceschanged', refreshReplyVoices);
  replyVoice.addEventListener('change', () => localStorage.setItem('mate-reply-voice', replyVoice.value));

  function speakReply(text) {
    if (!speakReplies.checked || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleanAssistantText(text));
    utterance.rate = Number(replyRate.value) || 1;
    const selectedVoice = window.speechSynthesis.getVoices().find(voice => voice.name === replyVoice.value);
    if (selectedVoice) {
      utterance.voice = selectedVoice;
      utterance.lang = selectedVoice.lang;
    }
    window.speechSynthesis.speak(utterance);
  }

  async function finishVoiceCapture(blob) {
    voiceButton.disabled = true;
    voiceButton.textContent = 'Transcribing…';
    typing.classList.remove('hidden');
    const label = typing.querySelector('label'); if (label) label.textContent = 'Transcribing locally';
    try {
      const response = await fetch('/api/voice/transcribe', {
        method: 'POST',
        headers: {
          'Content-Type': blob.type.split(';')[0] || 'audio/webm',
          'X-Mate-Language': inputLanguage.value || 'auto',
        },
        body: blob,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
      const transcript = (data.text || '').trim();
      if (!transcript) throw new Error('No speech was detected');
      busy = false; syncControls();
      await sendText(transcript);
    } catch (err) {
      addMessage('assistant', `Voice input failed: ${err.message}`);
    } finally {
      recordingStream?.getTracks().forEach(track => track.stop());
      recordingStream = null; recorder = null; audioChunks = [];
      voiceButton.textContent = '🎙 Voice';
      voiceButton.classList.remove('recording'); voiceButton.setAttribute('aria-pressed', 'false');
      busy = false; syncControls(); typing.classList.add('hidden');
      const label = typing.querySelector('label'); if (label) label.textContent = 'Mate is thinking';
    }
  }

  async function toggleVoiceCapture() {
    if (recorder?.state === 'recording') {
      voiceButton.textContent = 'Transcribing…';
      recorder.stop();
      return;
    }
    if (busy) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      addMessage('assistant', 'Microphone recording is not supported in this browser. Try a current version of Chrome or Edge.');
      return;
    }
    try {
      recordingStream = await navigator.mediaDevices.getUserMedia({
        audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true},
      });
      const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4']
        .find(type => MediaRecorder.isTypeSupported(type));
      recorder = mimeType ? new MediaRecorder(recordingStream, {mimeType}) : new MediaRecorder(recordingStream);
      audioChunks = [];
      recorder.ondataavailable = event => { if (event.data.size) audioChunks.push(event.data); };
      recorder.onerror = () => addMessage('assistant', 'Microphone recording encountered an error.');
      recorder.onstop = () => {
        const blob = new Blob(audioChunks, {type: recorder?.mimeType || 'audio/webm'});
        recordingStream?.getTracks().forEach(track => track.stop());
        recordingStream = null;
        finishVoiceCapture(blob);
      };
      recorder.start();
      busy = true; syncControls(); typing.classList.remove('hidden');
      voiceButton.classList.add('recording'); voiceButton.textContent = 'Stop & send';
      voiceButton.setAttribute('aria-pressed', 'true');
      const label = typing.querySelector('label'); if (label) label.textContent = 'Recording · click Stop & send when finished';
    } catch (err) {
      recordingStream?.getTracks().forEach(track => track.stop());
      recordingStream = null; recorder = null;
      addMessage('assistant', `Could not access the microphone: ${err.message}`);
    }
  }

  function addApproval(bubble, pending) {
    const box = document.createElement('div'); box.className = 'approval';
    const prompt = document.createElement('p');
    const expiry = pending.expires_at ? new Date(pending.expires_at * 1000).toLocaleTimeString() : '';
    prompt.textContent = `Review the exact action before approving.${expiry ? ` This approval expires at ${expiry}.` : ''}`;
    const detail = document.createElement('pre'); detail.textContent = `${pending.tool}\n${JSON.stringify(pending.arguments, null, 2)}`;
    const yes = document.createElement('button'); yes.textContent = 'Approve action'; yes.onclick = () => resolveApproval(pending.id, true, box);
    const no = document.createElement('button'); no.className = 'reject'; no.textContent = 'Reject'; no.onclick = () => resolveApproval(pending.id, false, box);
    box.append(prompt, detail, yes, no); bubble.appendChild(box); scrollBottom();
  }

  function addMessage(role, text, pending = null) {
    welcome.classList.add('hidden');
    const row = document.createElement('div'); row.className = `message ${role}`;
    const avatar = document.createElement('div'); avatar.className = 'msg-avatar'; avatar.textContent = role === 'user' ? 'RQ' : 'M';
    const bubble = document.createElement('div'); bubble.className = 'bubble'; bubble.textContent = role === 'assistant' ? cleanAssistantText(text) : text;
    row.append(avatar, bubble); messages.appendChild(row);
    if (pending) addApproval(bubble, pending);
    scrollBottom();
    return {row, bubble};
  }

  function handleStreamEvent(event, assistant, streamState) {
    if (event.type === 'token') {
      if (streamState.firstTokenMs === null) streamState.firstTokenMs = performance.now() - streamState.startedAt;
      if (!streamState.textNode) {
        streamState.textNode = document.createTextNode('');
        assistant.bubble.appendChild(streamState.textNode);
      }
      streamState.rawText += event.token || '';
      streamState.textNode.textContent = cleanAssistantText(streamState.rawText);
      streamState.rendered = true;
      scrollBottom();
    } else if (event.type === 'status') {
      const label = typing.querySelector('label');
      if (label) label.textContent = event.message || 'Mate is working';
    } else if (event.type === 'approval') {
      streamState.pendingApproval = true;
      typing.classList.add('hidden');
      addApproval(assistant.bubble, event.approval);
    } else if (event.type === 'done') {
      if (!streamState.rendered && event.reply) {
        streamState.rawText = event.reply;
        streamState.textNode = document.createTextNode(cleanAssistantText(streamState.rawText));
        assistant.bubble.appendChild(streamState.textNode);
        streamState.rendered = true;
      }
      addResponseTiming(assistant.bubble, streamState);
      if (event.reply) speakReply(event.reply);
    } else if (event.type === 'error') {
      throw new Error(event.message || 'Streaming request failed');
    }
  }

  async function sendText(text = input.value) {
    text = text.trim(); if (!text || busy) return;
    if (!serverReachable || !modelReachable) {
      addMessage('assistant', 'MATE is offline. Start its server and Ollama before sending a command.');
      return;
    }
    busy = true; syncControls(); input.value = ''; input.style.height = 'auto';
    addMessage('user', text);
    const assistant = addMessage('assistant', '');
    const streamState = {textNode: null, rawText: '', rendered: false, pendingApproval: false, startedAt: performance.now(), firstTokenMs: null, timingAdded: false};
    typing.classList.remove('hidden'); scrollBottom();
    try {
      const res = await fetch('/api/chat/stream', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({message: text, session_id: sessionId}),
      });
      if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`);
      if (!res.body) throw new Error('This browser does not support streaming responses');
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const {value, done} = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), {stream: !done});
        let boundary;
        while ((boundary = buffer.indexOf('\n\n')) !== -1) {
          const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2);
          const data = frame.split('\n')
            .filter(line => line.startsWith('data:'))
            .map(line => line.slice(5).trim())
            .join('\n');
          if (data) handleStreamEvent(JSON.parse(data), assistant, streamState);
        }
        if (done) break;
      }
      if (buffer.trim()) {
        const data = buffer.split('\n')
          .filter(line => line.startsWith('data:'))
          .map(line => line.slice(5).trim())
          .join('\n');
        if (data) handleStreamEvent(JSON.parse(data), assistant, streamState);
      }
    } catch (err) {
      const message = `I couldn't reach my local brain. ${err.message}\n\nMake sure Ollama is running, then try again.`;
      const suffix = streamState.rendered ? `\n\n${message}` : message;
      if (!streamState.textNode) {
        streamState.textNode = document.createTextNode('');
        assistant.bubble.appendChild(streamState.textNode);
      }
      streamState.rawText += suffix;
      streamState.textNode.textContent = cleanAssistantText(streamState.rawText);
      scrollBottom();
    } finally {
      if (!streamState.pendingApproval) typing.classList.add('hidden');
      const label = typing.querySelector('label'); if (label) label.textContent = 'Mate is thinking';
      busy = false; syncControls(); input.focus();
    }
  }

  async function resolveApproval(id, approve, box) {
    const route = approve ? '/api/approve' : '/api/reject';
    const buttons = [...box.querySelectorAll('button')]; buttons.forEach(button => {button.disabled = true;});
    try {
      const res = await fetch(route, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({approval_id: id}),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      if (data.ok === false) throw new Error(data.message || 'Approval could not be completed.');
      const p = document.createElement('p');
      p.textContent = approve ? `Approved · ${data.tool || 'action'} was attempted.` : 'Rejected · action was not run.';
      box.replaceChildren(p);
      if (approve && data.continuation?.reply) addMessage('assistant', data.continuation.reply, data.continuation.pending_approval);
    } catch (err) {
      const p = document.createElement('p'); p.textContent = `Approval not completed: ${err.message}`;
      box.replaceChildren(p);
    }
  }

  $('send').addEventListener('click', () => sendText());
  voiceButton.addEventListener('click', toggleVoiceCapture);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) {e.preventDefault(); sendText();} });
  input.addEventListener('input', () => {input.style.height='auto'; input.style.height=Math.min(input.scrollHeight,160)+'px';});
  document.querySelectorAll('.suggestion').forEach((b) => b.addEventListener('click', () => sendText(b.dataset.prompt)));
  $('new-chat').onclick = () => {
    localStorage.removeItem('mate-session');
    const url = new URL(location.href); url.searchParams.delete('session'); location.assign(url);
  };
  function selectDataTab(tab) {
    const showingActivity = tab === 'activity';
    $('memories-tab').classList.toggle('active', !showingActivity);
    $('activity-tab').classList.toggle('active', showingActivity);
    $('data-title').textContent = showingActivity ? 'Recent actions' : 'What Mate remembers';
    $('data-foot').textContent = showingActivity
      ? 'Only tool names and approval outcomes are kept here; prompts, arguments, and results are not logged.'
      : "Saved locally in MATE's SQLite database.";
    if (showingActivity) void loadActivity(); else void loadMemories();
  }
  async function loadMemories() {
    const list = $('memory-list'); list.textContent = 'Loading…';
    try {
      const response = await fetch('/api/memories');
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json(); list.replaceChildren();
      if (!data.facts.length) {list.textContent='No saved memories yet. Ask Mate to remember a specific fact.'; return;}
      data.facts.forEach((f) => {const item=document.createElement('div');item.className='memory-item';const p=document.createElement('p');p.textContent=f.fact;const small=document.createElement('small');small.textContent=`${f.category} · ${new Date(f.created_at).toLocaleDateString()}`;item.append(p,small);list.append(item);});
    } catch (_) {list.textContent='Could not load memories.';}
  }
  async function loadActivity() {
    const list = $('memory-list'); list.textContent = 'Loading…';
    try {
      const response = await fetch(`/api/activity/${encodeURIComponent(sessionId)}`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json(); list.replaceChildren();
      if (!data.events.length) {list.textContent='No tool or approval activity in this conversation yet.'; return;}
      const labels = {
        approval_requested: 'Approval requested', approval_approved: 'Approval granted',
        approval_rejected: 'Approval rejected', approval_expired: 'Approval expired',
        tool_started: 'Action started', tool_succeeded: 'Action completed', tool_failed: 'Action failed',
      };
      data.events.slice().reverse().forEach((event) => {
        const item = document.createElement('div'); item.className = 'memory-item';
        const p = document.createElement('p');
        p.textContent = `${labels[event.event] || 'Activity'}${event.tool_name ? ` · ${event.tool_name}` : ''}`;
        const small = document.createElement('small');
        const when = new Date(event.created_at);
        small.textContent = Number.isNaN(when.getTime()) ? 'Local activity' : when.toLocaleString();
        item.append(p, small); list.append(item);
      });
    } catch (_) {list.textContent='Could not load recent actions.';}
  }
  function openMemories() {
    $('modal').classList.remove('hidden');
    selectDataTab('memories');
  }
  $('memories-tab').onclick = () => selectDataTab('memories');
  $('activity-tab').onclick = () => selectDataTab('activity');
  $('memory-btn').onclick = openMemories;
  $('memory-btn-top').onclick = openMemories;
  $('close-modal').onclick = () => $('modal').classList.add('hidden');
  $('modal').onclick = (e) => {if(e.target === $('modal')) $('modal').classList.add('hidden');};
  async function checkHealth() {
    try {
      const response = await fetch('/api/health');
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const health = await response.json();
      serverReachable = true;
      modelReachable = Boolean(health.ollama?.ok);
      $('pulse').classList.toggle('online', modelReachable);
      $('brain-status').textContent = modelReachable ? 'Local brain online' : 'Ollama not running';
      $('model-status').textContent = modelReachable
        ? (health.ollama.models.slice(0, 2).join(' · ') || 'Ollama ready')
        : 'Start Ollama to chat';
    } catch (_) {
      serverReachable = false; modelReachable = false;
      $('pulse').classList.remove('online');
      $('brain-status').textContent = 'Server unavailable';
      $('model-status').textContent = 'Start MATE server to chat';
    }
    syncControls();
  }
  checkHealth(); setInterval(checkHealth,15000);
  fetch(`/api/history/${encodeURIComponent(sessionId)}`).then(r=>r.json()).then(d=>{
    if (!d.messages?.length) return;
    welcome.classList.add('hidden');
    d.messages.forEach(m=>{if(m.role==='user'||m.role==='assistant') addMessage(m.role,m.content);});
  }).catch(()=>{});
})();
