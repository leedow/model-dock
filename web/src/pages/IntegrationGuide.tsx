import { Card, Table } from "antd";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Copy } from "../components";

export function IntegrationGuide({
  onViewExample,
}: {
  onViewExample: () => void;
}) {
  const { t } = useTranslation();
  const origin = window.location.origin;
  return (
    <Card className="integration-guide" title={<h2>{t("docGuideTitle")}</h2>}>
      <p>{t("docGuideIntro")}</p>
      <ol className="integration-steps">
        {["Ready", "Key", "Discover", "Input", "Wait", "Result"].map((step) => (
          <li key={step}>
            <h3>{t(`docGuide${step}Title`)}</h3>
            <p>{t(`docGuide${step}`)}</p>
            {step === "Key" && (
              <>
                <Link to="/keys">{t("keys")} →</Link>
                <div className="base-url">
                  <code>{origin}</code>
                  <Copy text={origin} />
                </div>
              </>
            )}
          </li>
        ))}
      </ol>
      <h3>{t("docGuideRoutes")}</h3>
      <Table
        size="small"
        pagination={false}
        rowKey="key"
        scroll={{ x: 560 }}
        columns={[
          { title: t("docGuideScenario"), dataIndex: "scenario", width: 130 },
          { title: t("docGuideFlow"), dataIndex: "flow" },
        ]}
        dataSource={[
          ["chat", "Chat"],
          ["image", "Image"],
          ["tts", "Speech"],
          ["asr", "Asr"],
          ["pronunciation", "Pronunciation"],
          ["video", "Video"],
          ["subtitle", "Subtitle"],
        ].map(([key, flow]) => ({
          key,
          scenario: t(key),
          flow: t(`docGuide${flow}Flow`),
        }))}
      />
      <p className="integration-example-link">
        <a href="#integration-examples" onClick={onViewExample}>
          {t("docGuideExamplesLink")} <span aria-hidden="true">↓</span>
        </a>
      </p>
    </Card>
  );
}
