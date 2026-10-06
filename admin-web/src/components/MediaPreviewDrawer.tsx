// 素材预览抽屉（F-09/F-10）：右滑入 480px；播放/大图 + 元信息 + 操作。
// 抽屉内「编辑」→ 表单视图；保存后列表同步刷新（非乐观更新）。

import { useEffect, useState } from "react";
import {
  Drawer, Button, Descriptions, Tag, Input, Select, Space,
  Popconfirm, Typography, message, Slider,
} from "antd";
import { Pencil, Power, Trash2, Save, ArrowLeft } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { assetsApi, taxonomyApi } from "../api/resources";
import type { AssetDetail } from "../api/types";
import { BizHttpError } from "../api/client";

function fmtTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", { hour12: false });
}

function fmtSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export default function MediaPreviewDrawer({
  assetId,
  open,
  mode: initialMode,
  onClose,
  onDeleted,
}: {
  assetId: string | null;
  open: boolean;
  mode: "preview" | "edit";
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [editing, setEditing] = useState(initialMode === "edit");
  const [form, setForm] = useState({ name: "", category_id: null as string | null, tags: [] as string[], license_note: "" });
  const [coverTime, setCoverTime] = useState(1);
  const queryClient = useQueryClient();

  const { data: detail, isLoading } = useQuery({
    queryKey: ["asset", assetId],
    queryFn: () => assetsApi.detail(assetId!),
    enabled: open && !!assetId,
  });

  const { data: catData } = useQuery({
    queryKey: ["categories"],
    queryFn: taxonomyApi.categories,
    staleTime: 60_000,
  });

  const { data: tagData } = useQuery({
    queryKey: ["tags"],
    queryFn: () => taxonomyApi.tags(),
    staleTime: 60_000,
  });

  useEffect(() => {
    if (detail) {
      setForm({
        name: detail.name,
        category_id: detail.category_id,
        tags: detail.tags,
        license_note: detail.license_note,
      });
      setCoverTime(detail.cover_time ?? 1);
      setEditing(initialMode === "edit");
    }
  }, [detail, initialMode]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["assets"] });
    queryClient.invalidateQueries({ queryKey: ["asset", assetId] });
  };

  const save = useMutation({
    mutationFn: async () => {
      await assetsApi.update(assetId!, form);
      // 视频重选封面时间点（图片走比例，接口同源）
      if (detail && detail.kind === "video" && detail.cover_time !== coverTime) {
        await assetsApi.reselectCover(assetId!, { time: coverTime });
      }
    },
    onSuccess: () => {
      message.success("已保存");
      invalidate();
      setEditing(false);
    },
    onError: (err) =>
      message.error(err instanceof BizHttpError ? err.message : "保存失败，请重试"),
  });

  const toggleStatus = useMutation({
    mutationFn: () =>
      assetsApi.setStatus(assetId!, detail?.status === "disabled" ? "enable" : "disable"),
    onSuccess: () => {
      message.success("已更新状态");
      invalidate();
    },
    onError: (err) =>
      message.error(err instanceof BizHttpError ? err.message : "操作失败，请重试"),
  });

  const remove = useMutation({
    mutationFn: () => assetsApi.remove(assetId!),
    onSuccess: () => {
      message.success("已移入回收站，30 天内可恢复");
      invalidate();
      onDeleted();
      onClose();
    },
    onError: (err) =>
      message.error(err instanceof BizHttpError ? err.message : "删除失败，请重试"),
  });

  const categoryOptions = flattenCategories(catData?.items ?? []);

  return (
    <Drawer
      title={
        editing ? (
          <Space>
            <Button
              type="text"
              size="small"
              icon={<ArrowLeft size={16} />}
              onClick={() => setEditing(false)}
            />
            编辑素材
          </Space>
        ) : (
          detail?.name ?? "素材预览"
        )
      }
      width={480}
      open={open}
      onClose={onClose}
      destroyOnClose
      extra={
        !editing && detail ? (
          <Space>
            <Button
              size="small"
              icon={<Pencil size={14} />}
              onClick={() => setEditing(true)}
            >
              编辑
            </Button>
            <Button
              size="small"
              icon={<Power size={14} />}
              loading={toggleStatus.isPending}
              onClick={() => toggleStatus.mutate()}
            >
              {detail.status === "disabled" ? "启用" : "停用"}
            </Button>
            <Popconfirm
              title="删除该素材？"
              description="素材将移入回收站（保留 30 天），不影响已生成的作品。"
              okText="删除"
              cancelText="取消"
              okButtonProps={{ danger: true }}
              onConfirm={() => remove.mutate()}
            >
              <Button size="small" danger icon={<Trash2 size={14} />}>
                删除
              </Button>
            </Popconfirm>
          </Space>
        ) : null
      }
    >
      {isLoading || !detail ? (
        <div className="skeleton-card" style={{ height: 320 }} />
      ) : editing ? (
        <EditForm
          detail={detail}
          form={form}
          setForm={setForm}
          coverTime={coverTime}
          setCoverTime={setCoverTime}
          categoryOptions={categoryOptions}
          tagOptions={(tagData?.items ?? []).map((t) => t.name)}
          saving={save.isPending}
          onSave={() => save.mutate()}
        />
      ) : (
        <PreviewBody detail={detail} />
      )}
    </Drawer>
  );
}

