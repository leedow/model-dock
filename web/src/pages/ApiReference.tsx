import { useQuery } from "@tanstack/react-query";
import { EllipsisOutlined, RightOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Collapse,
  Empty,
  Spin,
  Table,
  Tabs,
  Tag,
} from "antd";
import { useTranslation } from "react-i18next";
import { api } from "../api";
import { CodeBlock } from "../components";
import {
  fileExample,
  endpointDescriptions,
  resolveSchema,
  schemaFields,
  taskExample,
  taskRequests,
  taskSuccessExample,
  type OpenAPI,
  type Operation,
  type Schema,
} from "./apiReference";

function Fields({ schema, document }: { schema: Schema; document: OpenAPI }) {
  const { t } = useTranslation();
  const fields = schemaFields(schema, document);
  return fields.length ? (
    <Table
      size="small"
      pagination={false}
      rowKey={(row) => row.name}
      dataSource={fields}
      scroll={{ x: 760 }}
      columns={[
        {
          title: t("docField"),
          dataIndex: "name",
          render: (v) => <code>{v}</code>,
        },
        { title: t("docType"), dataIndex: "type" },
        {
          title: t("docRequired"),
          dataIndex: "required",
          render: (v) => t(v ? "docYes" : "docNo"),
        },
        { title: t("docDefault"), dataIndex: "defaultValue" },
        { title: t("docRules"), dataIndex: "rules" },
      ]}
    />
  ) : (
    <CodeBlock code={JSON.stringify(schema, null, 2)} language="json" />
  );
}

function TaskParameters({ document }: { document: OpenAPI }) {
  const { t } = useTranslation();
  const task = document.components.schemas.TaskInput;
  const parameters = task?.properties?.parameters;
  return (
    <>
      <h4>{t("docTaskParameters")}</h4>
      <p>{t("docTaskParametersHint")}</p>
      <Tabs
        locale={{ dropdownAriaLabel: t("docMoreCapabilities") }}
        more={{
          trigger: ["click"],
          icon: <EllipsisOutlined aria-label={t("docMoreCapabilities")} />,
        }}
        items={Object.entries(taskRequests).map(([capability, request]) => {
          const variant = parameters?.anyOf?.find(
            (s) => resolveSchema(s, document).title === capability,
          );
          return {
            key: capability,
            label: `${t(capability)} (${capability})`,
            children: (
              <>
                <p>{t(`docCapability_${capability}`)}</p>
                {variant && <Fields schema={variant} document={document} />}
                <h4>{t("docRequestExample")}</h4>
                <CodeBlock
                  code={JSON.stringify(request, null, 2)}
                  language="json"
                />
                <h4>{t("docResult")}</h4>
                <p>{t(`docResult_${capability}`)}</p>
              </>
            ),
          };
        })}
      />
    </>
  );
}

function Endpoint({
  path,
  method,
  operation,
  document,
}: {
  path: string;
  method: string;
  operation: Operation;
  document: OpenAPI;
}) {
  const { t } = useTranslation();
  const isTask = path.startsWith("/v1/tasks");
  const isTaskCreate = path === "/v1/tasks" && method === "post";
  function requestSchema(schema: Schema): Schema {
    const resolved = resolveSchema(schema, document);
    return isTaskCreate
      ? {
          ...resolved,
          properties: {
            ...resolved.properties,
            parameters: {
              type: "object",
              default: {},
              description: t("docTaskParameters"),
            },
          },
        }
      : schema;
  }
  const description = endpointDescriptions[`${method} ${path}`];
  const key = description?.key || "docEndpointOther";
  return (
    <div className="api-endpoint-detail">
      <h3>{t(`${key}Title`)}</h3>
      <h4>{t("docPurpose")}</h4>
      <p>{t(`${key}Purpose`)}</p>
      <h4>{t("docNextStep")}</h4>
      <p>{t(`${key}Next`)}</p>
      {description && <p className="muted">{t(description.note)}</p>}
      <h4>{t("docRequest")}</h4>
      {operation.parameters?.map((parameter) => (
        <div key={`${parameter.in}-${parameter.name}`}>
          <Tag>{parameter.in}</Tag>
          <Fields
            document={document}
            schema={{
              properties: { [parameter.name]: parameter.schema },
              required: parameter.required ? [parameter.name] : [],
            }}
          />
        </div>
      ))}
      {operation.requestBody ? (
        Object.entries(operation.requestBody.content).map(([mime, body]) => (
          <div key={mime}>
            <Tag>{mime}</Tag>
            {body.schema && (
              <Fields schema={requestSchema(body.schema)} document={document} />
            )}
          </div>
        ))
      ) : (
        <p className="muted">{t("docNoBody")}</p>
      )}
      {path === "/v1/tasks" && method === "post" && (
        <TaskParameters document={document} />
      )}
      <h4>{t("docResponse")}</h4>
      {Object.entries(operation.responses)
        .filter(([status]) => status.startsWith("2"))
        .map(([status, response]) => (
          <div key={status}>
            <Tag color="green">HTTP {status}</Tag>
            {status === "204" ? (
              <p>{t("docNoContent")}</p>
            ) : (
              Object.entries(response.content || {}).map(([mime, body]) => (
                <div key={mime}>
                  <Tag>{mime}</Tag>
                  {body.schema && Object.keys(body.schema).length > 0 && (
                    <Fields schema={body.schema} document={document} />
                  )}
                </div>
              ))
            )}
          </div>
        ))}
      {isTask && (
        <>
          <h4>{t("docResponseExample")}</h4>
          <CodeBlock
            language="json"
            code={JSON.stringify(
              path === "/v1/tasks" && method === "get"
                ? { data: [taskSuccessExample], total: 1 }
                : path === "/v1/tasks"
                  ? taskExample
                  : path.endsWith("/retry")
                    ? {
                        ...taskExample,
                        id: "new-task-id",
                        request_id: "retry-request-id",
                      }
                    : path.endsWith("/cancel")
                      ? {
                          ...taskExample,
                          status: "cancelled",
                          cancel_requested: true,
                          finished_at: 1794614401,
                        }
                      : taskSuccessExample,
              null,
              2,
            )}
          />
        </>
      )}
    </div>
  );
}

