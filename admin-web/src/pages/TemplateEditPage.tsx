// 模板编辑（T-02/T-03/T-05/T-07）：左六要素表单，右 16:9 实时预览画布。
// 任意改动 300ms 防抖重渲染；发布校验失败顶部 Toast 逐条列出（PRD 5.5）。
// 离开页面有未保存改动 → 提示（浏览器 beforeunload + 返回按钮）。

import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Button, Card, Input, Select, Slider, Space, Tag, Typography,
  Modal, Upload, Tooltip, App,
} from "antd";
import { ArrowLeft, Save, Send, CloudUpload } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { templatesApi, TemplateBody } from "../api/resources";
import type { Template } from "../api/types";
import { BizHttpError } from "../api/client";
import { CoverOverlay, ElementLegendRow } from "../components/TemplateEditPreview";
import { useEnums } from "../enums";

const EMPTY: TemplateBody & { name: string } = {
  name: "",
  description: "",
  icon: "",
  accent: "#4F46E5",
  subtitle_template: "",
  voice_template: "",
  transition: "",
  clip_duration: 3,
  clip_speed: 1,
  bgm_type: "random",
  bgm_volume: 0.2,
  title_style: "",
  keywords: [],
};

export default function TemplateEditPage() {
  const { id } = useParams<{ id: string }>();
  const isNew = id === "new";
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { enums } = useEnums();
  const { message: antMsg } = App.useApp();

  const [form, setForm] = useState<TemplateBody & { name: string }>(EMPTY);
  const [coverUrl, setCoverUrl] = useState("");
  const [serverId, setServerId] = useState<string | null>(isNew ? null : id!);
  const [dirty, setDirty] = useState(false);
  const [preview, setPreview] = useState(form);
  const [publishIssues, setPublishIssues] = useState<string[]>([]);
  const coverFile = useRef<File | null>(null);

  const { data: existing, isLoading } = useQuery({
    queryKey: ["template", id],
    queryFn: () => templatesApi.detail(id!),
    enabled: !isNew && !!id,
  });

  // 载入已有模板 / 枚举就绪后填默认值
  useEffect(() => {
    if (existing) {
      const next = {
        name: existing.name,
        description: existing.description,
        icon: existing.icon,
        accent: existing.accent,
        subtitle_template: existing.subtitle_template,
        voice_template: existing.voice_template,
        transition: existing.transition,
        clip_duration: existing.clip_duration,
        clip_speed: existing.clip_speed,
        bgm_type: existing.bgm_type,
        bgm_volume: existing.bgm_volume,
        title_style: existing.title_style,
        keywords: existing.keywords,
      };
      setForm(next);
      setPreview(next);
      setCoverUrl(existing.cover_url);
      setDirty(false);
    } else if (isNew && enums && !form.subtitle_template) {
      const next = {
        ...EMPTY,
        subtitle_template: enums.subtitle_templates[0]?.id ?? "",
        voice_template: enums.voice_templates[0]?.id ?? "",
        transition: enums.transitions[0]?.id ?? "",
        title_style: enums.title_styles[0]?.id ?? "",
      };
      setForm(next);
      setPreview(next);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existing, enums, isNew]);

  // 300ms 防抖重渲染（PRD 5.5）
  useEffect(() => {
    const timer = setTimeout(() => setPreview(form), 300);
    return () => clearTimeout(timer);
  }, [form]);

  // 未保存离开提示
  useEffect(() => {
    const handler = (e: BeforeUnloadEvent) => {
      if (dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  const update = <K extends keyof (TemplateBody & { name: string })>(
    key: K,
    value: (TemplateBody & { name: string })[K]
  ) => {
    setForm((f) => ({ ...f, [key]: value }));
    setDirty(true);
  };

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["templates"] });
    queryClient.invalidateQueries({ queryKey: ["template", id] });
  };
  const onError = (err: unknown) =>
    antMsg.error(err instanceof BizHttpError ? err.message : "操作失败，请稍后重试");

  const saveDraft = useMutation({
    mutationFn: async (): Promise<Template> => {
      let targetId = serverId;
      if (!targetId) {
        const created = await templatesApi.create(form);
        targetId = created.id;
        setServerId(created.id);
      }
      if (coverFile.current) {
        await templatesApi.uploadCover(targetId, coverFile.current);
        coverFile.current = null;
      }
      return templatesApi.update(targetId, form);
    },
    onSuccess: (t) => {
      antMsg.success("草稿已保存");
      setDirty(false);
      invalidate();
      if (isNew && t.id) navigate(`/templates/${t.id}/edit`, { replace: true });
    },
    onError,
  });

  const publish = useMutation({
    mutationFn: async () => {
      // 先存再发：保证发布的是最新内容
      let targetId = serverId;
      if (!targetId) {
        const created = await templatesApi.create(form);
        targetId = created.id;
        setServerId(created.id);
      }
      if (coverFile.current) {
        await templatesApi.uploadCover(targetId, coverFile.current);
        coverFile.current = null;
      }
      await templatesApi.update(targetId, form);
      return templatesApi.publish(targetId);
    },
    onSuccess: (t) => {
      antMsg.success(`「${t.name}」已上架（v${t.version}）`);
      setDirty(false);
      setPublishIssues([]);
      invalidate();
      navigate("/templates");
    },
    onError: (err) => {
      if (err instanceof BizHttpError) {
        // 逐条列出原因（PRD 5.5）
        const issues = err.message.split("；").filter(Boolean);
        setPublishIssues(issues);
        antMsg.error(issues.join("；"));
      } else {
        antMsg.error("发布失败，请稍后重试");
      }
    },
  });

  const previewTemplate: Template = useMemo(
    () => ({
      id: serverId ?? "preview",
      code: "preview",
      name: form.name || "未命名模板",
      description: form.description ?? "",
      icon: form.icon ?? "",
      accent: form.accent ?? "#4F46E5",
      cover_url: coverUrl,
      cover_key: null,
      subtitle_template: preview.subtitle_template,
      voice_template: preview.voice_template,
      transition: preview.transition ?? "",
      transition_id: preview.transition || "None",
      clip_duration: preview.clip_duration,
      clip_speed: preview.clip_speed,
      bgm_type: preview.bgm_type,
      bgm_volume: preview.bgm_volume,
      title_style: preview.title_style ?? "",
      keywords: preview.keywords ?? [],
      rhythm:
        preview.clip_duration <= 3 ? "fast" : preview.clip_duration >= 6 ? "slow" : "medium",
      status: existing?.status ?? "draft",
      version: existing?.version ?? 1,
      sort_order: existing?.sort_order ?? 0,
      created_at: null,
      updated_at: null,
    }),
    [form, preview, coverUrl, serverId, existing]
  );

  if (!enums || isLoading) {
    return <div className="skeleton-card" style={{ height: 400 }} />;
  }

  const back = () => {
    if (dirty) {
      Modal.confirm({
        title: "还有未保存的改动",
        content: "离开后改动会丢失，确定离开吗？",
        okText: "离开",
        cancelText: "留下",
        okButtonProps: { danger: true },
        onOk: () => navigate("/templates"),
      });
    } else {
      navigate("/templates");
    }
  };

  return (
    <div>
      {/* 返回导航（硬规则：跳页必须可返回） */}
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
        <Button type="text" icon={<ArrowLeft size={16} />} onClick={back}>
          返回模板列表
        </Button>
        <Typography.Title level={3} className="h1" style={{ margin: 0 }}>
          {isNew ? "新建模板" : `编辑：${existing?.name ?? ""}`}
        </Typography.Title>
        {existing?.has_draft && (
          <Tag color="warning">有未发布的改动（基于 v{existing.version}）</Tag>
        )}
        <Space style={{ marginLeft: "auto" }}>
          <Button
            icon={<Save size={16} />}
            loading={saveDraft.isPending}
            onClick={() => saveDraft.mutate()}
          >
            保存草稿
          </Button>
          <Tooltip title="发布前会校验封面、六要素与名称">
            <Button
              type="primary"
              icon={<Send size={16} />}
              loading={publish.isPending}
              onClick={() => publish.mutate()}
            >
              发布上架
            </Button>
          </Tooltip>
        </Space>
      </div>

      {publishIssues.length > 0 && (
        <div
          style={{
            background: "#FEF2F2", border: "1px solid var(--danger-500)",
            borderRadius: 12, padding: "10px 14px", marginBottom: 16,
          }}
        >
          <Typography.Text strong style={{ color: "var(--danger-500)" }}>
            还差这些才能发布：
          </Typography.Text>
          <ul style={{ margin: "6px 0 0", paddingLeft: 20, color: "var(--text-2)" }}>
            {publishIssues.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(380px, 460px) 1fr", gap: 20 }}>
        {/* 左：六要素表单 */}
        <div style={{ display: "grid", gap: 14, alignContent: "start" }}>
          <Card title="基本信息" size="small">
            <div style={{ display: "grid", gap: 12 }}>
              <Field label="模板名称">
                <Input
                  value={form.name}
                  maxLength={100}
                  placeholder="如：营销带货"
                  onChange={(e) => update("name", e.target.value)}
                />
              </Field>
              <Field label="一句话描述">
                <Input
                  value={form.description}
                  maxLength={200}
                  placeholder="如：带货 / 种草 / 促销场景"
                  onChange={(e) => update("description", e.target.value)}
                />
              </Field>
              <div style={{ display: "grid", gridTemplateColumns: "110px 1fr", gap: 12 }}>
                <Field label="角标图标">
                  <Input
                    value={form.icon}
                    maxLength={16}
                    placeholder="🛍️"
                    onChange={(e) => update("icon", e.target.value)}
                  />
                </Field>
                <Field label="主题色">
                  <Space>
                    <input
                      type="color"
                      value={form.accent}
                      onChange={(e) => update("accent", e.target.value)}
                      style={{ width: 40, height: 32, border: "none", background: "none", cursor: "pointer" }}
                    />
                    <Input
                      value={form.accent}
                      style={{ width: 110 }}
                      onChange={(e) => update("accent", e.target.value)}
                    />
                  </Space>
                </Field>
              </div>
              <Field label="封面图（发布必填）">
                <Upload
                  accept=".jpg,.jpeg,.png,.webp"
                  maxCount={1}
                  showUploadList={false}
                  beforeUpload={(file) => {
                    coverFile.current = file;
                    setCoverUrl(URL.createObjectURL(file));
                    setDirty(true);
                    return false;
                  }}
                >
                  <Button icon={<CloudUpload size={15} />}>
                    {coverUrl ? "重新选择封面" : "上传封面"}
                  </Button>
                </Upload>
                {coverUrl && (
                  <img
                    src={coverUrl}
                    alt="封面预览"
                    style={{
                      width: 120, height: 75, objectFit: "cover",
                      borderRadius: 8, marginLeft: 12, verticalAlign: "middle",
                      border: "1px solid var(--border-1)",
                    }}
                  />
                )}
              </Field>
            </div>
          </Card>

          <Card title="包装六要素" size="small">
            <div style={{ display: "grid", gap: 14 }}>
              <Field label="字幕样式">
                <Select
                  showSearch
                  style={{ width: "100%" }}
                  value={form.subtitle_template || undefined}
                  options={enums.subtitle_templates.map((t) => ({ value: t.id, label: t.name }))}
                  onChange={(v) => update("subtitle_template", v)}
                  optionFilterProp="label"
                />
              </Field>
              <Field label="配音腔调">
                <Select
                  showSearch
                  style={{ width: "100%" }}
                  value={form.voice_template || undefined}
                  options={enums.voice_templates.map((t) => ({ value: t.id, label: t.name }))}
                  onChange={(v) => update("voice_template", v)}
                  optionFilterProp="label"
                />
              </Field>
              <Field label="转场">
                <Select
                  style={{ width: "100%" }}
                  value={form.transition || undefined}
                  options={enums.transitions.map((t) => ({ value: t.id, label: t.name }))}
                  onChange={(v) => update("transition", v ?? "")}
                />
              </Field>
              <Field label={`单镜时长（节奏）：${form.clip_duration} 秒`}>
                <Slider
                  min={1}
                  max={12}
                  value={form.clip_duration}
                  onChange={(v) => update("clip_duration", v)}
                  marks={{ 1: "快", 3: "", 6: "中", 9: "", 12: "慢" }}
                />
                <Typography.Text className="caption" type="secondary">
                  {form.clip_duration <= 3 ? "快节奏" : form.clip_duration >= 6 ? "慢节奏" : "中节奏"}
                </Typography.Text>
              </Field>
              <Field label={`素材倍速：${form.clip_speed.toFixed(2)}x`}>
                <Slider
                  min={0.5}
                  max={2}
                  step={0.05}
                  value={form.clip_speed}
                  onChange={(v) => update("clip_speed", v)}
                />
              </Field>
              <Field label="配乐类型">
                <Select
                  style={{ width: "100%" }}
                  value={form.bgm_type}
                  options={enums.bgm_types.map((t) => ({
                    value: t.id,
                    label: t.desc ? `${t.name}（${t.desc}）` : t.name,
                  }))}
                  onChange={(v) => update("bgm_type", v)}
                />
              </Field>
              <Field label={`配乐音量：${Math.round(form.bgm_volume * 100)}%`}>
                <Slider
                  min={0}
                  max={1}
                  step={0.05}
                  value={form.bgm_volume}
                  onChange={(v) => update("bgm_volume", v)}
                />
              </Field>
              <Field label="标题条样式">
                <Select
                  allowClear
                  showSearch
                  style={{ width: "100%" }}
                  placeholder="不加标题条"
                  value={form.title_style || undefined}
                  options={enums.title_styles.map((t) => ({ value: t.id, label: t.name }))}
                  onChange={(v) => update("title_style", v ?? "")}
                  optionFilterProp="label"
                />
              </Field>
              <Field label="自动匹配关键词">
                <Select
                  mode="tags"
                  style={{ width: "100%" }}
                  value={form.keywords}
                  placeholder="输入后回车，如：促销"
                  onChange={(v) => update("keywords", v.slice(0, 50))}
                />
                <Typography.Text className="caption" type="secondary">
                  用户内容命中这些词时优先推荐本模板
                </Typography.Text>
              </Field>
            </div>
          </Card>
        </div>

        {/* 右：16:9 实时预览画布 */}
        <div style={{ position: "sticky", top: 76, alignContent: "start" }}>
          <div className="h2" style={{ marginBottom: 8 }}>
            实时预览
            <Typography.Text className="caption" type="secondary" style={{ marginLeft: 8, fontWeight: 400 }}>
              改一项立即刷新 · 与列表卡片同一套渲染
            </Typography.Text>
          </div>
          <div
            style={{
              background: "var(--fill-2)",
              border: "1px solid var(--border-1)",
              borderRadius: "var(--radius-card)",
              padding: 16,
              boxShadow: "var(--shadow-card)",
            }}
          >
            <div style={{ borderRadius: 10, overflow: "hidden" }}>
              <PreviewCanvas template={previewTemplate} enums={enums} />
            </div>
            <div style={{ padding: "12px 4px 4px" }}>
              <ElementLegendRow template={previewTemplate} enums={enums} />
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "center", padding: "8px 4px 0" }}>
              <Typography.Text strong>{previewTemplate.icon} {previewTemplate.name}</Typography.Text>
              <Tag
                color={
                  previewTemplate.status === "published" ? "green" :
                  previewTemplate.status === "draft" ? "orange" : "default"
                }
              >
                {{ published: "已上架", draft: "草稿", offline: "已下架" }[previewTemplate.status]}
              </Tag>
              <Typography.Text className="caption" type="secondary">
                v{previewTemplate.version}
              </Typography.Text>
            </div>
          </div>

          {/* 要素取值一览（去开发者化：全是运营可读词） */}
          <Card size="small" style={{ marginTop: 16 }} title="当前配置一览">
            <Space size={[4, 8]} wrap>
              <Tag>字幕：{enums.subtitle_templates.find((t) => t.id === preview.subtitle_template)?.name ?? "未选"}</Tag>
              <Tag>配音：{enums.voice_templates.find((t) => t.id === preview.voice_template)?.name ?? "未选"}</Tag>
              <Tag>转场：{enums.transitions.find((t) => t.id === (preview.transition || "None"))?.name ?? "硬切"}</Tag>
              <Tag>节奏：{preview.clip_duration} 秒/镜</Tag>
              <Tag>倍速：{preview.clip_speed.toFixed(2)}x</Tag>
              <Tag>配乐：{enums.bgm_types.find((t) => t.id === preview.bgm_type)?.name ?? "不加"}</Tag>
              <Tag>音量：{Math.round(preview.bgm_volume * 100)}%</Tag>
              <Tag>标题条：{preview.title_style ? enums.title_styles.find((t) => t.id === preview.title_style)?.name : "不加"}</Tag>
            </Space>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="caption" style={{ color: "var(--text-2)", marginBottom: 6 }}>
        {label}
      </div>
      {children}
    </div>
  );
}

// 画布：16:9，与卡片同源渲染组件
function PreviewCanvas({ template, enums }: { template: Template; enums: import("../api/types").EnumsPayload }) {
  const width = 640;
  const height = 360;
  return <CoverOverlay template={template} enums={enums} width={width} height={height} />;
}