function PreviewBody({ detail }: { detail: AssetDetail }) {
  return (
    <div>
      {detail.kind === "video" ? (
        <video
          src={detail.file_url}
          controls
          autoPlay
          style={{ width: "100%", borderRadius: 12, background: "#000" }}
          poster={detail.cover_url || undefined}
        />
      ) : (
        <img
          src={detail.cover_url || detail.thumb_url}
          alt={detail.name}
          style={{ width: "100%", borderRadius: 12, display: "block" }}
        />
      )}
      <Descriptions
        column={1}
        size="small"
        style={{ marginTop: 16 }}
        labelStyle={{ color: "var(--text-3)" }}
        items={[
          { key: "kind", label: "类型", children: detail.kind === "video" ? "视频" : "图片" },
          {
            key: "spec",
            label: "规格",
            children: `${detail.width ?? "?"} × ${detail.height ?? "?"}` +
              (detail.duration ? ` · ${Math.round(detail.duration)} 秒` : ""),
          },
          { key: "size", label: "大小", children: fmtSize(detail.file_size) },
          { key: "format", label: "格式", children: detail.format.toUpperCase() },
          {
            key: "category",
            label: "分类",
            children: detail.category_id ? "已归类" : "未分类",
          },
          {
            key: "tags",
            label: "标签",
            children:
              detail.tags.length ? (
                <Space size={4} wrap>
                  {detail.tags.map((t) => (
                    <Tag key={t} color="blue" style={{ marginRight: 0 }}>
                      {t}
                    </Tag>
                  ))}
                </Space>
              ) : (
                "—"
              ),
          },
          {
            key: "source",
            label: "来源",
            children:
              { local: "本地导入", uploaded: "上传", online: "在线素材", ai_generated: "AI 生成" }[
                detail.source_type
              ] ?? detail.source_type,
          },
          { key: "license", label: "授权说明", children: detail.license_note || "—" },
          { key: "created", label: "上传时间", children: fmtTime(detail.created_at) },
        ]}
      />
    </div>
  );
}

function EditForm({
  detail, form, setForm, coverTime, setCoverTime,
  categoryOptions, tagOptions, saving, onSave,
}: {
  detail: AssetDetail;
  form: { name: string; category_id: string | null; tags: string[]; license_note: string };
  setForm: (f: typeof form) => void;
  coverTime: number;
  setCoverTime: (t: number) => void;
  categoryOptions: { value: string; label: string }[];
  tagOptions: string[];
  saving: boolean;
  onSave: () => void;
}) {
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div>
        <Label>名称</Label>
        <Input
          value={form.name}
          maxLength={255}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </div>
      <div>
        <Label>分类</Label>
        <Select
          style={{ width: "100%" }}
          allowClear
          placeholder="选择分类"
          value={form.category_id ?? undefined}
          options={categoryOptions}
          onChange={(v) => setForm({ ...form, category_id: v ?? null })}
        />
      </div>
      <div>
        <Label>标签（最多 50 个）</Label>
        <Select
          mode="tags"
          style={{ width: "100%" }}
          value={form.tags}
          options={tagOptions.map((t) => ({ value: t }))}
          onChange={(v) => setForm({ ...form, tags: v.slice(0, 50) })}
          placeholder="输入后回车创建"
        />
      </div>
      <div>
        <Label>授权说明</Label>
        <Input.TextArea
          rows={3}
          maxLength={1000}
          value={form.license_note}
          onChange={(e) => setForm({ ...form, license_note: e.target.value })}
          placeholder="素材的版权/授权来源说明"
        />
      </div>

      {detail.kind === "video" && (detail.duration ?? 0) > 0 && (
        <div>
          <Label>封面时间点</Label>
          <Slider
            min={0}
            max={Math.floor(detail.duration ?? 1)}
            step={0.5}
            value={coverTime}
            onChange={setCoverTime}
            tooltip={{ formatter: (v) => `${v} 秒` }}
          />
          <Typography.Text className="caption" type="secondary">
            当前 {coverTime} 秒 · 保存后重新生成封面
          </Typography.Text>
        </div>
      )}

      <Space style={{ justifyContent: "flex-end" }} />
      <Button
        type="primary"
        block
        loading={saving}
        icon={<Save size={16} />}
        onClick={onSave}
      >
        保存
      </Button>
    </div>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return (
    <div className="caption" style={{ color: "var(--text-2)", marginBottom: 6 }}>
      {children}
    </div>
  );
}

function flattenCategories(
  items: { id: string; name: string; children?: { id: string; name: string }[] }[]
): { value: string; label: string }[] {
  const out: { value: string; label: string }[] = [];
  for (const item of items) {
    out.push({ value: item.id, label: item.name });
    for (const child of item.children ?? []) {
      out.push({ value: child.id, label: `${item.name} / ${child.name}` });
    }
  }
  return out;
}
