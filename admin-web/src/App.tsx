import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Spin } from "antd";
import { useAuth } from "./auth";
const AppLayout = lazy(() => import("./components/AppLayout"));

// 路由级懒加载：antd 组件按页进 chunk，首屏（登录）只带用到的那部分
const LoginPage = lazy(() => import("./pages/LoginPage"));
const AssetsPage = lazy(() => import("./pages/AssetsPage"));
const CategoriesPage = lazy(() => import("./pages/CategoriesPage"));
const TagsPage = lazy(() => import("./pages/TagsPage"));
const TemplatesPage = lazy(() => import("./pages/TemplatesPage"));
const TemplateEditPage = lazy(() => import("./pages/TemplateEditPage"));
const AuditPage = lazy(() => import("./pages/AuditPage"));
const AccountsPage = lazy(() => import("./pages/AccountsPage"));
const BgmPage = lazy(() => import("./pages/BgmPage"));

function Page({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<div style={{ display: "grid", placeItems: "center", padding: 120 }}><Spin size="large" /></div>}>{children}</Suspense>;
}

export default function App() {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div style={{ display: "grid", placeItems: "center", height: "100vh" }}>
        <Spin size="large" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <Routes>
        <Route path="/login" element={<Page><LoginPage /></Page>} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={<Navigate to="/assets" replace />} />
      <Route element={<Page><AppLayout /></Page>}>
        <Route path="/assets" element={<Page><AssetsPage /></Page>} />
        <Route path="/categories" element={<Page><CategoriesPage /></Page>} />
        <Route path="/tags" element={<Page><TagsPage /></Page>} />
        <Route path="/templates" element={<Page><TemplatesPage /></Page>} />
        <Route path="/templates/:id/edit" element={<Page><TemplateEditPage /></Page>} />
        <Route path="/audit-logs" element={<Page><AuditPage /></Page>} />
        <Route path="/bgm" element={<Page><BgmPage /></Page>} />
        <Route path="/accounts" element={<Page><AccountsPage /></Page>} />
        <Route path="*" element={<Navigate to="/assets" replace />} />
      </Route>
    </Routes>
  );
}
