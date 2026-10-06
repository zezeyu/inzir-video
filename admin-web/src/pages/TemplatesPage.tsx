// 模板列表（T-01/T-05/T-06）：样式卡片画廊 + 状态筛选 + 上下架/副本/删除。

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Button, Segmented, Typography, message, Modal, Input, Dropdown, Space, Empty, Spin,
} from "antd";
import { Plus, MoreHorizontal, CloudUpload, CloudOff, Copy, Trash2, Pencil } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { templatesApi } from "../api/resources";
import type { Template } from "../api/types";
import { BizHttpError } from "../api/client";
import TemplateStyleCard from "../components/TemplateStyleCard";
import { useEnums } from "../enums";
import { useAuth } from "../auth";

export default function TemplatesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { enums } = useEnums();
  const { me } = useAuth();
  const [status, setStatus] = useState("all");
  const [deleteTarget, setDeleteTarget] = useState<Template | null>(null);
  const [deleteName, setDeleteName] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["templates", status],
    queryFn: () => templatesApi.list({ status: status === "all" ? undefined : status }),
  });
  const items = data?.items ?? [];

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["templates"] });
  const onError = (err: unknown) =>
    message.error(err instanceof BizHttpError ? err.message : "操作失败，请稍后重试");

  const publish = useMutation({
    mutationFn: (id: string) => templatesApi.publish(id),
    onSuccess: (t) => {
      message.success(`「${t.name}」已上架（v${t.version}），桌面端下次同步后可见`);
      invalidate();
    },
    onError,
  });

  const offline = useMutation({
    mutationFn: (id: string) => templatesApi.offline(id),
    onSuccess: () => {
      message.success("已下架：桌面端下次同步后不再展示，已缓存内容不受影响");
      invalidate();
    },
    onError,
  });

  const duplicate = useMutation({
    mutationFn: (id: string) => templatesApi.duplicate(id),
    onSuccess: (t) => {
      message.success(`已创建副本「${t.name}」`);
      invalidate();
    },
    onError,
  });

  const remove = useMutation({
    mutationFn: (id: string) => templatesApi.remove(id),
    onSuccess: () => {
      message.success("模板已删除");
      setDeleteTarget(null);
      setDeleteName("");
      invalidate();
    },
    onError,
  });

  const statusTabs = [
    { label: "全部", value: "all" },
    { label: "已上架", value: "published" },
    { label: "草稿", value: "draft" },
    { label: "已下架", value: "offline" },
  ];

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16, flexWrap: "wrap", gap: 12 }}>
        <div>
          <Typography.Title level={3} className="h1" style={{ margin: 0 }}>模板管理</Typography.Title>
          <Typography.Text className="caption" type="secondary">
            智能包装模板 · 共 {data?.total ?? 0} 套
          </Typography.Text>
        </div>
        <Space>
          <Segmented value={status} onChange={(v) => setStatus(String(v))} options={statusTabs} />
          <Button
            type="primary"
            icon={<Plus size={16} />}
            onClick={() => navigate("/templates/new/edit")}
          >
            新建模板
          </Button>
        </Space>
      </div>

      {isLoading ? (
        <div style={{ display: "grid", placeItems: "center", padding: 80 }}><Spin size="large" /></div>
      ) : items.length === 0 || !enums ? (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="这个状态下还没有模板"
          style={{ padding: "64px 0" }}
        >
          <Button type="primary" icon={<Plus size={16} />} onClick={() => navigate("/templates/new/edit")}>
            新建模板
          </Button>
        </Empty>
      ) : (
        <div className="template-gallery">
          {items.map((t) => (
            <TemplateStyleCard
              key={t.id}
              template={t}
              enums={enums}
              mode="backend"
              onClick={() => navigate(`/templates/${t.id}/edit`)}
              actions={
                <Space size={4}>
                  <IconAction
                    title="编辑"
                    icon={<Pencil size={14} />}
                    onClick={(e) => { e.stopPropagation(); navigate(`/templates/${t.id}/edit`); }}
                  />
                  {t.status !== "published" && (
                    <IconAction
                      title="上架"
                      icon={<CloudUpload size={14} />}
                      onClick={(e) => { e.stopPropagation(); publish.mutate(t.id); }}
                    />
                  )}
                  {t.status === "published" && (
                    <IconAction
                      title="下架"
                      icon={<CloudOff size={14} />}
                      onClick={(e) => { e.stopPropagation(); offline.mutate(t.id); }}
                    />
                  )}
                  <Dropdown
                    trigger={["click"]}
                    menu={{
                      items: [
                        {
                          key: "duplicate",
                          label: "另存为副本",
                          icon: <Copy size={14} />,
                          onClick: () => duplicate.mutate(t.id),
                        },
                        ...(t.status === "published"
                          ? [{
                              key: "offline",
                              label: "下架",
                              icon: <CloudOff size={14} />,
                              onClick: () => offline.mutate(t.id),
                            }]
                          : []),
                        ...(me?.role === "admin"
                          ? [{
                              key: "delete",
                              label: <span style={{ color: "var(--danger-500)" }}>删除模板</span>,
                              icon: <Trash2 size={14} />,
                              onClick: () => { setDeleteTarget(t); setDeleteName(""); },
                            }]
                          : []),
                      ],
                    }}
                  >
                    <span
                      onClick={(e) => e.stopPropagation()}
                      style={{
                        width: 26, height: 26, borderRadius: 6, background: "rgba(255,255,255,0.94)",
                        display: "grid", placeItems: "center", cursor: "pointer",
                      }}
                    >
                      <MoreHorizontal size={14} />
                    </span>
                  </Dropdown>
                </Space>
              }
            />
          ))}
        </div>
      )}

      {/* 删除需输入模板名称确认（T-04，仅管理员） */}
      <Modal
        title="删除模板"
        open={deleteTarget !== null}
        onCancel={() => setDeleteTarget(null)}
        onOk={() => {
          if (deleteName.trim() !== deleteTarget?.name) {
            message.warning("请准确输入模板名称以确认删除");
            return;
          }
          remove.mutate(deleteTarget.id);
        }}
        okText="删除"
        cancelText="取消"
        okButtonProps={{ danger: true, disabled: deleteName.trim() !== (deleteTarget?.name ?? "") }}
        confirmLoading={remove.isPending}
        width={440}
      >
        <Typography.Paragraph>
          即将删除「{deleteTarget?.name}」。删除后后台不再展示；历史成片记录不受影响。
        </Typography.Paragraph>
        <Input
          placeholder={`输入模板名称「${deleteTarget?.name}」确认`}
          value={deleteName}
          onChange={(e) => setDeleteName(e.target.value)}
        />
      </Modal>

      <style>{`
        .template-gallery {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
          gap: 16px;
          justify-items: start;
        }
        @media (min-width: 1440px) {
          .template-gallery { grid-template-columns: repeat(4, 1fr); }
        }
      `}</style>
    </div>
  );
}

function IconAction({
  title, icon, onClick,
}: {
  title: string;
  icon: React.ReactNode;
  onClick: (e: React.MouseEvent) => void;
}) {
  return (
    <span
      title={title}
      onClick={onClick}
      style={{
        width: 26, height: 26, borderRadius: 6, background: "rgba(255,255,255,0.94)",
        display: "grid", placeItems: "center", cursor: "pointer",
      }}
    >
      {icon}
    </span>
  );
}
