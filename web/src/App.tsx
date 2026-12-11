import { ProvidersPage } from "./pages/Providers";
import { type ReactNode, useEffect, useRef, useState } from "react";
import {
  BrowserRouter,
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import {
  Alert,
  Avatar,
  Button,
  ConfigProvider,
  Drawer,
  Dropdown,
  Form,
  Input,
  Select,
  Spin,
  Tag,
  Tooltip,
  theme,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import enUS from "antd/locale/en_US";
import {
  ApiOutlined,
  AppstoreOutlined,
  AudioOutlined,
  BookOutlined,
  CloudServerOutlined,
  CloseOutlined,
  CodeOutlined,
  DatabaseOutlined,
  DownOutlined,
  FileOutlined,
  GlobalOutlined,
  KeyOutlined,
  LogoutOutlined,
  MenuOutlined,
  SettingOutlined,
  SunOutlined,
  MoonOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  UnorderedListOutlined,
} from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import { useAuth } from "./hooks";
import { OverviewPage } from "./pages/Overview";
import { ModelsPage } from "./pages/Models";
import { AdaptersPage } from "./pages/Adapters";
import { PlaygroundPage } from "./pages/Playground";
import {
  FilesPage,
  KeysPage,
  LogsPage,
  TasksPage,
  UsersPage,
} from "./pages/Operations";
import { DocsPage, SettingsPage } from "./pages/Documentation";

const navigation = [
  { key: "overview", path: "/", icon: <AppstoreOutlined aria-hidden="true" /> },
  {
    key: "models",
    path: "/models",
    icon: <CloudServerOutlined aria-hidden="true" />,
  },
  {
    key: "playground",
    path: "/playground",
    icon: <CodeOutlined aria-hidden="true" />,
  },
  {
    key: "tasks",
    path: "/tasks",
    icon: <UnorderedListOutlined aria-hidden="true" />,
  },
  { key: "files", path: "/files", icon: <FileOutlined aria-hidden="true" /> },
  { key: "keys", path: "/keys", icon: <KeyOutlined aria-hidden="true" /> },
  { key: "logs", path: "/logs", icon: <DatabaseOutlined aria-hidden="true" /> },
  {
    key: "adapters",
    path: "/adapters",
    icon: <ApiOutlined aria-hidden="true" />,
  },
  {
    key: "providers",
    path: "/providers",
    icon: <ApiOutlined aria-hidden="true" />,
  },
  { key: "users", path: "/users", icon: <TeamOutlined aria-hidden="true" /> },
  {
    key: "docs",
    path: "/documentation",
    icon: <BookOutlined aria-hidden="true" />,
  },
];
function Brand({ onClick }: { onClick?: () => void }) {
  return (
    <Link to="/" className="brand" onClick={onClick}>
      <span className="brand-mark">
        <ApiOutlined aria-hidden="true" />
      </span>
      <span>
        Model<span className="brand-light">Dock</span>
        <sup>LOCAL</sup>
      </span>
    </Link>
  );
}
function AppearanceControls({
  dark,
  onToggle,
}: {
  dark: boolean;
  onToggle: () => void;
}) {
  const { t, i18n } = useTranslation();
  return (
    <div className="appearance-controls">
      <Tooltip title={t("language")}>
        <Select
          aria-label={t("language")}
          size="small"
          value={i18n.language}
          suffixIcon={<GlobalOutlined aria-hidden="true" />}
          options={[
            { value: "zh", label: "中文" },
            { value: "en", label: "EN" },
          ]}
          onChange={(value) => {
            localStorage.setItem("modeldock.language", value);
            void i18n.changeLanguage(value);
          }}
        />
      </Tooltip>
      <Tooltip title={t("theme")}>
        <Button
          aria-label={t("theme")}
          size="small"
          type="text"
          icon={
            dark ? (
              <SunOutlined aria-hidden="true" />
            ) : (
              <MoonOutlined aria-hidden="true" />
            )
          }
          onClick={onToggle}
        />
      </Tooltip>
    </div>
  );
}
function Login({ preferences }: { preferences: ReactNode }) {
  const { t } = useTranslation();
  const { login } = useAuth();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  return (
    <div className="login">
      <div className="login-controls">{preferences}</div>
      <section className="login-story">
        <Brand />
        <div className="login-pitch">
          <Tag color="purple">SELF-HOSTED AI INFRASTRUCTURE</Tag>
          <h1>{t("loginTitle")}</h1>
          <p>{t("loginSub")}</p>
          <div className="model-orbit">
            <div className="orbit-ring r1" />
            <div className="orbit-ring r2" />
            <div className="orbit-core">
              <ApiOutlined aria-hidden="true" />
            </div>
            <span className="orbit-node n1">
              <CodeOutlined aria-hidden="true" />
            </span>
            <span className="orbit-node n2">
              <AudioOutlined aria-hidden="true" />
            </span>
            <span className="orbit-node n3">
              <ThunderboltOutlined aria-hidden="true" />
            </span>
          </div>
          <div className="story-features">
            <span>OpenAI compatible</span>
            <span>Adapter powered</span>
            <span>Locally owned</span>
          </div>
        </div>
        <small>MODE L D O C K / YOUR MODELS. YOUR INFRASTRUCTURE.</small>
      </section>
      <section className="login-form">
        <div className="login-card">
          <span className="eyebrow">WELCOME TO YOUR WORKSPACE</span>
          <h2>{t("loginWelcome")}</h2>
          <p>{t("loginCaption")}</p>
          {error && <Alert showIcon type="error" message={error} />}
          <Form
            layout="vertical"
            onFinish={async (values) => {
              setBusy(true);
              setError("");
              try {
                await login(values.username, values.password);
              } catch (error) {
                setError((error as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <Form.Item
              name="username"
              label={t("username")}
              rules={[{ required: true, message: t("required") }]}
            >
              <Input size="large" autoComplete="username" placeholder="admin" />
            </Form.Item>
            <Form.Item
              name="password"
              label={t("password")}
              rules={[{ required: true, message: t("required") }]}
            >
              <Input.Password size="large" autoComplete="current-password" />
            </Form.Item>
            <Button
              type="primary"
              size="large"
              block
              htmlType="submit"
              loading={busy}
            >
              {t("signIn")} →
            </Button>
          </Form>
          <p className="login-help">{t("loginHelp")}</p>
          <div className="secure-label">
            <span className="green-dot" /> LOCAL DEPLOYMENT · PRIVATE BY DESIGN
          </div>
        </div>
      </section>
    </div>
  );
}
function SidebarContent({
  preferences,
  onNavigate,
}: {
  preferences: ReactNode;
  onNavigate?: () => void;
}) {
  const { user, logout } = useAuth();
  const { t } = useTranslation();
  return (
    <>
      <div className="workspace-switch">
        <span className="workspace-avatar">M</span>
        <div>
          <strong>ModelDock</strong>
          <span>{t("workspace")}</span>
        </div>
        <Tag>LOCAL</Tag>
      </div>
      <div className="nav-label">{t("workspace")}</div>
      <nav aria-label={t("navigationMenu")}>
        {navigation
          .filter(
            (n) =>
              !["users", "providers"].includes(n.key) || user?.role === "admin",
          )
          .map((item, index) => (
            <div key={item.key}>
              {index === 5 && (
                <div className="nav-label manage-label">{t("manage")}</div>
              )}
              <NavLink
                to={item.path}
                aria-label={t(item.key)}
                end={item.path === "/"}
                onClick={onNavigate}
                className={({ isActive }) =>
                  "nav-item " + (isActive ? "selected" : "")
                }
              >
                {item.icon}
                <span>{t(item.key)}</span>
                {item.key === "playground" && (
                  <span className="nav-new">LAB</span>
                )}
              </NavLink>
            </div>
          ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="sidebar-help">
          <ThunderboltOutlined aria-hidden="true" />
          <strong>{t("help")}</strong>
          <p>{t("helpText")}</p>
          <Link to="/documentation" onClick={onNavigate}>
            {t("goDocs")} ↗
          </Link>
        </div>
        <NavLink to="/settings" className="nav-item" onClick={onNavigate}>
          <SettingOutlined aria-hidden="true" />
          {t("settings")}
        </NavLink>
        <div className="sidebar-controls">
          <Dropdown
            trigger={["click"]}
            placement="topLeft"
            menu={{
              items: [
                {
                  key: "settings",
                  label: (
                    <Link to="/settings" onClick={onNavigate}>
                      {t("settings")}
                    </Link>
                  ),
                  icon: <SettingOutlined aria-hidden="true" />,
                },
                {
                  key: "logout",
                  label: t("logout"),
                  icon: <LogoutOutlined aria-hidden="true" />,
                  onClick: () => void logout(),
                },
              ],
            }}
          >
            <button
              className="profile-button"
              type="button"
              aria-haspopup="menu"
            >
              <Avatar size={26} className="profile-avatar" aria-hidden="true">
                {user?.username.slice(0, 1).toUpperCase()}
              </Avatar>
              <span className="profile-name">{user?.username}</span>
              <DownOutlined aria-hidden="true" />
            </button>
          </Dropdown>
          {preferences}
        </div>
        <div className="sidebar-footer">
          <span className="green-dot" />
          {t("build")}
        </div>
      </div>
    </>
  );
}
function Shell({ preferences }: { preferences: ReactNode }) {
  const { user } = useAuth();
  const { t } = useTranslation();
  const [navigationOpen, setNavigationOpen] = useState(false);
  const navigationTrigger = useRef<HTMLButtonElement>(null);
  const location = useLocation();
  useEffect(() => {
    setNavigationOpen(false);
  }, [location.pathname]);
  useEffect(() => {
    const viewport = window.matchMedia("(max-width: 760px)");
    const closeOnDesktop = (event: MediaQueryListEvent) => {
      if (!event.matches) setNavigationOpen(false);
    };
    viewport.addEventListener("change", closeOnDesktop);
    return () => viewport.removeEventListener("change", closeOnDesktop);
  }, []);
  const closeNavigation = () => setNavigationOpen(false);
  const dismissNavigation = () => {
    closeNavigation();
    requestAnimationFrame(() =>
      navigationTrigger.current?.focus({ preventScroll: true }),
    );
  };
  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label={t("navigationMenu")}>
        <Brand />
        <SidebarContent preferences={preferences} />
      </aside>
      <Drawer
        aria-label={t("navigationMenu")}
        className="navigation-drawer"
        placement="left"
        width={232}
        open={navigationOpen}
        onClose={dismissNavigation}
        closable={false}
        destroyOnClose
        title={<Brand onClick={closeNavigation} />}
        extra={
          <Button
            type="text"
            icon={<CloseOutlined aria-hidden="true" />}
            aria-label={t("closeNavigation")}
            onClick={dismissNavigation}
          />
        }
      >
        <div className="sidebar drawer-sidebar">
          <SidebarContent
            preferences={preferences}
            onNavigate={closeNavigation}
          />
        </div>
      </Drawer>
      <div className="main-shell">
        <main className="page-content">
          <div className="mobile-navigation">
            <Button
              ref={navigationTrigger}
              aria-expanded={navigationOpen}
              aria-haspopup="dialog"
              icon={<MenuOutlined aria-hidden="true" />}
              onClick={() => setNavigationOpen(true)}
            >
              {t("navigationMenu")}
            </Button>
          </div>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route
              path="/providers"
              element={
                user?.role === "admin" ? (
                  <ProvidersPage />
                ) : (
                  <Navigate to="/" replace />
                )
              }
            />
            <Route path="/models" element={<ModelsPage />} />
            <Route path="/adapters" element={<AdaptersPage />} />
            <Route path="/playground" element={<PlaygroundPage />} />
            <Route path="/tasks" element={<TasksPage />} />
            <Route path="/files" element={<FilesPage />} />
            <Route path="/keys" element={<KeysPage />} />
            <Route path="/logs" element={<LogsPage />} />
            <Route
              path="/users"
              element={
                user?.role === "admin" ? (
                  <UsersPage />
                ) : (
                  <Navigate to="/" replace />
                )
              }
            />
            <Route path="/documentation" element={<DocsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          <footer className="page-footer">
            <span>
              ModelDock <span className="muted">/</span> Open infrastructure for
              every model.
            </span>
            <span>{t("retention")}</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
export function App() {
  const { loading, user } = useAuth();
  const { i18n } = useTranslation();
  const [appearance, setAppearance] = useState(
    localStorage.getItem("modeldock.theme") || "light",
  );
  const dark = appearance === "dark";
  useEffect(() => {
    document.documentElement.dataset.theme = appearance;
    localStorage.setItem("modeldock.theme", appearance);
  }, [appearance]);
  const preferences = (
    <AppearanceControls
      dark={dark}
      onToggle={() => setAppearance(dark ? "light" : "dark")}
    />
  );
  return (
    <ConfigProvider
      button={{ autoInsertSpace: false }}
      locale={i18n.language === "en" ? enUS : zhCN}
      theme={{
        algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: "#7654ed",
          borderRadius: 9,
          fontFamily:
            'Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
          colorBgLayout: dark ? "#111827" : "#f6f7fb",
          fontSize: 13,
        },
        components: {
          Table: {
            headerBg: dark ? "#1d2637" : "#fafbfe",
            headerColor: dark ? "#aeb9cc" : "#7d8799",
            cellPaddingBlock: 16,
          },
          Button: { primaryShadow: "0 3px 7px #7654ed20" },
        },
      }}
    >
      <BrowserRouter>
        {loading ? (
          <div className="boot">
            <Spin size="large" />
          </div>
        ) : user ? (
          <Shell preferences={preferences} />
        ) : (
          <Login preferences={preferences} />
        )}
      </BrowserRouter>
    </ConfigProvider>
  );
}
