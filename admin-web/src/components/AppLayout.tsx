// 全局布局：顶栏 + 侧栏（220px，可折叠 64px 图标模式）（PRD 4.1）。

import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Layout, Dropdown, Button, Input, Space, Typography, Tooltip } from "antd";
import {
  LayoutGrid,
  FolderTree,
  Tags,
  Clapperboard,
  ScrollText,
  PanelLeftClose,
  PanelLeftOpen,
  LogOut,
  ChevronDown,
  Users,
  Music,
} from "lucide-react";
import { useAuth } from "../auth";

const { Sider, Header, Content } = Layout;

interface NavItem {
  key: string;
  label: string;
  to: string;
  icon: React.ReactNode;
  adminOnly?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  // 概览为 P1（PRD C-04），本期不出现菜单，避免死链
  { key: "assets", label: "素材库", to: "/assets", icon: <LayoutGrid size={20} /> },
  { key: "categories", label: "分类管理", to: "/categories", icon: <FolderTree size={20} /> },
  { key: "tags", label: "标签管理", to: "/tags", icon: <Tags size={20} /> },
  { key: "templates", label: "模板管理", to: "/templates", icon: <Clapperboard size={20} /> },
  { key: "bgm", label: "BGM 曲库", to: "/bgm", icon: <Music size={20} /> },
  { key: "audit", label: "操作日志", to: "/audit-logs", icon: <ScrollText size={20} /> },
  { key: "accounts", label: "账号管理", to: "/accounts", icon: <Users size={20} />, adminOnly: true },
];

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const { me, logout } = useAuth();
  const [globalKeyword, setGlobalKeyword] = useState("");

  // 1024–1279 折叠为 64px 图标栏（DEV 6.3）——用媒体查询变量实现
  const effectiveCollapsed =
    collapsed ||
    (typeof window !== "undefined" &&
      window.innerWidth >= 1024 &&
      window.innerWidth < 1280);

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        width={220}
        collapsedWidth={64}
        collapsed={effectiveCollapsed}
        trigger={null}
        style={{
          background: "var(--fill-2)",
          borderRight: "1px solid var(--border-1)",
          position: "sticky",
          top: 0,
          height: "100vh",
          overflow: "auto",
        }}
      >
        <div
          style={{
            height: 56,
            display: "flex",
            alignItems: "center",
            gap: 8,
            padding: "0 16px",
            borderBottom: "1px solid var(--border-1)",
          }}
        >
          <div
            style={{
              width: 28,
              height: 28,
              borderRadius: 8,
              background: "linear-gradient(135deg, var(--brand-700), var(--brand-500))",
              flexShrink: 0,
            }}
          />
          {!effectiveCollapsed && (
            <Typography.Text strong style={{ fontSize: 15 }}>
              引知智影 · 运营后台
            </Typography.Text>
          )}
        </div>
        <nav style={{ padding: "12px 8px" }}>
          {NAV_ITEMS.filter((item) => !item.adminOnly || me?.role === "admin").map((item) => (
            <NavLink key={item.key} to={item.to} style={{ textDecoration: "none" }}>
              {({ isActive }) => (
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    height: 40,
                    padding: "0 12px",
                    marginBottom: 4,
                    borderRadius: 8,
                    color: isActive ? "var(--brand-600)" : "var(--text-2)",
                    background: isActive ? "var(--brand-50)" : "transparent",
                    borderLeft: isActive ? "3px solid var(--brand-600)" : "3px solid transparent",
                    fontWeight: isActive ? 500 : 400,
                    cursor: "pointer",
                    transition: "background var(--motion-fast)",
                  }}
                >
                  {item.icon}
                  {!effectiveCollapsed && <span>{item.label}</span>}
                </div>
              )}
            </NavLink>
          ))}
        </nav>
      </Sider>
      <Layout>
        <Header
          style={{
            background: "var(--fill-2)",
            borderBottom: "1px solid var(--border-1)",
            height: 56,
            lineHeight: "56px",
            padding: "0 20px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            position: "sticky",
            top: 0,
            zIndex: 10,
          }}
        >
          <Space>
            <Button
              type="text"
              size="small"
              aria-label={effectiveCollapsed ? "展开导航" : "收起导航"}
              onClick={() => setCollapsed((c) => !c)}
              icon={
                effectiveCollapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />
              }
            />
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>
              {NAV_ITEMS.find((i) => location.pathname.startsWith(i.to))?.label ?? ""}
            </Typography.Text>
          </Space>
          {/* 顶部全局搜索（F-07）：回车跳转素材库并按关键词过滤 */}
          <Input.Search
            allowClear
            size="small"
            style={{ width: 240 }}
            placeholder="搜索素材 / 标签…（按 / 聚焦）"
            value={globalKeyword}
            onChange={(e) => setGlobalKeyword(e.target.value)}
            onSearch={(v) =>
              navigate(v.trim() ? `/assets?keyword=${encodeURIComponent(v.trim())}` : "/assets")
            }
          />
          <Dropdown
            menu={{
              items: [
                {
                  key: "logout",
                  label: "退出登录",
                  icon: <LogOut size={16} />,
                  onClick: () => void logout(),
                },
              ],
            }}
          >
            <Button type="text">
              <Space size={6}>
                <span
                  style={{
                    width: 26,
                    height: 26,
                    borderRadius: "50%",
                    background: "var(--brand-50)",
                    color: "var(--brand-600)",
                    display: "inline-grid",
                    placeItems: "center",
                    fontSize: 13,
                    fontWeight: 600,
                  }}
                >
                  {(me?.username ?? "运").slice(0, 1).toUpperCase()}
                </span>
                <span style={{ color: "var(--text-1)" }}>{me?.username}</span>
                <Tooltip title={me?.role === "admin" ? "管理员" : "运营"}>
                  <span className="caption-2" style={{ color: "var(--text-3)" }}>
                    {me?.role === "admin" ? "管理员" : "运营"}
                  </span>
                </Tooltip>
                <ChevronDown size={14} />
              </Space>
            </Button>
          </Dropdown>
        </Header>
        <Content
          style={{
            maxWidth: 1440,
            width: "100%",
            margin: "0 auto",
            padding: "20px 24px 40px",
          }}
        >
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