export function ApiReference() {
  const { t } = useTranslation();
  const query = useQuery({
    queryKey: ["/openapi.json"],
    queryFn: () => api<OpenAPI>("/openapi.json"),
    staleTime: Infinity,
    retry: false,
  });
  const document = query.data;
  const endpoints = Object.entries(document?.paths || {})
    .filter(([path]) => path.startsWith("/v1/"))
    .flatMap(([path, methods]) =>
      Object.entries(methods)
        .filter(([method]) =>
          ["get", "post", "put", "patch", "delete"].includes(method),
        )
        .map(([method, operation]) => ({ path, method, operation })),
    );
  return (
    <Card className="api-reference" title={t("docReference")}>
      <p>{t("docReferenceHint")}</p>
      <Alert type="info" showIcon message={t("docAuth")} />
      <p className="muted">{t("docFieldHint")}</p>
      {query.isPending ? (
        <Spin aria-label={t("loading")} />
      ) : query.isError ? (
        <Alert
          type="error"
          showIcon
          message={t("docLoadError")}
          action={
            <Button onClick={() => void query.refetch()}>{t("refresh")}</Button>
          }
        />
      ) : !endpoints.length ? (
        <Empty description={t("docEmpty")} />
      ) : (
        <Collapse
          accordion
          expandIcon={({ isActive }) => (
            <RightOutlined aria-hidden="true" rotate={isActive ? 90 : 0} />
          )}
          items={endpoints.map(({ path, method, operation }) => ({
            key: `${method} ${path}`,
            label: (
              <span className="api-endpoint-heading">
                <span className="api-endpoint-label">
                  <Tag
                    color={
                      method === "get"
                        ? "green"
                        : method === "delete"
                          ? "red"
                          : "blue"
                    }
                  >
                    {method.toUpperCase()}
                  </Tag>{" "}
                  <code>{path}</code>
                </span>
                <span className="api-endpoint-name">
                  {t(
                    `${endpointDescriptions[`${method} ${path}`]?.key || "docEndpointOther"}Title`,
                  )}
                </span>
              </span>
            ),
            children: document && (
              <Endpoint
                path={path}
                method={method}
                operation={operation}
                document={document}
              />
            ),
          }))}
        />
      )}
      <h3>{t("docLifecycle")}</h3>
      <p>{t("docLifecycleHint")}</p>
      <h4>{t("docFileStructure")}</h4>
      <CodeBlock language="json" code={JSON.stringify(fileExample, null, 2)} />
      <h3>{t("docErrors")}</h3>
      <p>{t("docErrorsHint")}</p>
      <CodeBlock
        language="json"
        code={JSON.stringify(
          {
            error: {
              message: "Task not found",
              type: "invalid_request_error",
              param: null,
              code: "not_found",
            },
          },
          null,
          2,
        )}
      />
      <p>{t("docFailureHint")}</p>
    </Card>
  );
}
