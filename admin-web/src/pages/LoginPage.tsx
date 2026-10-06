// 登录页：居中卡片（PRD 4.2），锁定提示与错误行内展示（C-01）。

import { useState } from "react";
import { Alert, Button, Card, Input, Space, Typography } from "antd";
import { KeyRound, User } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { authApi } from "../api/resources";
import { tokenStore, BizHttpError } from "../api/client";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const queryClient = useQueryClient();

  const submit = async () => {
    if (!username.trim() || !password) {
      setError("请输入账号和密码");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const pair = await authApi.login(username.trim(), password);
      tokenStore.save(pair.access_token, pair.refresh_token);
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      location.href = "/assets";
    } catch (err) {
      setError(err instanceof BizHttpError ? err.message : "登录失败，请稍后重试");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        background:
          "radial-gradient(600px 400px at 15% 20%, var(--brand-50), transparent), " +
          "radial-gradient(500px 380px at 85% 80%, #ECFEFF, transparent), var(--fill-1)",
      }}
    >
      <Card
        style={{
          width: 380,
          borderRadius: 16,
          boxShadow: "var(--shadow-modal)",
          padding: "12px 4px",
        }}
      >
        <div style={{ textAlign: "center", marginBottom: 24 }}>
          <div
            style={{
              width: 44,
              height: 44,
              margin: "0 auto 12px",
              borderRadius: 12,
              background: "linear-gradient(135deg, var(--brand-700), var(--brand-500))",
            }}
          />
          <Typography.Title level={3} style={{ margin: 0 }}>
            引知智影
          </Typography.Title>
          <Typography.Text type="secondary">运营后台</Typography.Text>
        </div>

        {error && (
          <Alert
            type="error"
            message={error}
            showIcon
            style={{ marginBottom: 16 }}
            closable
            onClose={() => setError("")}
          />
        )}

        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          <Input
            prefix={<User size={16} color="var(--text-3)" />}
            placeholder="账号"
            size="large"
            value={username}
            autoComplete="username"
            onChange={(e) => setUsername(e.target.value)}
            onPressEnter={() => void submit()}
          />
          <Input.Password
            prefix={<KeyRound size={16} color="var(--text-3)" />}
            placeholder="密码"
            size="large"
            value={password}
            autoComplete="current-password"
            onChange={(e) => setPassword(e.target.value)}
            onPressEnter={() => void submit()}
          />
          <Button
            type="primary"
            size="large"
            block
            loading={loading}
            onClick={() => void submit()}
          >
            登录
          </Button>
        </Space>
      </Card>
    </div>
  );
}