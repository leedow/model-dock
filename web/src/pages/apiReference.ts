export interface Schema {
  $ref?: string;
  title?: string;
  type?: string;
  properties?: Record<string, Schema>;
  required?: string[];
  items?: Schema;
  anyOf?: Schema[];
  oneOf?: Schema[];
  enum?: unknown[];
  const?: unknown;
  default?: unknown;
  description?: string;
  format?: string;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  minLength?: number;
  maxLength?: number;
  minItems?: number;
  maxItems?: number;
  pattern?: string;
  additionalProperties?: boolean | Schema;
}

export interface Operation {
  parameters?: {
    name: string;
    in: string;
    required?: boolean;
    schema: Schema;
  }[];
  requestBody?: { content: Record<string, { schema?: Schema }> };
  responses: Record<
    string,
    { description?: string; content?: Record<string, { schema?: Schema }> }
  >;
}

export interface OpenAPI {
  paths: Record<string, Record<string, Operation>>;
  components: { schemas: Record<string, Schema> };
}

export function resolveSchema(schema: Schema, document: OpenAPI): Schema {
  if (!schema.$ref) return schema;
  return (
    document.components.schemas[schema.$ref.split("/").pop() || ""] || schema
  );
}

export function schemaType(schema: Schema, document: OpenAPI): string {
  const value = resolveSchema(schema, document);
  const variants = value.anyOf || value.oneOf;
  if (variants) return variants.map((s) => schemaType(s, document)).join(" | ");
  if (value.enum) return value.enum.map((v) => JSON.stringify(v)).join(" | ");
  if (value.const !== undefined) return JSON.stringify(value.const);
  if (value.type === "array")
    return `array<${schemaType(value.items || {}, document)}>`;
  return value.type || "object";
}

export interface FieldRow {
  name: string;
  type: string;
  required: boolean;
  defaultValue: string;
  rules: string;
}

export function schemaFields(
  schema: Schema,
  document: OpenAPI,
  prefix = "",
  depth = 0,
): FieldRow[] {
  if (depth > 8) return [];
  const value = resolveSchema(schema, document);
  if (value.items)
    return schemaFields(value.items, document, prefix + "[]", depth + 1);
  const variants = value.anyOf || value.oneOf;
  if (variants)
    return variants.flatMap((variant) => {
      const resolved = resolveSchema(variant, document);
      return schemaFields(
        variant,
        document,
        variants.length > 2 && resolved.title
          ? `${prefix} (${resolved.title})`
          : prefix,
        depth + 1,
      );
    });
  return Object.entries(value.properties || {}).flatMap(([name, field]) => {
    const resolved = resolveSchema(field, document);
    const path = prefix ? `${prefix}.${name}` : name;
    const rules = [
      resolved.description,
      resolved.format,
      ...[resolved, ...(resolved.anyOf || resolved.oneOf || [])].flatMap(
        (source) =>
          [
            "minimum",
            "maximum",
            "exclusiveMinimum",
            "minLength",
            "maxLength",
            "minItems",
            "maxItems",
            "pattern",
          ].flatMap((key) => {
            const rule = resolveSchema(source, document)[key as keyof Schema];
            return rule === undefined ? [] : [`${key}: ${String(rule)}`];
          }),
      ),
      ...(resolved.additionalProperties === false
        ? ["additionalProperties: false"]
        : []),
    ]
      .filter(Boolean)
      .join("; ");
    return [
      {
        name: path,
        type: schemaType(resolved, document),
        required: value.required?.includes(name) || false,
        defaultValue:
          resolved.default === undefined
            ? "—"
            : JSON.stringify(resolved.default),
        rules,
      },
      ...schemaFields(resolved, document, path, depth + 1),
    ];
  });
}

export const taskRequests: Record<string, object> = {
  image: {
    model: "mock-image",
    capability: "image",
    parameters: { prompt: "a blue planet", size: "512x512", n: 1 },
  },
  tts: {
    model: "mock-tts",
    capability: "tts",
    parameters: { input: "Hello", voice: "alloy", response_format: "wav" },
  },
  asr: {
    model: "mock-asr",
    capability: "asr",
    parameters: { file_id: "uploaded-audio-id", language: "zh" },
  },
  pronunciation: {
    model: "pronunciada-zh",
    capability: "pronunciation",
    parameters: {
      file_id: "uploaded-audio-id",
      language: "en",
      reference_text: "Hello, world!",
    },
  },
  video: {
    model: "your-video-model",
    capability: "video",
    parameters: {
      operation: "image_to_video",
      image_file_id: "uploaded-image-id",
      prompt: "Slow camera movement",
    },
  },
  subtitle: {
    model: "your-subtitle-model",
    capability: "subtitle",
    parameters: { file_id: "uploaded-audio-id", text: "Hello" },
  },
};

export const taskExample = {
  id: "task-id",
  model: "mock-image",
  capability: "image",
  status: "queued",
  progress: 0,
  result: null,
  error: null,
  cancel_requested: false,
  created_at: 1794614400,
  started_at: null,
  finished_at: null,
  expires_at: 1795219200,
  request_id: "request-id",
  execution_metadata: {},
};

export const fileExample = {
  id: "file-id",
  filename: "mock-image-1.png",
  media_type: "image/png",
  size: 2048,
  created_at: 1794614401,
  expires_at: 1795219201,
  task_id: "task-id",
  url: "/v1/files/file-id/content",
};

export const taskSuccessExample = {
  ...taskExample,
  status: "succeeded",
  progress: 100,
  started_at: 1794614401,
  finished_at: 1794614402,
  result: { mock: true, files: [fileExample] },
};

export const endpointDescriptions: Record<
  string,
  { key: string; note: string }
> = {
  "get /v1/models": { key: "docEndpointModels", note: "docModels" },
  "post /v1/chat/completions": { key: "docEndpointChat", note: "docChat" },
  "post /v1/images/generations": { key: "docEndpointImage", note: "docImage" },
  "post /v1/audio/speech": { key: "docEndpointSpeech", note: "docSpeech" },
  "post /v1/audio/transcriptions": {
    key: "docEndpointTranscription",
    note: "docTranscription",
  },
  "post /v1/audio/pronunciation": {
    key: "docEndpointPronunciation",
    note: "docPronunciation",
  },
  "post /v1/tasks": { key: "docEndpointTaskCreate", note: "docSubmit" },
  "get /v1/tasks": { key: "docEndpointTaskList", note: "docTaskList" },
  "get /v1/tasks/{task_id}": { key: "docEndpointTaskGet", note: "docTaskGet" },
  "post /v1/tasks/{task_id}/cancel": {
    key: "docEndpointTaskCancel",
    note: "docCancel",
  },
  "post /v1/tasks/{task_id}/retry": {
    key: "docEndpointTaskRetry",
    note: "docRetry",
  },
  "post /v1/files": {
    key: "docEndpointFileUpload",
    note: "docFileUploadRules",
  },
  "get /v1/files": { key: "docEndpointFileList", note: "docFileListRules" },
  "get /v1/files/{file_id}": {
    key: "docEndpointFileGet",
    note: "docFileGetRules",
  },
  "get /v1/files/{file_id}/content": {
    key: "docEndpointFileContent",
    note: "docDownload",
  },
  "delete /v1/files/{file_id}": {
    key: "docEndpointFileDelete",
    note: "docFileDeleteRules",
  },
};
