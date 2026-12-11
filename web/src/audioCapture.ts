// Capture PCM directly: MediaRecorder's WebM/MP4 output is not accepted by ASR.
const processorSource = `
class DockRecorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frames = [];
    this.size = 0;
    this.stopped = false;
    this.port.onmessage = () => {
      this.stopped = true;
      this.flush();
      this.port.postMessage(null);
    };
  }
  flush() {
    if (!this.size) return;
    const samples = new Float32Array(this.size);
    let offset = 0;
    for (const frame of this.frames) {
      samples.set(frame, offset);
      offset += frame.length;
    }
    this.frames = [];
    this.size = 0;
    this.port.postMessage(samples, [samples.buffer]);
  }
  process(inputs) {
    if (this.stopped) return false;
    const channels = inputs[0];
    if (channels?.length) {
      const mono = new Float32Array(channels[0].length);
      for (const channel of channels)
        for (let i = 0; i < mono.length; i++) mono[i] += channel[i] / channels.length;
      this.frames.push(mono);
      this.size += mono.length;
      if (this.size >= 2048) this.flush();
    }
    return true;
  }
}
registerProcessor('dock-recorder', DockRecorder);
`;

export function pcmWav(chunks: Float32Array[], sampleRate: number): File {
  const length = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const buffer = new ArrayBuffer(44 + length * 2);
  const view = new DataView(buffer);
  const label = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i++)
      view.setUint8(offset + i, value.charCodeAt(i));
  };
  label(0, "RIFF");
  view.setUint32(4, 36 + length * 2, true);
  label(8, "WAVE");
  label(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  label(36, "data");
  view.setUint32(40, length * 2, true);
  let offset = 44;
  for (const chunk of chunks) {
    for (const value of chunk) {
      const sample = Math.max(-1, Math.min(1, value));
      view.setInt16(offset, sample * (sample < 0 ? 32768 : 32767), true);
      offset += 2;
    }
  }
  return new File([buffer], "recording.wav", { type: "audio/wav" });
}

export type MicrophoneCapture = {
  sampleRate: number;
  stop: () => Promise<void>;
  dispose: () => void;
};

export async function openMicrophone(
  signal: AbortSignal,
  onSamples: (samples: Float32Array) => void,
  onEnded: () => void,
): Promise<MicrophoneCapture> {
  const context = new AudioContext({ sampleRate: 16000 });
  let stream: MediaStream | undefined;
  let node: AudioWorkletNode | undefined;
  let source: MediaStreamAudioSourceNode | undefined;
  let finished: (() => void) | undefined;
  const dispose = () => {
    signal.removeEventListener("abort", dispose);
    if (node) {
      node.port.onmessage = null;
      node.onprocessorerror = null;
    }
    node?.disconnect();
    source?.disconnect();
    stream?.getTracks().forEach((track) => {
      track.onended = null;
      track.stop();
    });
    if (context.state !== "closed") void context.close().catch(() => {});
    finished?.();
  };
  signal.addEventListener("abort", dispose, { once: true });
  try {
    // Resume in the click gesture, before waiting for microphone permission.
    await context.resume();
    signal.throwIfAborted();
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    signal.throwIfAborted();
    const url = URL.createObjectURL(
      new Blob([processorSource], { type: "text/javascript" }),
    );
    try {
      await context.audioWorklet.addModule(url);
    } finally {
      URL.revokeObjectURL(url);
    }
    signal.throwIfAborted();
    node = new AudioWorkletNode(context, "dock-recorder");
    node.port.onmessage = (event: MessageEvent<Float32Array | null>) => {
      if (event.data) onSamples(event.data);
      else finished?.();
    };
    node.onprocessorerror = onEnded;
    stream.getAudioTracks().forEach((track) => (track.onended = onEnded));
    source = context.createMediaStreamSource(stream);
    source.connect(node);
    // The processor emits silence; microphone audio is never played back.
    node.connect(context.destination);
    return {
      sampleRate: context.sampleRate,
      dispose,
      stop: async () => {
        await new Promise<void>((resolve) => {
          const timeout = setTimeout(resolve, 500);
          finished = () => {
            clearTimeout(timeout);
            resolve();
          };
          node?.port.postMessage("stop");
        });
        dispose();
      },
    };
  } catch (error) {
    dispose();
    throw error;
  }
}
