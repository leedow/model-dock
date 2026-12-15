import { useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Radio,
  Select,
  Space,
  Upload,
} from "antd";
import { useTranslation } from "react-i18next";
import { AudioRecorder } from "../AudioRecorder";
import { api, json } from "../api";
import { FilePreview, Status } from "../components";
import type { Model, PronunciationResult, StoredFile, Task } from "../types";

export function SpeechPlayground({
  model,
  models,
  onModelChange,
  onRecordingChange,
}: {
  model: Model;
  models: Model[];
  onModelChange: (name: string) => void;
  onRecordingChange: (active: boolean) => void;
}) {
  const { t } = useTranslation();
  const [form] = Form.useForm();
  const language = Form.useWatch("language", form) as string | undefined;
  const [recording, setRecording] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [task, setTask] = useState<Task | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pronunciation = model.capability === "pronunciation";
  const english = pronunciation && language === "en";
  const needsAudio = pronunciation || model.capability === "asr";
  const active = task && ["queued", "running"].includes(task.status);
  const local = model.adapter.startsWith("local.");
  const cosy = model.adapter === "cosyvoice.tts";
  const zip = model.adapter === "zipvoice.tts";
  const configuredVoices = model.config.voices;
  const voices = Array.isArray(configuredVoices)
    ? configuredVoices.length
      ? (configuredVoices as string[])
      : ["alloy"]
    : configuredVoices && typeof configuredVoices === "object"
      ? Object.keys(configuredVoices)
      : model.adapter === "edge.tts"
        ? ["zh-CN-XiaoxiaoNeural", "zh-CN-YunxiNeural"]
        : zip || cosy
          ? ["alloy"]
          : ["zf_001"];
  useEffect(() => {
    if (!task || !["queued", "running"].includes(task.status)) return;
    let disposed = false;
    const timer = setInterval(() => {
      void api<Task>("/v1/tasks/" + task.id)
        .then((value) => {
          if (!disposed) setTask(value);
        })
        .catch((e) => {
          if (!disposed) setError(e.message);
        });
    }, 1000);
    return () => {
      disposed = true;
      clearInterval(timer);
    };
  }, [task]);
  const submit = async (values: Record<string, unknown>) => {
    setBusy(true);
    setError("");
    setTask(null);
    setTranscript("");
    try {
      let parameters = values;
      if (needsAudio) {
        if (!file) throw new Error(t("uploadHint"));
        const body = new FormData();
        body.append("file", file);
        const uploaded = await api<StoredFile>("/v1/files", {
          method: "POST",
          body,
        });
        parameters = { ...values, file_id: uploaded.id };
      }
      setTask(
        await api<Task>(
          "/v1/tasks",
          json("POST", {
            model: model.name,
            capability: model.capability,
            parameters,
          }),
        ),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="playground-grid">
      <Card title={t("config")}>
        <label className="field-label">{t("selectModel")}</label>
        <Select
          aria-label={t("selectModel")}
          value={model.name}
          disabled={busy || !!active || recording}
          onChange={onModelChange}
          style={{ width: "100%", marginBottom: 20 }}
          options={models.map((m) => ({ value: m.name, label: m.name }))}
        />
        {needsAudio && (
          <AudioRecorder
            model={pronunciation ? undefined : model.name}
            file={file}
            language={language}
            disabled={busy || !!active}
            onFile={(value) => {
              setFile(value);
              if (pronunciation) {
                setTask(null);
                setError("");
              }
            }}
            onTranscript={(text) => {
              setTranscript(text);
              setTask(null);
              setError("");
            }}
            onActiveChange={(value) => {
              setRecording(value);
              onRecordingChange(value);
            }}
          />
        )}
        <Form
          name={"speech-playground-" + model.id}
          form={form}
          layout="vertical"
          onFinish={submit}
          disabled={busy || !!active || recording}
        >
          {needsAudio ? (
            <>
              <Upload
                accept=".wav,audio/wav"
                maxCount={1}
                disabled={busy || !!active || recording}
                fileList={file ? [{ uid: "asr-input", name: file.name }] : []}
                beforeUpload={(value) => {
                  setFile(value);
                  if (pronunciation) setTask(null);
                  return false;
                }}
                onRemove={() => setFile(null)}
              >
                <Button>{t("uploadHint")}</Button>
              </Upload>
              {pronunciation ? (
                <>
                  <Form.Item
                    name="language"
                    label={t("pronunciationLanguage")}
                    initialValue="zh"
                  >
                    <Radio.Group
                      onChange={() => {
                        form.resetFields(["reference_text"]);
                        setTask(null);
                        setError("");
                      }}
                    >
                      <Radio.Button value="zh">
                        {t("pronunciationMandarin")}
                      </Radio.Button>
                      <Radio.Button value="en">
                        {t("pronunciationEnglish")}
                      </Radio.Button>
                    </Radio.Group>
                  </Form.Item>
                  <Form.Item
                    name="reference_text"
                    label={t(
                      english
                        ? "pronunciationEnglishReference"
                        : "pronunciationReference",
                    )}
                    rules={[
                      { required: true, message: t("required") },
                      english
                        ? {
                            pattern:
                              /^(?=.*[A-Za-z])[A-Za-z0-9 .,!?'"’‘“”:;()–—-]{1,200}$/u,
                            message: t("pronunciationEnglishInvalid"),
                          }
                        : {
                            pattern:
                              /^[\p{Unified_Ideograph}\uF900-\uFAFF\u{2F800}-\u{2FA1D}〇]{1,32}$/u,
                            message: t("pronunciationReferenceInvalid"),
                          },
                    ]}
                  >
                    <Input placeholder={english ? "Hello, world!" : "妈"} />
                  </Form.Item>
                </>
              ) : (
                <Form.Item name="language" label={t("language")}>
                  <Select
                    allowClear
                    options={(model.adapter.includes("paraformer")
                      ? ["zh"]
                      : model.adapter.includes("sensevoice")
                        ? ["auto", "zh", "en", "ja", "ko", "yue"]
                        : ["zh", "en", "ja", "ko", "yue"]
                    ).map((value) => ({ value, label: value }))}
                  />
                </Form.Item>
              )}
            </>
          ) : (
            <>
              <Form.Item
                name="input"
                label={t("speechText")}
                rules={[{ required: true }]}
              >
                <Input.TextArea maxLength={4096} rows={5} />
              </Form.Item>
              <Form.Item
                name="voice"
                label={t("voice")}
                initialValue={voices[0]}
              >
                <Select
                  options={voices.map((value) => ({
                    value,
                    label:
                      zip || (cosy && value === "alloy")
                        ? t("referenceVoice")
                        : value,
                  }))}
                />
              </Form.Item>
              <Form.Item
                name="response_format"
                label={t("responseFormat")}
                initialValue="wav"
              >
                <Select
                  options={(model.adapter === "edge.tts"
                    ? ["wav", "mp3"]
                    : ["wav"]
                  ).map((value) => ({ value, label: value }))}
                />
              </Form.Item>
              {!zip && !cosy && (
                <Form.Item name="speed" label={t("speed")} initialValue={1}>
                  <InputNumber min={0.25} max={4} step={0.25} />
                </Form.Item>
              )}
            </>
          )}
          <Button
            type="primary"
            htmlType="submit"
            loading={busy}
            disabled={recording || !!active || (needsAudio && !file)}
          >
            {t(pronunciation ? "pronunciationAssess" : "submitTask")}
          </Button>
        </Form>
      </Card>
      <Card title={model.name}>
        <Alert
          type="info"
          message={t(
            pronunciation
              ? english
                ? "pronunciationEnglishNotice"
                : "pronunciationNotice"
              : local
                ? "localSpeechNotice"
                : cosy
                  ? "cosySpeechNotice"
                  : model.adapter === "edge.tts"
                    ? "edgeSpeechNotice"
                    : "zipSpeechNotice",
            { device: model.device === "cpu" ? "CPU" : model.device },
          )}
        />
        {error && <Alert type="error" message={error} />}
        {transcript && (
          <p className="transcript" aria-live="polite">
            {transcript}
          </p>
        )}
        {task && (
          <Space direction="vertical" style={{ width: "100%", marginTop: 16 }}>
            <Status value={task.status} />
            <code>{task.id}</code>
            {task.error && <Alert type="error" message={task.error.message} />}
            {typeof task.result?.text === "string" && (
              <p className="transcript">{task.result.text}</p>
            )}
            {task.result?.engine === "pronunciada" && (
              <PronunciationAssessment
                result={task.result as PronunciationResult}
              />
            )}
            {((task.result?.files as StoredFile[]) || []).map((output) => (
              <FilePreview key={output.id} file={output} />
            ))}
            {active && (
              <Button
                onClick={() => {
                  void api<Task>(`/v1/tasks/${task.id}/cancel`, json("POST"))
                    .then(setTask)
                    .catch((e) => setError(e.message));
                }}
              >
                {t("cancel")}
              </Button>
            )}
          </Space>
        )}
      </Card>
    </div>
  );
}

function PronunciationAssessment({ result }: { result: PronunciationResult }) {
  const { t, i18n } = useTranslation();
  const format = new Intl.NumberFormat(i18n.resolvedLanguage, {
    style: "percent",
  });
  const score = (value: number | null | undefined) =>
    value == null ? "—" : format.format(value);
  const tone = (value: number | null) =>
    value === null ? "—" : t(`pronunciationTone${value}`);
  if (result.retry_recommended) {
    return <Alert type="warning" showIcon message={t("pronunciationRetry")} />;
  }
  return (
    <div aria-live="polite" style={{ overflowWrap: "anywhere" }}>
      <p>
        <strong>{result.reference_text}</strong> ·{" "}
        {t("pronunciationOverall", { score: score(result.score) })}
      </p>
      {result.language === "en" ? (
        <>
          <p>
            {t("pronunciationFluency")} {score(result.fluency)} ·{" "}
            {t("pronunciationCompleteness")} {score(result.completeness)}
          </p>
          {result.words.map((word, index) => (
            <div key={index} style={{ marginBottom: 12 }}>
              <strong lang="en">{word.text}</strong> ·{" "}
              {word.omitted ? t("pronunciationOmitted") : score(word.score)}
              {!word.omitted && word.stress_score != null && (
                <>
                  {" "}
                  · {t("pronunciationStress")} {score(word.stress_score)}
                </>
              )}
              {!word.omitted && !!word.phones?.length && (
                <div className="muted">
                  {t("pronunciationPhones")}{" "}
                  <Space wrap>
                    {word.phones.map((phone, i) => (
                      <span key={i}>
                        /{phone.ipa}/ {score(phone.score)}
                        {phone.heard === ""
                          ? " " + t("pronunciationOmitted")
                          : phone.heard != null &&
                            " " +
                              t("pronunciationHeard", { sound: phone.heard })}
                      </span>
                    ))}
                  </Space>
                </div>
              )}
            </div>
          ))}
        </>
      ) : (
        <ul>
          {result.words
            .flatMap((word) =>
              word.syllables.map((syllable) => ({ word, syllable })),
            )
            .map(({ word, syllable }, index) => (
              <li key={index}>
                <strong>{syllable.text || word.text}</strong>
                {" · "}
                {word.omitted
                  ? t("pronunciationOmitted")
                  : t("pronunciationToneResult", {
                      expected: tone(syllable.expected_tone),
                      heard: tone(syllable.heard_tone),
                      score: score(syllable.tone_score),
                    })}
                {!word.omitted &&
                  syllable.expected_tone !== null &&
                  syllable.heard_tone !== null &&
                  syllable.expected_tone !== syllable.heard_tone && (
                    <div>{t("pronunciationToneMismatch")}</div>
                  )}
              </li>
            ))}
        </ul>
      )}
    </div>
  );
}
