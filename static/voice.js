let active;

export async function bookingTool(item, api, showReview, isActive) {
  const args = JSON.parse(item.arguments);
  if (item.name === "availability") {
    if (typeof args.date !== "string") throw new Error("Date required.");
    const data = await api("calendar", {date: args.date});
    const format = new Intl.DateTimeFormat("en-GB", {
      timeZone: data.timezone, dateStyle: "full", timeStyle: "long",
    });
    return {slots: data.slots.map(slot => ({id: slot, time: format.format(new Date(slot))}))};
  }
  if (item.name === "review") {
    const review = await api("review", {slot: args.slot, name: args.name});
    if (isActive()) showReview(review);
    return {status: "review_ready", instruction: "Ask the caller to confirm on screen."};
  }
  return {error: "Unsupported voice tool."};
}

export async function toggleVoice({api, showReview, status, button, audio}) {
  if (active) {
    active.close();
    status("Voice ended. You can continue in the calendar.");
    return;
  }
  if (!window.confirm("Voice sends microphone audio to OpenAI. Continue? You can also book using the calendar.")) return;
  const call = {seen: new Set(), queue: Promise.resolve()};
  active = call;
  const close = () => {
    if (active !== call) return;
    active = null;
    clearTimeout(call.timer);
    call.stream?.getTracks().forEach(track => track.stop());
    call.peer?.close();
    audio.srcObject = null;
    button.textContent = "Find a time by voice";
    window.removeEventListener("pagehide", close);
  };
  call.close = close;
  window.addEventListener("pagehide", close);
  const fail = () => {
    if (active !== call) return;
    close();
    status("Voice is unavailable. Continue using the calendar.");
  };
  button.textContent = "End voice";
  status("Connecting voice…");
  call.timer = setTimeout(fail, 30000);
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    if (active !== call) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    call.stream = stream;
    const peer = call.peer = new RTCPeerConnection();
    for (const track of stream.getTracks()) peer.addTrack(track, stream);
    peer.ontrack = event => {
      audio.srcObject = event.streams[0] || new MediaStream([event.track]);
      audio.play().catch(fail);
    };
    peer.onconnectionstatechange = () => {
      if (["failed", "disconnected"].includes(peer.connectionState)) fail();
    };
    const dc = peer.createDataChannel("oai-events");
    dc.onclose = fail;
    dc.onerror = fail;
    dc.onmessage = ({data}) => {
      if (active !== call) return;
      let event;
      try { event = JSON.parse(data); } catch { fail(); return; }
      if (event.type === "session.started") {
        clearTimeout(call.timer);
        status("Voice connected.");
      }
      if (event.type === "error" || event.event?.type === "response.failed") fail();
      const item = event.event?.item;
      if (event.type !== "response.event" || event.event.type !== "response.output_item.done" ||
          item?.type !== "function_call" || call.seen.has(item.call_id)) return;
      call.seen.add(item.call_id);
      call.queue = call.queue.then(async () => {
        if (active !== call) return;
        const output = await bookingTool(item, api, showReview, () => active === call)
          .catch(() => ({error: "Could not prepare that request. Try the calendar."}));
        if (active !== call || dc.readyState !== "open") return;
        dc.send(JSON.stringify({type: "response.item.create", item: {
          type: "function_call_output", call_id: item.call_id, output: JSON.stringify(output),
        }}));
        dc.send(JSON.stringify({type: "response.create"}));
      }).catch(fail);
    };
    await peer.setLocalDescription(await peer.createOffer());
    if (peer.iceGatheringState !== "complete") {
      await new Promise(resolve => {
        const done = () => {
          clearTimeout(timer);
          peer.removeEventListener("icegatheringstatechange", check);
          resolve();
        };
        const check = () => { if (peer.iceGatheringState === "complete") done(); };
        const timer = setTimeout(done, 2500);
        peer.addEventListener("icegatheringstatechange", check);
        check();
      });
    }
    if (active !== call) return;
    const {sdp} = await api("voice", {sdp: peer.localDescription.sdp});
    if (active === call) await peer.setRemoteDescription({type: "answer", sdp});
  } catch {
    fail();
  }
}
