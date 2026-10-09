// 账号管理（C-05）：仅管理员可见。新建账号 / 重置密码 / 启用停用。
// 自己不能停自己（前端置灰，后端会拦）。

import { useState } from "react";
import {
  Button, Card, Empty, Form, Input, Modal, Popconfirm, Select,
  Space, Table, Tag, Typography, message,
} from "antd";
import { Plus, KeyRound, Power, PowerOff } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { accountsApi } from "../api/resources";
import type { AdminAccount } from "../api/types";
import { useAuth } from "../auth";

function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("zh-CN", { hour12: false });
}

export default function AccountsPage() {
  const { me } = useAuth();
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [resetTarget, setResetTarget] = useState<AdminAccount | null>(null);
  const [createForm] = Form.useForm();
  const [resetForm] = Form.useForm();

  const isAdmin = me?.role === "admin";

  const q = useQuery({
    queryKey: ["accounts"],
    queryFn: accountsApi.list,
    enabled: isAdmin,
  });

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["accounts"] });

  const createMut = useMutation({
    mutationFn: (v: { username: string; password: string; role: "admin" | "operator" }) =>
      accountsApi.create(v),
    onSuccess: () => {
      message.success("账号已创建");
      setCreateOpen(false);
      createForm.resetFields();
      invalidate();
    },
  });

  const resetMut = useMutation({
    mutationFn: (v: { id: string; new_password: string }) =>
      accountsApi.resetPassword(v.id, v.new_password),
    onSuccess: () => {
      message.success("密码已重置");
      setResetTarget(null);
      resetForm.resetFields();
    },
  });

  const statusMut = useMutation({
    mutationFn: (v: { id: string; action: "enable" | "disable" }) =>
      accountsApi.setStatus(v.id, v.action),
    onSuccess: (_d, v) => {
      message.success(v.action === "disable" ? "已停用" : "已启用");
      invalidate();
    },
  });

  if (!isAdmin) {
    return (
      <Card>
        <Empty description="只有管理员能管理账号" />
      </Card>
    );
  }

  const items = q.data?.items ?? [];

  const columns = [
    {
      title: "用户名",
      dataIndex: "username",
      key: "username",
      render: (t: string, r: AdminAccount) => (
        <Space>
          <span>{t}</span>
          {me?.id === r.id && <Tag color="blue">我</Tag>}
        </Space>
      ),
    },
    {
      title: "角色",
      dataIndex: "role_name",
      key: "role",
      render: (t: string) => <Tag color={t === "管理员" ? "purple" : "default"}>{t}</Tag>,
    },
    {
      title: "状态",
      dataIndex: "status",
      key: "status",
      render: (s: string, r: AdminAccount) => (
        <Tag color={s === "active" ? "green" : "red"}>{r.status_name}</Tag>
      ),
    },
    {
      title: "最后登录",
      dataIndex: "last_login_at",
      key: "last_login_at",
      render: (t: string | null) => formatDateTime(t),
    },
    {
      title: "操作",
      key: "actions",
      render: (_: unknown, r: AdminAccount) => {
        const isSelf = me?.id === r.id;
        const disabled = r.status === "disabled";
        return (
          <Space>
            <Button
              type="link"
              size="small"
              icon={<KeyRound size={14} />}
              onClick={() => {
                setResetTarget(r);
                resetForm.resetFields();
              }}
            >
              重置密码
            </Button>
            <Popconfirm
              title={disabled ? "确定启用这个账号？" : "确定停用这个账号？"}
              okText="确定"
              cancelText="取消"
              disabled={isSelf}
              onConfirm={() =>
                statusMut.mutate({ id: r.id, action: disabled ? "enable" : "disable" })
              }
            >
              <Button
                type="link"
                size="small"
                danger={!disabled}
                disabled={isSelf}
                title={isSelf ? "不能停用自己的账号" : undefined}
                icon={disabled ? <Power size={14} /> : <PowerOff size={14} />}
              >
                {disabled ? "启用" : "停用"}
              </Button>
            </Popconfirm>
          </Space>
        );
      },
    },
  ];

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>
          账号管理
        </Typography.Title>
        <Button type="primary" icon={<Plus size={16} />} onClick={() => setCreateOpen(true)}>
          新建账号
        </Button>
      </div>

      <Card>
        <Table
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={q.isLoading}
          pagination={false}
        />
      </Card>

      {/* 新建账号 */}
      <Modal
        title="新建账号"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => createForm.submit()}
        okText="创建"
        cancelText="取消"
        confirmLoading={createMut.isPending}
        destroyOnClose
      >
        <Form
          form={createForm}
          layout="vertical"
          onFinish={(v) =>
            createMut.mutate({ username: v.username.trim(), password: v.password, role: v.role })
          }
        >
          <Form.Item
            name="username"
            label="用户名"
            rules={[
              { required: true, message: "请输入用户名" },
              { min: 3, message: "至少 3 个字符" },
              { max: 32, message: "最多 32 个字符" },
            ]}
          >
            <Input placeholder="例如：zhangsan" autoComplete="off" />
          </Form.Item>
          <Form.Item
            name="password"
            label="密码"
            rules={[
              { required: true, message: "请设置密码" },
              { min: 8, message: "密码至少 8 位" },
            ]}
          >
            <Input.Password placeholder="至少 8 位" autoComplete="new-password" />
          </Form.Item>
          <Form.Item name="role" label="角色" initialValue="operator">
            <Select
              options={[
                { value: "operator", label: "运营" },
                { value: "admin", label: "管理员" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* 重置密码 */}
      <Modal
        title={`重置密码（${resetTarget?.username ?? ""}）`}
        open={!!resetTarget}
        onCancel={() => setResetTarget(null)}
        onOk={() => resetForm.submit()}
        okText="重置"
        cancelText="取消"
        confirmLoading={resetMut.isPending}
        destroyOnClose
      >
        <Form
          form={resetForm}
          layout="vertical"
          onFinish={(v) =>
            resetTarget && resetMut.mutate({ id: resetTarget.id, new_password: v.new_password })
          }
        >
          <Form.Item
            name="new_password"
            label="新密码"
            rules={[
              { required: true, message: "请输入新密码" },
              { min: 8, message: "密码至少 8 位" },
            ]}
          >
            <Input.Password placeholder="至少 8 位" autoComplete="new-password" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
