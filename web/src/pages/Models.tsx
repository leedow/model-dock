import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useSearchParams } from "react-router-dom";
import {
  Alert,
  Button,
  Card,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Pagination,
  Popconfirm,
  Select,
  Space,
  Switch,
  Skeleton,
  Tabs,
  Tag,
  Tooltip,
} from "antd";
import {
  EditOutlined,
  EllipsisOutlined,
  PlusOutlined,
  PoweroffOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import { api, formatDate, json } from "../api";
import {
  Blank,
  CapabilityIcon,
  PageHeading,
  QueryError,
  Status,
} from "../components";
import { useAction, useAuth, useRows } from "../hooks";
import type { Model, Overview, ProviderConnection } from "../types";
import { ModelDownloads } from "./ModelDownloads";

const pronunciationPrecisions = ["int8", "fp16", "fp32"] as const;
const pronunciationPaths = {
  int8: "pronunciation/pronunciada",
  fp16: "pronunciation/pronunciada-fp16",
  fp32: "pronunciation/pronunciada-fp32",
};

function parseAdapterConfig(
  value: string | undefined,
): Record<string, unknown> | null {
  try {
    const config: unknown = JSON.parse(value || "");
    return config && typeof config === "object" && !Array.isArray(config)
      ? (config as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

function LoadFailure({ model }: { model: Model }) {
  const { t } = useTranslation();
  const [now, setNow] = useState(Date.now);
  const retryAt = model.next_load_retry_at;
  const admin = useAuth().user?.role === "admin";
  useEffect(() => {
    if (!retryAt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [retryAt]);
  if (model.state !== "error") return null;
  return (
    <Alert
      type="warning"
      showIcon
      message={model.last_error || t("error")}
      description={
        retryAt
          ? t("loadBackoff", {
              seconds: Math.max(0, Math.ceil(retryAt - now / 1000)),
              attempt: model.load_retry_count + 1,
            })
          : model.load_policy === "resident"
            ? t(admin ? "loadStopped" : "loadContactAdmin")
            : undefined
      }
    />
  );
}

export function ModelsPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const admin = user?.role === "admin";
  const connections = useQuery<{ data: ProviderConnection[] }>({
    queryKey: ["/api/v1/provider-connections"],
    queryFn: () => api("/api/v1/provider-connections"),
    enabled: admin,
  });
  const [searchParams, setSearchParams] = useSearchParams();
  const query = useRows<Model>("/api/v1/models", {}, 2500);
  const adapters = useRows<{
    name: string;
    capability: string | null;
    implemented: boolean;
    remote: boolean;
    local_speech: boolean;
    supports_load_policy?: boolean;
    supports_cuda?: boolean;
    config_schema: Record<string, unknown>;
    config_example: Record<string, unknown>;
  }>("/api/v1/adapters", {}, 0);
  const [search, setSearch] = useState(""),
    [capability, setCapability] = useState("all"),
    [page, setPage] = useState(1),
    [open, setOpen] = useState(false),
    [editing, setEditing] = useState<Model | null>(null),
    [selectedDetail, setDetail] = useState<Model | null>(null);
  const detail =
    query.data?.data.find((model) => model.id === selectedDetail?.id) ??
    selectedDetail;
  const [form] = Form.useForm();
  const overview = useQuery<Overview>({
    queryKey: ["overview"],
    queryFn: () => api("/api/v1/overview"),
    enabled: open,
    refetchInterval: open ? 5000 : false,
  });
  const selectedConnection = Form.useWatch("provider_connection_id", form);
  const selectedCap = Form.useWatch("capability", form) || "chat";
  const selectedAdapter = Form.useWatch("adapter", form) || "mock.chat";
  const configText = Form.useWatch("config", form) as string | undefined;
  const pronunciation = selectedAdapter === "local.pronunciada.pronunciation";
  const localText = selectedAdapter === "local.llama_cpp.chat";
  const pronunciationConfig = pronunciation
    ? parseAdapterConfig(configText)
    : null;
  const policy = Form.useWatch("load_policy", form) || "on_demand";
  const supportsPolicy = (model: Model) =>
    adapters.data?.data.find((a) => a.name === model.adapter)
      ?.supports_load_policy;
  const selectedDevice = Form.useWatch("device", form) || "cpu";
  const descriptor = adapters.data?.data.find(
    (a) => a.name === selectedAdapter,
  );
  const supportsCuda = descriptor?.supports_cuda ?? descriptor?.local_speech;
  const cudaDevices = Array.from(
    new Set([
      "cuda:0",
      ...(overview.data?.runtime.devices
        .filter((d) => d.id.startsWith("cuda:"))
        .map((d) => d.id) || []),
      ...(String(selectedDevice).startsWith("cuda:") ? [selectedDevice] : []),
    ]),
  );
  const [formError, setFormError] = useState("");
  const showForm = (model: Model | null) => {
    setEditing(model);
    setFormError("");
    form.resetFields();
    form.setFieldsValue(
      model
        ? {
            ...model,
            upstream_model: model.config.model,
            token_parameter: model.config.token_parameter || "auto",
            config: JSON.stringify(model.config, null, 2),
          }
        : {
            name: "",
            description: "",
            provider_connection_id: null,
            token_parameter: "auto",
            capability: "chat",
            adapter: "mock.chat",
            enabled: true,
            device: "virtual:0",
            memory_mb: 1024,
            concurrency: 1,
            timeout_seconds: 120,
            load_policy: "on_demand",
            idle_seconds: 600,
            config:
              '{\n  "delay_ms": 80,\n  "load_delay_ms": 150,\n  "fail": false\n}',
          },
    );
    setOpen(true);
  };
  useEffect(() => {
    if (searchParams.has("create") && admin) {
      showForm(null);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, admin]);
  const save = useAction(
    async (values: any) => {
      const {
        upstream_model,
        token_parameter,
        provider_connection_id,
        ...fields
      } = values;
      const config = provider_connection_id
        ? {
            model: upstream_model,
            ...(fields.adapter !== "anthropic.chat" &&
            token_parameter &&
            token_parameter !== "auto"
              ? { token_parameter }
              : {}),
          }
        : JSON.parse(values.config);
      if (!config || typeof config !== "object" || Array.isArray(config))
        throw new Error(t("invalidJSON"));
      return api(
        editing ? "/api/v1/models/" + editing.id : "/api/v1/models",
        json(editing ? "PUT" : "POST", {
          ...fields,
          ...(descriptor &&
            "supports_load_policy" in descriptor && {
              load_policy: descriptor.supports_load_policy
                ? values.load_policy
                : "on_demand",
            }),
          provider_connection_id: provider_connection_id || null,
          config,
        }),
      );
    },
    () => setOpen(false),
  );
  const action = useAction(({ id, action }: { id: string; action: string }) =>
    api(`/api/v1/models/${id}/${action}`, json("POST")),
  );
  const rows = query.data?.data.filter(
    (m) =>
      m.name.toLowerCase().includes(search.trim().toLowerCase()) &&
      (capability === "all" || m.capability === capability),
  );
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil((rows?.length ?? 0) / 12)),
  );
  const modelSource = (model: Model) => {
    if (model.adapter.startsWith("mock.")) return "modelSource_mock";
    if (model.adapter === "template.local") return "modelSource_local";
    if (model.provider_connection_id || model.adapter === "template.remote")
      return "modelSource_remote";
    const adapter = adapters.data?.data.find((a) => a.name === model.adapter);
    if (!adapter) return "modelSource_unknown";
    return adapter.remote ? "modelSource_remote" : "modelSource_local";
  };
  return (
    <>
      <PageHeading
        title={t("models")}
        description={t("mockDescription")}
        extra={
          admin && (
            <Space wrap>
              <ModelDownloads />
              <Button
                type="primary"
                icon={<PlusOutlined aria-hidden="true" />}
                onClick={() => showForm(null)}
              >
                {t("newModel")}
              </Button>
            </Space>
          )
        }
      />
      <QueryError error={query.error} />
      <QueryError error={adapters.error} />
      <Tabs
        className="models-tabs"
        activeKey={capability}
        locale={{ dropdownAriaLabel: t("modelMoreTypes") }}
        more={{
          trigger: "click",
          icon: <EllipsisOutlined aria-label={t("modelMoreTypes")} />,
        }}
        destroyInactiveTabPane
        onChange={(value) => {
          setCapability(value);
          setPage(1);
        }}
        items={[
          "all",
          "chat",
          "image",
          "tts",
          "asr",
          "pronunciation",
          "video",
          "subtitle",
        ].map((value) => ({
          key: value,
          label: (
            <span className="model-tab-label">
              {t(value)}
              <span className="model-tab-count">
                {query.data?.data.filter(
                  (m) => value === "all" || m.capability === value,
                ).length ?? 0}
              </span>
            </span>
          ),
          children: (
            <>
              <div className="models-toolbar">
                <span className="muted" role="status">
                  {t("modelsResultCount", { count: rows?.length ?? 0 })}
                </span>
                <div className="models-search">
                  <Input
                    allowClear
                    aria-label={t("search")}
                    prefix={<SearchOutlined aria-hidden="true" />}
                    placeholder={t("search")}
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                  />
                  <Button
                    icon={<ReloadOutlined aria-hidden="true" />}
                    aria-label={t("refresh")}
                    loading={query.isFetching && !query.isLoading}
                    onClick={() => void query.refetch()}
                  >
                    {t("refresh")}
                  </Button>
                </div>
              </div>
              {query.isLoading ? (
                <div className="models-grid" aria-busy="true">
                  {[0, 1, 2].map((key) => (
                    <Card key={key} className="model-card">
                      <Skeleton active avatar paragraph={{ rows: 4 }} />
                    </Card>
                  ))}
                </div>
              ) : rows?.length ? (
                <>
                  <div className="models-grid">
                    {rows
                      .slice((currentPage - 1) * 12, currentPage * 12)
                      .map((m) => {
                        const source = modelSource(m);
                        const protectedModel =
                          m.enabled && m.load_policy === "resident";
                        const blocked = protectedModel && m.state === "ready";
                        const actionLabel =
                          m.state === "ready"
                            ? "unload"
                            : m.state === "error"
                              ? "retry"
                              : "load";
                        return (
                          <article key={m.id} aria-label={m.name}>
                            <Card className="model-card">
                              <div className="model-card-heading">
                                <CapabilityIcon capability={m.capability} />
                                <div className="model-card-title">
                                  <h2>
                                    <button
                                      title={m.name}
                                      onClick={() => setDetail(m)}
                                    >
                                      {m.name}
                                    </button>
                                  </h2>
                                  <span className="model-card-adapter">
                                    {m.adapter}
                                  </span>
                                </div>
                              </div>
                              <div className="model-card-tags">
                                <Tag bordered={false}>{t(m.capability)}</Tag>
                                {m.adapter ===
                                  "local.pronunciada.pronunciation" && (
                                  <Tag bordered={false}>
                                    {String(
                                      m.config.precision ?? "int8",
                                    ).toUpperCase()}
                                  </Tag>
                                )}
                                <Tag
                                  bordered={false}
                                  color={
                                    source === "modelSource_remote"
                                      ? "blue"
                                      : source === "modelSource_local"
                                        ? "green"
                                        : undefined
                                  }
                                >
                                  {t(source)}
                                </Tag>
                                {supportsPolicy(m) && (
                                  <Tag
                                    bordered={false}
                                    color={
                                      m.load_policy === "resident"
                                        ? "purple"
                                        : undefined
                                    }
                                  >
                                    {t("policy_" + m.load_policy)}
                                  </Tag>
                                )}
                              </div>
                              <div className="model-card-state">
                                <Status value={m.state} />
                                <span className="muted">
                                  {t(m.enabled ? "enabled" : "disabled")}
                                </span>
                              </div>
                              <LoadFailure model={m} />
                              <p className="model-card-description">
                                {m.description || t("modelDescriptionEmpty")}
                              </p>
                              <span className="model-card-requests muted">
                                {t("activeRequests")} · {m.active}
                              </span>
                              <div className="model-card-actions">
                                <Button
                                  type="text"
                                  onClick={() => setDetail(m)}
                                >
                                  {t("details")}
                                </Button>
                                {admin && (
                                  <Space size={4}>
                                    <Tooltip
                                      title={
                                        m.state !== "unloaded"
                                          ? t("busyEdit")
                                          : t("editModel")
                                      }
                                    >
                                      <Button
                                        type="text"
                                        icon={
                                          <EditOutlined aria-hidden="true" />
                                        }
                                        aria-label={t("editModel")}
                                        disabled={m.state !== "unloaded"}
                                        onClick={() => showForm(m)}
                                      />
                                    </Tooltip>
                                    <Tooltip
                                      title={
                                        blocked
                                          ? t("residentDisable")
                                          : undefined
                                      }
                                    >
                                      <Button
                                        aria-label={t(actionLabel)}
                                        loading={
                                          action.isPending &&
                                          action.variables?.id === m.id
                                        }
                                        disabled={
                                          blocked ||
                                          !!m.next_load_retry_at ||
                                          !m.enabled ||
                                          m.active > 0 ||
                                          ["loading", "unloading"].includes(
                                            m.state,
                                          )
                                        }
                                        onClick={() =>
                                          action.mutate({
                                            id: m.id,
                                            action:
                                              m.state === "ready"
                                                ? "unload"
                                                : "load",
                                          })
                                        }
                                      >
                                        {t(actionLabel)}
                                      </Button>
                                    </Tooltip>
                                    <Tooltip
                                      title={t(
                                        m.enabled ? "disable" : "enable",
                                      )}
                                    >
                                      <Popconfirm
                                        title={t("confirmAction")}
                                        onConfirm={() =>
                                          action.mutate({
                                            id: m.id,
                                            action: m.enabled
                                              ? "disable"
                                              : "enable",
                                          })
                                        }
                                      >
                                        <Button
                                          type="text"
                                          disabled={
                                            action.isPending &&
                                            action.variables?.id === m.id
                                          }
                                          danger={m.enabled}
                                          icon={
                                            <PoweroffOutlined aria-hidden="true" />
                                          }
                                          aria-label={t(
                                            m.enabled ? "disable" : "enable",
                                          )}
                                        />
                                      </Popconfirm>
                                    </Tooltip>
                                  </Space>
                                )}
                              </div>
                            </Card>
                          </article>
                        );
                      })}
                  </div>
                  <Pagination
                    className="models-pagination"
                    current={currentPage}
                    pageSize={12}
                    total={rows.length}
                    hideOnSinglePage
                    showSizeChanger={false}
                    onChange={setPage}
                  />
                </>
              ) : !query.error ? (
                <Card className="models-empty">
                  <Blank text={t("modelsEmpty")} />
                </Card>
              ) : null}
            </>
          ),
        }))}
      />
      <Drawer
        open={open}
        onClose={() => setOpen(false)}
        width={600}
        title={t(editing ? "editModel" : "newModel")}
        aria-label={t(editing ? "editModel" : "newModel")}
        destroyOnClose
        extra={
          <Button
            type="primary"
            loading={save.isPending}
            onClick={() => form.submit()}
          >
            {t("save")}
          </Button>
        }
      >
        <Form
          name="model-editor"
          form={form}
          layout="vertical"
          onFinish={(values) => {
            setFormError("");
            try {
              JSON.parse(values.config);
              save.mutate(values);
            } catch {
              setFormError(t("invalidJSON"));
            }
          }}
        >
          <Form.Item
            name="name"
            label={t("name")}
            rules={[
              { required: true, message: t("required") },
              {
                pattern: /^[a-zA-Z0-9][a-zA-Z0-9._/-]*$/,
                message: "a-z A-Z 0-9 . _ / -",
              },
            ]}
            extra={t("modelNameHint")}
          >
            <Input />
          </Form.Item>
          <Form.Item name="description" label={t("modelDescription")}>
            <Input.TextArea
              rows={3}
              maxLength={1000}
              showCount
              placeholder={t("modelDescriptionPlaceholder")}
            />
          </Form.Item>
          {selectedCap === "chat" && (
            <>
              <QueryError error={connections.error} />
              <Form.Item
                name="provider_connection_id"
                label={t("providerConnection")}
                extra={<Link to="/providers">{t("manageConnections")}</Link>}
              >
                <Select
                  allowClear
                  placeholder={t("legacyAdapterConfig")}
                  loading={connections.isPending}
                  options={connections.data?.data.map((c) => ({
                    value: c.id,
                    label: c.name,
                  }))}
                  onChange={(id) => {
                    const connection = connections.data?.data.find(
                      (c) => c.id === id,
                    );
                    form.setFieldsValue({
                      load_policy: "on_demand",
                      adapter:
                        connection?.provider === "anthropic"
                          ? "anthropic.chat"
                          : "openai_compatible.chat",
                      enabled: false,
                      device: "cpu",
                      memory_mb: 0,
                      config: JSON.stringify(
                        {
                          base_url: "https://api.openai.com/v1",
                          api_key_env: "MODELDock_CHAT_KEY",
                          model: "YOUR_UPSTREAM_MODEL",
                        },
                        null,
                        2,
                      ),
                    });
                  }}
                />
              </Form.Item>
              {selectedConnection && (
                <>
                  <Form.Item
                    name="upstream_model"
                    label={t("upstreamModel")}
                    rules={[{ required: true, whitespace: true }]}
                    extra={t("upstreamModelHint")}
                  >
                    <Input maxLength={200} />
                  </Form.Item>
                  <Form.Item
                    name="token_parameter"
                    label={t("tokenParameter")}
                    hidden={selectedAdapter === "anthropic.chat"}
                  >
                    <Select
                      options={[
                        { value: "auto", label: t("providerDefault") },
                        { value: "max_tokens", label: "max_tokens" },
                        {
                          value: "max_completion_tokens",
                          label: "max_completion_tokens",
                        },
                      ]}
                    />
                  </Form.Item>
                </>
              )}
            </>
          )}
          <div className="form-grid">
            <Form.Item
              name="capability"
              label={t("capability")}
              rules={[{ required: true }]}
            >
              <Select
                onChange={(value) => {
                  const name =
                    value === "video"
                      ? "comfyui.video"
                      : value === "subtitle"
                        ? "whisperx.subtitle"
                        : value === "pronunciation"
                          ? "local.pronunciada.pronunciation"
                          : "mock." + value;
                  const cpuOnly = value === "pronunciation";
                  const descriptor = adapters.data?.data.find(
                    (a) => a.name === name,
                  );
                  form.setFieldsValue({
                    provider_connection_id: null,
                    adapter: name,
                    load_policy: "on_demand",
                    config: JSON.stringify(
                      descriptor?.config_example || {},
                      null,
                      2,
                    ),
                    enabled: !descriptor?.remote && !cpuOnly,
                    device: descriptor?.remote || cpuOnly ? "cpu" : "virtual:0",
                    memory_mb: descriptor?.remote || cpuOnly ? 0 : 1024,
                  });
                }}
                options={[
                  "chat",
                  "image",
                  "tts",
                  "asr",
                  "pronunciation",
                  "video",
                  "subtitle",
                ].map((value) => ({
                  value,
                  label: t(value),
                }))}
              />
            </Form.Item>
            <Form.Item
              name="adapter"
              hidden={!!selectedConnection}
              label={t("adapter")}
              rules={[{ required: true }]}
            >
              <Select
                onChange={(value) => {
                  const descriptor = adapters.data?.data.find(
                    (a) => a.name === value,
                  );
                  const startsOnCpu =
                    descriptor?.remote ||
                    descriptor?.local_speech ||
                    descriptor?.supports_cuda;
                  form.setFieldsValue({
                    config: JSON.stringify(
                      descriptor?.config_example || {},
                      null,
                      2,
                    ),
                    enabled: false,
                    load_policy: "on_demand",
                    device: startsOnCpu ? "cpu" : "virtual:0",
                    memory_mb: startsOnCpu ? 0 : 1024,
                    ...(value === "local.llama_cpp.chat" && { concurrency: 1 }),
                  });
                }}
                options={adapters.data?.data
                  .filter((a) => !a.capability || a.capability === selectedCap)
                  .map((a) => ({
                    value: a.name,
                    label:
                      a.name +
                      (!a.implemented ? " · " + t("unimplemented") : ""),
                  }))}
              />
            </Form.Item>
          </div>
          {selectedAdapter.startsWith("template.") && (
            <Alert
              type="info"
              showIcon
              message={t("notImplementedHint")}
              style={{ marginBottom: 16 }}
            />
          )}
          {descriptor?.supports_load_policy && (
            <Form.Item
              name="load_policy"
              label={t("loadPolicy")}
              extra={t("policyHint_" + policy)}
            >
              <Select
                options={["on_demand", "preload", "resident"].map((value) => ({
                  value,
                  label: t("policy_" + value),
                }))}
              />
            </Form.Item>
          )}
          <div className="form-grid">
            <Form.Item name="device" label={t("device")}>
              <Select
                onChange={(value) => {
                  if (supportsCuda) {
                    form.setFieldValue(
                      "memory_mb",
                      value === "cpu"
                        ? 0
                        : Math.max(2048, form.getFieldValue("memory_mb") || 0),
                    );
                  }
                }}
                options={[
                  ...(!descriptor?.local_speech &&
                  !descriptor?.remote &&
                  !pronunciation &&
                  !localText
                    ? [
                        {
                          value: "virtual:0",
                          label: "virtual:0 · " + t("mock"),
                        },
                      ]
                    : []),
                  { value: "cpu", label: "CPU" },
                  ...(supportsCuda
                    ? cudaDevices.map((value) => ({
                        value,
                        label: value + " · NVIDIA GPU",
                      }))
                    : []),
                ]}
              />
            </Form.Item>
            <Form.Item name="memory_mb" label={t("memory")}>
              <InputNumber min={0} max={1048576} />
            </Form.Item>
            <Form.Item name="concurrency" label={t("concurrency")}>
              <InputNumber min={1} max={32} disabled={localText} />
            </Form.Item>
            <Form.Item name="timeout_seconds" label={t("timeout")}>
              <InputNumber min={1} max={3600} />
            </Form.Item>
            <Form.Item name="idle_seconds" label={t("idle")}>
              <InputNumber
                min={1}
                max={86400}
                disabled={policy === "resident"}
              />
            </Form.Item>
            <Form.Item
              name="enabled"
              label={t("enabled")}
              valuePropName="checked"
            >
              <Switch disabled={selectedAdapter.startsWith("template.")} />
            </Form.Item>
          </div>
          {supportsCuda && (
            <Alert type="info" showIcon message={t("gpuConfigHint")} />
          )}
          {pronunciation && (
            <Form.Item label={t("pronunciationPrecision")}>
              <Select
                aria-label={t("pronunciationPrecision")}
                disabled={!pronunciationConfig}
                value={
                  pronunciationPrecisions.find(
                    (precision) => precision === pronunciationConfig?.precision,
                  ) ?? "int8"
                }
                options={pronunciationPrecisions.map((value) => ({
                  value,
                  label: value.toUpperCase(),
                }))}
                onChange={(
                  precision: (typeof pronunciationPrecisions)[number],
                ) => {
                  if (!pronunciationConfig) return;
                  const currentPath = pronunciationConfig.model_path;
                  const modelPath =
                    !currentPath ||
                    Object.values(pronunciationPaths).includes(
                      String(currentPath),
                    )
                      ? pronunciationPaths[precision]
                      : currentPath;
                  form.setFieldValue(
                    "config",
                    JSON.stringify(
                      {
                        ...pronunciationConfig,
                        precision,
                        model_path: modelPath,
                      },
                      null,
                      2,
                    ),
                  );
                }}
              />
              <p className="muted">{t("pronunciationPrecisionHint")}</p>
            </Form.Item>
          )}
          <Form.Item
            name="config"
            hidden={!!selectedConnection}
            label={t("config")}
            rules={[{ required: true }]}
          >
            <Input.TextArea rows={7} className="mono" />
          </Form.Item>
          {!selectedConnection && !selectedAdapter.startsWith("mock.") && (
            <>
              <Alert type="info" message={t("providerConfigHint")} />
              <details>
                <summary>{t("configSchema")}</summary>
                <pre>
                  {JSON.stringify(
                    adapters.data?.data.find((a) => a.name === selectedAdapter)
                      ?.config_schema || {},
                    null,
                    2,
                  )}
                </pre>
              </details>
            </>
          )}
          {formError && <Alert type="error" message={formError} />}
        </Form>
      </Drawer>
      <Modal
        open={!!detail}
        title={detail?.name}
        onCancel={() => setDetail(null)}
        footer={null}
      >
        {detail && (
          <div className="detail-list">
            {[
              [
                "modelDescription",
                detail.description || t("modelDescriptionEmpty"),
              ],
              ["modelSource", t(modelSource(detail))],
              ["adapter", detail.adapter],
              ["state", t(detail.state)],
              ...(supportsPolicy(detail)
                ? [["loadPolicy", t("policy_" + detail.load_policy)]]
                : []),
              ["device", detail.device],
              ["activeRequests", detail.active],
              ["lastUsed", formatDate(detail.last_used)],
              ...(detail.state !== "error"
                ? [["lastError", detail.last_error || t("noError")]]
                : []),
            ].map(([key, value]) => (
              <div key={key}>
                <span>{t(String(key))}</span>
                <strong>{value}</strong>
              </div>
            ))}
            {detail.state === "error" && <LoadFailure model={detail} />}
            <pre>{JSON.stringify(detail.config, null, 2)}</pre>
          </div>
        )}
      </Modal>
    </>
  );
}
