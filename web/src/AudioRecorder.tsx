import { useEffect, useRef, useState } from "react";
import { Alert, Button, Space } from "antd";
import { AudioOutlined, StopOutlined } from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import { api } from "./api";
import { openMicrophone, pcmWav, type MicrophoneCapture } from "./audioCapture";

type Recording = {
  controller: AbortController;
  capture?: MicrophoneCapture;
  timer?: ReturnType<typeof setTimeout>;
  chunks: Float32Array[];
  pending: Float32Array[];
  samples: number;
  total: number;
  queue: File[];
  processing: boolean;
  stopping: boolean;
  stopped: boolean;
  text: string[];
};

export function AudioRecorder({
  model,
  file,
  language,
  disabled,
  onFile,
  onTranscript,
  onActiveChange,
}: {
  model?: string;
  file: File | null;
  language?: string;
  disabled: boolean;
  onFile: (file: File | null) => void;
  onTranscript?: (text: string) => void;
  onActiveChange: (active: boolean) => void;
}) {
  const { t } = useTranslation();
  const maxSeconds = model ? 60 : 15;
  const current = useRef<Recording | null>(null);
  const [phase, setPhase] = useState<
    "idle" | "starting" | "recording" | "finishing"
  >("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const [previewURL, setPreviewURL] = useState("");
  useEffect(() => {
    if (disabled) setError("");
  }, [disabled]);
  useEffect(() => {
    if (!file) {
      setPreviewURL("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewURL(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(
    () => () => {
      clearTimeout(current.current?.timer);
      current.current?.controller.abort();
      current.current = null;
    },
    [],
  );
  const valid = (session: Recording) =>
    current.current === session && !session.controller.signal.aborted;
  const finish = (session: Recording) => {
    if (!valid(session)) return;
    clearTimeout(session.timer);
    current.current = null;
    setPhase("idle");
    onActiveChange(false);
  };
  const save = (session: Recording) => {
    if (!session.total || !session.capture) return;
    const file = pcmWav(session.chunks, session.capture.sampleRate);
    onFile(file);
  };
  const process = async (session: Recording) => {
    if (!model || session.processing || !valid(session)) return;
    session.processing = true;
    try {
      while (session.queue.length && valid(session)) {
        const body = new FormData();
        body.append("model", model);
        body.append("file", session.queue.shift()!);
        if (language) body.append("language", language);
        const result = await api<{ text: string }>("/v1/audio/transcriptions", {
          method: "POST",
          body,
          signal: session.controller.signal,
        });
        if (!valid(session)) return;
        session.text.push(result.text);
        onTranscript?.(session.text.filter(Boolean).join("\n"));
      }
    } catch (e) {
      if (valid(session)) {
        session.capture?.dispose();
        save(session);
        setError(
          t("recordingRecognitionFailed", { message: (e as Error).message }),
        );
        finish(session);
        session.controller.abort();
      }
    } finally {
      session.processing = false;
      if (session.stopped && !session.queue.length) finish(session);
    }
  };
  const enqueue = (session: Recording) => {
    if (!model || !session.samples || !session.capture) return;
    session.queue.push(pcmWav(session.pending, session.capture.sampleRate));
    session.pending = [];
    session.samples = 0;
    void process(session);
  };
  const stop = async (session: Recording) => {
    if (!valid(session) || session.stopping) return;
    session.stopping = true;
    clearTimeout(session.timer);
    setPhase("finishing");
    await session.capture?.stop();
    if (!valid(session)) return;
    session.stopped = true;
    if (!session.total) {
      setError(t("recordingEmpty"));
      finish(session);
      return;
    }
    save(session);
    enqueue(session);
    if (!session.processing && !session.queue.length) finish(session);
  };
  const cancel = () => {
    const session = current.current;
    if (!session) return;
    finish(session);
    session.controller.abort();
  };
  const start = async () => {
    if (current.current || disabled) return;
    setError("");
    if (
      !window.isSecureContext ||
      !navigator.mediaDevices?.getUserMedia ||
      !window.AudioContext ||
      !window.AudioWorkletNode
    ) {
      setError(t("recordingUnsupported"));
      return;
    }
    const session: Recording = {
      controller: new AbortController(),
      chunks: [],
      pending: [],
      samples: 0,
      total: 0,
      queue: [],
      processing: false,
      stopping: false,
      stopped: false,
      text: [],
    };
    current.current = session;
    setPhase("starting");
    setSeconds(0);
    onActiveChange(true);
    try {
      session.capture = await openMicrophone(
        session.controller.signal,
        (samples) => {
          if (!valid(session) || !session.capture) return;
          const rate = session.capture.sampleRate;
          const remaining = rate * maxSeconds - session.total;
          if (remaining <= 0) return;
          const chunk = samples.slice(0, remaining);
          session.chunks.push(chunk);
          session.total += chunk.length;
          setSeconds(Math.floor(session.total / rate));
          if (model) {
            session.pending.push(chunk);
            session.samples += chunk.length;
            if (!session.stopping && session.samples >= rate * 5)
              enqueue(session);
          }
          if (session.total >= rate * maxSeconds) void stop(session);
        },
        () => {
          if (valid(session)) {
            setError(t("recordingInterrupted"));
            void stop(session);
          }
        },
      );
      if (!valid(session)) {
        session.capture.dispose();
        return;
      }
      onFile(null);
      onTranscript?.("");
      setPhase("recording");
      session.timer = setTimeout(() => void stop(session), maxSeconds * 1000);
    } catch (e) {
      if (!valid(session)) return;
      const name = (e as Error).name;
      setError(
        t(
          name === "NotAllowedError" || name === "SecurityError"
            ? "recordingDenied"
            : name === "NotFoundError"
              ? "recordingNoDevice"
              : "recordingFailed",
        ),
      );
      finish(session);
    }
  };
  return (
    <div className="audio-recorder">
      <p className="recording-hint">
        {t(model ? "recordingHint" : "pronunciationRecordingHint")}
      </p>
      <Space wrap>
        {phase === "idle" ? (
          <Button
            icon={<AudioOutlined aria-hidden="true" />}
            disabled={disabled}
            onClick={() => void start()}
          >
            {t(model ? "startRecording" : "pronunciationStartRecording")}
          </Button>
        ) : (
          <>
            <Button
              danger
              icon={<StopOutlined aria-hidden="true" />}
              disabled={phase !== "recording"}
              loading={phase === "finishing"}
              onClick={() => current.current && void stop(current.current)}
            >
              {t(model ? "stopRecording" : "pronunciationStopRecording")}
            </Button>
            <Button onClick={cancel}>{t("cancelRecording")}</Button>
          </>
        )}
        <span role="status">
          {phase !== "idle" &&
            t(
              phase === "starting"
                ? "recordingStarting"
                : phase === "finishing"
                  ? model
                    ? "recordingFinishing"
                    : "pronunciationRecordingFinishing"
                  : "recordingProgress",
              { seconds },
            )}
        </span>
      </Space>
      {error && <Alert type="error" showIcon message={error} />}
      {previewURL && (
        <audio controls src={previewURL} aria-label={t("recordingPreview")} />
      )}
    </div>
  );
}
