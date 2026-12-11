import { Button, Card, Space, message } from "antd";
import { CopyOutlined } from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import { Copy } from "../components";

export function AiDocumentation() {
  const { t } = useTranslation();
  const entry = window.location.origin + "/llms.txt";
  const prompt = t("aiDocsPrompt", { entry });
  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(prompt);
      void message.success(t("copied"));
    } catch {
      void message.error(t("aiDocsCopyFailed"));
    }
  }
  return (
    <Card className="ai-documentation" title={<h2>{t("aiDocsTitle")}</h2>}>
      <p>{t("aiDocsDescription")}</p>
      <div className="base-url">
        <a href="/llms.txt" target="_blank" rel="noreferrer">
          <code>{entry}</code>
        </a>
        <Copy text={entry} />
      </div>
      <Space wrap className="ai-docs-actions">
        <Button
          type="primary"
          icon={<CopyOutlined aria-hidden="true" />}
          onClick={() => void copyPrompt()}
        >
          {t("aiDocsCopyPrompt")}
        </Button>
        <a href="/llms-full.txt" target="_blank" rel="noreferrer">
          {t("aiDocsFull")} ↗
        </a>
        <a href="/ai-docs/openapi.json" target="_blank" rel="noreferrer">
          {t("aiDocsSchema")} ↗
        </a>
        <a href="/ai-docs/agent.md" target="_blank" rel="noreferrer">
          {t("aiDocsHandoff")} ↗
        </a>
      </Space>
      <p className="muted">{t("aiDocsAccess")}</p>
      <p className="muted">{t("aiDocsReachability")}</p>
    </Card>
  );
}
