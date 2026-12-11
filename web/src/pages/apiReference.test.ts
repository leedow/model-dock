import { describe, expect, it } from "vitest";
import { schemaFields, type OpenAPI } from "./apiReference";

const document: OpenAPI = {
  paths: {},
  components: {
    schemas: {
      File: {
        type: "object",
        required: ["id"],
        properties: { id: { type: "string" } },
      },
    },
  },
};

describe("API reference schema presentation", () => {
  it("resolves nested array references and preserves required fields", () => {
    const fields = schemaFields(
      {
        properties: {
          files: {
            type: "array",
            items: { $ref: "#/components/schemas/File" },
          },
        },
      },
      document,
    );
    expect(fields.map((f) => [f.name, f.type, f.required])).toEqual([
      ["files", "array<object>", false],
      ["files[].id", "string", true],
    ]);
  });

  it("shows numeric constraints inside nullable branches and false defaults", () => {
    const fields = schemaFields(
      {
        properties: {
          temperature: {
            anyOf: [
              { type: "number", minimum: 0, maximum: 2 },
              { type: "null" },
            ],
            default: null,
          },
          stream: { type: "boolean", default: false },
        },
      },
      document,
    );
    expect(fields[0]).toMatchObject({
      type: "number | null",
      defaultValue: "null",
      rules: "minimum: 0; maximum: 2",
    });
    expect(fields[1].defaultValue).toBe("false");
  });

  it("keeps fields in distinct task parameter variants separate", () => {
    const fields = schemaFields(
      {
        anyOf: ["image", "tts", "video"].map((title) => ({
          title,
          properties: { prompt: { type: "string" } },
        })),
      },
      document,
      "parameters",
    );
    expect(new Set(fields.map((f) => f.name)).size).toBe(3);
  });
});
