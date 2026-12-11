import { useState } from "react";
import {
  Alert,
  Button,
  Card,
  Collapse,
  Drawer,
  Input,
  Select,
  Space,
  Table,
  Tag,
} from "antd";
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import { Blank, CodeBlock, PageHeading, QueryError } from "../components";
import { useRows } from "../hooks";
import type { AdapterDescriptor, Capability } from "../types";

const capabilities: Capability[] = [
  "chat",
  "image",
  "tts",
  "asr",
  "pronunciation",
  "video",
  "subtitle",
];
const kinds = ["local", "remote", "mock", "template"] as const;
function adapterKind(adapter: AdapterDescriptor) {
  if (!adapter.implemented) return "template";
  if (adapter.name.startsWith("mock.")) return "mock";
  return adapter.remote ? "remote" : "local";
}

export function AdaptersPage() {
  const { t, i18n } = useTranslation();
  const query = useRows<AdapterDescriptor>("/api/v1/adapters", {}, 0);
  const [search, setSearch] = useState("");
  const [capability, setCapability] = useState("");
  const [kind, setKind] = useState("");
  const [detail, setDetail] = useState<AdapterDescriptor | null>(null);
  const rows = (query.data?.data || []).filter(
    (adapter) =>
      adapter.name.toLowerCase().includes(search.trim().toLowerCase()) &&
      (!capability || adapter.capability === capability) &&
      (!kind || adapterKind(adapter) === kind),
  );
  const description = (adapter: AdapterDescriptor) =>
    (i18n.resolvedLanguage?.startsWith("en")
      ? adapter.description_en || adapter.description
      : adapter.description) || t("adapterDescriptionEmpty");
  const operations = (adapter: AdapterDescriptor) => (
    <Space size={[0, 4]} wrap>
      {adapter.operations?.map((operation) => (
        <Tag key={operation}>{t(operation)}</Tag>
      ))}
    </Space>
  );
  return (
    <>
      <PageHeading
        title={t("adapters")}
        description={t("adaptersDescription")}
        extra={
          <Button
            icon={<ReloadOutlined aria-hidden="true" />}
            loading={query.isFetching}
            onClick={() => void query.refetch()}
          >
            {t("refresh")}
          </Button>
        }
      />
      <Alert
        className="adapter-notice"
        type="info"
        showIcon
        message={t("adapterAvailabilityHint")}
      />
      <QueryError error={query.error} />
      <Card className="table-card">
        <div className="table-toolbar adapter-toolbar">
          <Input
            aria-label={t("adapterSearch")}
            placeholder={t("adapterSearch")}
            prefix={<SearchOutlined aria-hidden="true" />}
            allowClear
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <Select
            aria-label={t("capability")}
            value={capability}
            onChange={setCapability}
            options={[
              { value: "", label: t("adapterAllCapabilities") },
              ...capabilities.map((value) => ({ value, label: t(value) })),
            ]}
          />
          <Select
            aria-label={t("adapterKind")}
            value={kind}
            onChange={setKind}
            options={[
              { value: "", label: t("adapterAllKinds") },
              ...kinds.map((value) => ({
                value,
                label: t(`adapterKind_${value}`),
              })),
            ]}
          />
          <span className="muted adapter-count" role="status">
            {t("adapterCount", { count: rows.length })}
          </span>
        </div>
        <Table<AdapterDescriptor>
          rowKey="name"
          loading={query.isPending}
          dataSource={rows}
          pagination={false}
          scroll={{ x: 900 }}
          locale={{ emptyText: <Blank text={t("adapterEmpty")} /> }}
          columns={[
            {
              title: t("adapter"),
              width: 360,
              render: (_, adapter) => (
                <div className="adapter-summary">
                  <code>{adapter.name}</code>
                  <p className="adapter-description">{description(adapter)}</p>
                </div>
              ),
            },
            {
              title: t("capability"),
              render: (_, adapter) =>
                adapter.capability ? t(adapter.capability) : "—",
            },
            {
              title: t("adapterKind"),
              render: (_, adapter) => (
                <Tag color={adapterKind(adapter) === "mock" ? "gold" : "blue"}>
                  {t(`adapterKind_${adapterKind(adapter)}`)}
                </Tag>
              ),
            },
            {
              title: t("adapterImplementation"),
              render: (_, adapter) => (
                <Tag color={adapter.implemented ? "green" : "default"}>
                  {t(
                    adapter.implemented
                      ? "adapterImplemented"
                      : "unimplemented",
                  )}
                </Tag>
              ),
            },
            {
              title: t("adapterOperations"),
              render: (_, adapter) => operations(adapter),
            },
            {
              title: t("actions"),
              render: (_, adapter) => (
                <Button
                  type="link"
                  aria-label={t("adapterDetailsLabel", { name: adapter.name })}
                  onClick={() => setDetail(adapter)}
                >
                  {t("details")}
                </Button>
              ),
            },
          ]}
        />
      </Card>
      <Drawer
        title={detail?.name}
        aria-label={detail?.name}
        open={!!detail}
        onClose={() => setDetail(null)}
        width="min(760px, 100vw)"
        className="adapter-detail"
      >
        {detail && (
          <>
            <h3>{t("adapterDescription")}</h3>
            <p className="adapter-description adapter-notice">
              {description(detail)}
            </p>
            <Space wrap className="adapter-notice">
              <Tag>{t(`adapterKind_${adapterKind(detail)}`)}</Tag>
              {detail.capability && <Tag>{t(detail.capability)}</Tag>}
              <Tag>
                {t(detail.implemented ? "adapterImplemented" : "unimplemented")}
              </Tag>
            </Space>
            {!detail.implemented ? (
              <Alert type="info" showIcon message={t("notImplementedHint")} />
            ) : (
              <>
                {adapterKind(detail) === "mock" && (
                  <Alert
                    className="adapter-notice"
                    type="warning"
                    showIcon
                    message={t("adapterMockHint")}
                  />
                )}
                <h3>{t("adapterOperations")}</h3>
                <div className="adapter-notice">{operations(detail)}</div>
                <h3>{t("adapterConfigExample")}</h3>
                <p className="muted">{t("adapterExampleHint")}</p>
                <CodeBlock
                  language="json"
                  code={JSON.stringify(detail.config_example || {}, null, 2)}
                />
                <Collapse
                  items={[
                    {
                      key: "config",
                      label: t("configSchema"),
                      children: (
                        <CodeBlock
                          language="json"
                          code={JSON.stringify(
                            detail.config_schema || {},
                            null,
                            2,
                          )}
                        />
                      ),
                    },
                    {
                      key: "input",
                      label: t("adapterInputSchema"),
                      children: (
                        <>
                          <p className="muted">{t("adapterInputSchemaHint")}</p>
                          <CodeBlock
                            language="json"
                            code={JSON.stringify(
                              detail.input_schema || {},
                              null,
                              2,
                            )}
                          />
                        </>
                      ),
                    },
                  ]}
                />
              </>
            )}
          </>
        )}
      </Drawer>
    </>
  );
}
