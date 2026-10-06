// 素材库（F-01~F-12）：筛选 + 卡片/表格 + 上传 + 批量 + 预览抽屉。
// 筛选条件同步 URL（可后退可分享）；关键词 300ms 防抖（F-07/F-08）。

import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Button, Segmented, Select, Empty, Table, Tag, Space,
  message, Modal, Input, Popconfirm, Spin, Typography,
} from "antd";
import {
  LayoutGrid, Rows3, Upload, X,
  Trash2, Power, FolderInput, Tag as TagIcon,
} from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { assetsApi, taxonomyApi } from "../api/resources";
import type { Asset } from "../api/types";
import { BizHttpError } from "../api/client";
import AssetCard from "../components/AssetCard";
import UploadZone from "../components/UploadZone";
import MediaPreviewDrawer from "../components/MediaPreviewDrawer";

type ViewMode = "card" | "table";

export default function AssetsPage() {
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();

  const view = (params.get("view") as ViewMode) || "card";
  const keyword = params.get("keyword") ?? "";
  const kind = params.get("kind") ?? "";
  const categoryId = params.get("category_id") ?? "";
  const tagParam = params.get("tags") ?? "";
  const sourceType = params.get("source_type") ?? "";
  const status = params.get("status") ?? "active";
  const page = Number(params.get("page") || 1);
  const pageSize = Number(params.get("page_size") || 24);

  // 关键词输入 → 300ms 防抖写回 URL
  const [keywordInput, setKeywordInput] = useState(keyword);
  useEffect(() => setKeywordInput(keyword), [keyword]);
  useEffect(() => {
    if (keywordInput === keyword) return;
    const timer = setTimeout(() => {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        if (keywordInput) next.set("keyword", keywordInput);
        else next.delete("keyword");
        next.delete("page");
        return next;
      });
    }, 300);
    return () => clearTimeout(timer);
  }, [keywordInput, keyword, setParams]);

  const setParam = useCallback(
    (key: string, value: string) => {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        if (value) next.set(key, value);
        else next.delete(key);
        if (key !== "page") next.delete("page");
        return next;
      });
    },
    [setParams]
  );

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["assets", { keyword, kind, categoryId, tagParam, sourceType, status, page, pageSize }],
    queryFn: () =>
      assetsApi.list({
        keyword: keyword || undefined,
        kind: kind || undefined,
        category_id: categoryId || undefined,
        tags: tagParam || undefined,
        source_type: sourceType || undefined,
        status: status || undefined,
        page,
        page_size: pageSize,
      }),
  });

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const hasProcessing = items.some((a) => a.status === "processing");

  // 处理中卡片 5s 轮询翻新（DEV 1.2 P0 方案）
  useEffect(() => {
    if (!hasProcessing) return;
    const timer = setInterval(() => {
      queryClient.invalidateQueries({ queryKey: ["assets"] });
    }, 5000);
    return () => clearInterval(timer);
  }, [hasProcessing, queryClient]);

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

  // ---------------- 多选与批量
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const selecting = selected.size > 0;
  const toggleSelect = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  // ---------------- 抽屉
  const [drawer, setDrawer] = useState<{ id: string | null; open: boolean; mode: "preview" | "edit" }>({
    id: null, open: false, mode: "preview",
  });
  const openPreview = (a: Asset) => setDrawer({ id: a.id, open: true, mode: "preview" });
  const openEdit = (a: Asset) => setDrawer({ id: a.id, open: true, mode: "edit" });
  const closeDrawer = () => setDrawer((d) => ({ ...d, open: false }));

  // ---------------- 上传（每文件独立请求：独立进度、独立失败，F-01/02）
  const [uploads, setUploads] = useState<
    { name: string; percent: number; state: "uploading" | "done" | "error"; message?: string }[]
  >([]);
  const uploadFiles = async (files: File[]) => {
    if (files.length > 20) {
      message.warning("单次最多上传 20 个文件");
      return;
    }
    const accepted = files.slice(0, 20);
    setUploads(
      accepted.map((f) => ({ name: f.name, percent: 0, state: "uploading" as const }))
    );
    const results = await Promise.all(
      accepted.map((file, index) =>
        assetsApi.upload([file], (percent) =>
          setUploads((prev) =>
            prev.map((u, i) => (i === index ? { ...u, percent } : u))
          )
        ).then(
          (resp) => {
            const item = resp.items[0];
            setUploads((prev) =>
              prev.map((u, i) =>
                i === index
                  ? {
                      ...u,
                      percent: 100,
                      state: item.success ? "done" : "error",
                      message: item.message || undefined,
                    }
                  : u
              )
            );
          },
          () => {
            setUploads((prev) =>
              prev.map((u, i) =>
                i === index
                  ? { ...u, state: "error", message: "网络中断，请重试" }
                  : u
              )
            );
          }
        )
      )
    );
    void results;
    queryClient.invalidateQueries({ queryKey: ["assets"] });
    setTimeout(() => setUploads([]), 4000);
  };

  // 整页拖拽（F-01）
  const [pageDrag, setPageDrag] = useState(false);
  useEffect(() => {
    const onOver = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes("Files")) {
        e.preventDefault();
        setPageDrag(true);
      }
    };
    const onLeave = (e: DragEvent) => {
      if (e.clientX === 0 && e.clientY === 0) setPageDrag(false);
    };
    const onDrop = (e: DragEvent) => {
      if (e.dataTransfer?.files.length) {
        e.preventDefault();
        setPageDrag(false);
        void uploadFiles(Array.from(e.dataTransfer.files));
      }
    };
    window.addEventListener("dragover", onOver);
    window.addEventListener("dragleave", onLeave);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("dragleave", onLeave);
      window.removeEventListener("drop", onDrop);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---------------- 批量操作
  const [batchModal, setBatchModal] = useState<null | "category" | "tagAdd" | "tagRemove">(null);
  const [batchValue, setBatchValue] = useState("");

  const runBatch = async (action: string, payload: Record<string, unknown> = {}) => {
    try {
      const resp = await assetsApi.batch(Array.from(selected), action, payload);
      message.success(`已处理 ${resp.changed} 个素材`);
      setSelected(new Set());
      setBatchModal(null);
      setBatchValue("");
      queryClient.invalidateQueries({ queryKey: ["assets"] });
      queryClient.invalidateQueries({ queryKey: ["tags"] });
    } catch (err) {
      message.error(err instanceof BizHttpError ? err.message : "操作失败，请重试");
    }
  };

  const quickStatus = async (asset: Asset) => {
    try {
      await assetsApi.setStatus(asset.id, asset.status === "disabled" ? "enable" : "disable");
      message.success(asset.status === "disabled" ? "已启用" : "已停用");
      queryClient.invalidateQueries({ queryKey: ["assets"] });
    } catch (err) {
      message.error(err instanceof BizHttpError ? err.message : "操作失败，请重试");
    }
  };

  const hasFilter = !!(keyword || kind || categoryId || tagParam || sourceType || status !== "active");
  const categoryOptions = useMemo(() => flattenCats(catData?.items ?? []), [catData]);
  const tagOptions = useMemo(
    () => (tagData?.items ?? []).map((t) => ({ value: t.name })),
    [tagData]
  );

  return (
    <div style={{ position: "relative" }}>
      {/* 页面标题 + 主操作 */}
      <div
        style={{
          display: "flex", alignItems: "center", justifyContent: "space-between",
          marginBottom: 16, gap: 12, flexWrap: "wrap",
        }}
      >
        <div>
          <Typography.Title level={3} className="h1" style={{ margin: 0 }}>
            素材库
          </Typography.Title>
          <Typography.Text className="caption" type="secondary">
            共 {total} 个素材{hasProcessing ? " · 有素材正在处理中" : ""}
          </Typography.Text>
        </div>
        <Space>
          <Button
            icon={<Upload size={16} />}
            type="primary"
            onClick={() => document.getElementById("asset-file-input")?.click()}
          >
            上传素材
          </Button>
          <input
            id="asset-file-input"
            type="file"
            multiple
            accept=".mp4,.mov,.webm,.jpg,.jpeg,.png,.webp"
            style={{ display: "none" }}
            onChange={(e) => {
              if (e.target.files?.length) void uploadFiles(Array.from(e.target.files));
              e.target.value = "";
            }}
          />
        </Space>
      </div>

      {/* 工具行：筛选 / 搜索 / 视图切换 */}
      <div
        style={{
          display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap",
          background: "var(--fill-2)", border: "1px solid var(--border-1)",
          borderRadius: "var(--radius-card)", padding: "10px 12px", marginBottom: 16,
        }}
      >
        <Segmented
          value={kind || "all"}
          onChange={(v) => setParam("kind", v === "all" ? "" : String(v))}
          options={[
            { label: "全部", value: "all" },
            { label: "视频", value: "video" },
            { label: "图片", value: "image" },
          ]}
        />
        <Select
          allowClear
          showSearch
          style={{ minWidth: 150 }}
          placeholder="分类"
          value={categoryId || undefined}
          options={categoryOptions}
          onChange={(v) => setParam("category_id", v ?? "")}
          optionFilterProp="label"
        />
        <Select
          mode="multiple"
          allowClear
          style={{ minWidth: 170, maxWidth: 320 }}
          placeholder="标签"
          value={tagParam ? tagParam.split(",") : []}
          options={tagOptions}
          onChange={(v) => setParam("tags", v.join(","))}
          maxTagCount={2}
        />
        <Select
          allowClear
          style={{ minWidth: 120 }}
          placeholder="来源"
          value={sourceType || undefined}
          options={[
            { value: "uploaded", label: "上传" },
            { value: "local", label: "本地导入" },
            { value: "online", label: "在线素材" },
            { value: "ai_generated", label: "AI 生成" },
          ]}
          onChange={(v) => setParam("source_type", v ?? "")}
        />
        <Select
          style={{ minWidth: 110 }}
          value={status || "active"}
          options={[
            { value: "active", label: "可用" },
            { value: "disabled", label: "停用" },
            { value: "processing", label: "处理中" },
            { value: "all", label: "全部状态" },
          ]}
          onChange={(v) => setParam("status", v)}
        />
        <Input.Search
          allowClear
          style={{ width: 220, marginLeft: "auto" }}
          placeholder="搜索素材 / 标签…"
          value={keywordInput}
          onChange={(e) => setKeywordInput(e.target.value)}
        />
        {hasFilter && (
          <Button
            type="text"
            size="small"
            icon={<X size={14} />}
            onClick={() => {
              setKeywordInput("");
              setParams(() => {
                const next = new URLSearchParams();
                next.set("view", view);
                return next;
              });
            }}
          >
            清除筛选
          </Button>
        )}
        <Segmented
          value={view}
          onChange={(v) => setParam("view", String(v))}
          options={[
            { label: <LayoutGrid size={16} />, value: "card" },
            { label: <Rows3 size={16} />, value: "table" },
          ]}
        />
      </div>

      {/* 批量操作条 */}
      {selecting && (
        <div
          style={{
            display: "flex", alignItems: "center", gap: 10,
            background: "var(--brand-50)", border: "1px solid var(--brand-500)",
            borderRadius: "var(--radius-card)", padding: "10px 14px", marginBottom: 16,
          }}
        >
          <span className="body-strong">已选 {selected.size} 个</span>
          <Button size="small" icon={<FolderInput size={14} />} onClick={() => setBatchModal("category")}>
            修改分类
          </Button>
          <Button size="small" icon={<TagIcon size={14} />} onClick={() => setBatchModal("tagAdd")}>
            加标签
          </Button>
          <Button size="small" onClick={() => setBatchModal("tagRemove")}>去标签</Button>
          <Button size="small" icon={<Power size={14} />} onClick={() => void runBatch("disable")}>
            停用
          </Button>
          <Button size="small" onClick={() => void runBatch("enable")}>启用</Button>
          <Popconfirm
            title={`删除 ${selected.size} 个素材？`}
            description="将移入回收站（保留 30 天），不影响已生成的作品。"
            okText="删除"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => void runBatch("delete")}
          >
            <Button size="small" danger icon={<Trash2 size={14} />}>删除</Button>
          </Popconfirm>
          <Button
            type="text"
            size="small"
            style={{ marginLeft: "auto" }}
            onClick={() => setSelected(new Set())}
          >
            取消选择
          </Button>
        </div>
      )}

      {/* 上传进度 */}
      {uploads.length > 0 && (
        <div
          style={{
            background: "var(--fill-2)", border: "1px solid var(--border-1)",
            borderRadius: "var(--radius-card)", padding: "10px 14px", marginBottom: 16,
            display: "grid", gap: 6,
          }}
        >
          {uploads.map((u, i) => (
            <div key={i} style={{ display: "flex", gap: 10, alignItems: "center" }} className="caption">
              <span
                style={{
                  width: 8, height: 8, borderRadius: "50%", flexShrink: 0,
                  background:
                    u.state === "done" ? "var(--success-500)" :
                    u.state === "error" ? "var(--danger-500)" : "var(--warning-500)",
                }}
              />
              <span style={{ maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {u.name}
              </span>
              <div style={{ flex: 1, height: 6, background: "var(--fill-1)", borderRadius: 3, overflow: "hidden" }}>
                <div
                  style={{
                    width: `${u.percent}%`, height: "100%",
                    background: u.state === "error" ? "var(--danger-500)" : "var(--brand-500)",
                    transition: "width 200ms",
                  }}
                />
              </div>
              <span style={{ color: "var(--text-3)", minWidth: 90, textAlign: "right" }}>
                {u.state === "uploading" ? `${u.percent}%` :
                 u.state === "done" ? "完成" : (u.message || "失败")}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* 主体 */}
      {isLoading ? (
        <div className="asset-grid">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="skeleton-card" style={{ height: 260 }} />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div
          style={{
            background: "var(--fill-2)", borderRadius: "var(--radius-card)",
            padding: "48px 24px", textAlign: "center",
            border: "1px dashed var(--border-1)",
          }}
        >
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={
              hasFilter
                ? "没有符合条件的素材，换个筛选试试"
                : "还没有素材，上传第一个素材开始创作吧"
            }
          >
            {!hasFilter && (
              <Button
                type="primary"
                icon={<Upload size={16} />}
                onClick={() => document.getElementById("asset-file-input")?.click()}
              >
                上传第一个素材
              </Button>
            )}
          </Empty>
          <div style={{ maxWidth: 560, margin: "16px auto 0" }}>
            <UploadZone onFiles={(f) => void uploadFiles(f)} compact />
          </div>
        </div>
      ) : view === "card" ? (
        <>
          <div className="asset-grid">
            {items.map((asset) => (
              <AssetCard
                key={asset.id}
                asset={asset}
                selected={selected.has(asset.id)}
                selecting={selecting}
                onToggle={toggleSelect}
                onPreview={openPreview}
                onEdit={openEdit}
                onQuickStatus={(a) => void quickStatus(a)}
              />
            ))}
          </div>
          <Pager
            page={page}
            pageSize={pageSize}
            total={total}
            onPage={(p) => setParam("page", String(p))}
            onPageSize={(s) => {
              setParams((prev) => {
                const next = new URLSearchParams(prev);
                next.set("page_size", String(s));
                next.delete("page");
                return next;
              });
            }}
            fetching={isFetching}
          />
        </>
      ) : (
        <TableView
          items={items}
          selected={selected}
          onToggle={toggleSelect}
          onPreview={openPreview}
          onEdit={openEdit}
          page={page}
          pageSize={pageSize}
          total={total}
          onPage={(p) => setParam("page", String(p))}
          onPageSize={(s) => setParam("page_size", String(s))}
        />
      )}

      {/* 整页拖拽遮罩 */}
      {pageDrag && (
        <div
          style={{
            position: "fixed", inset: 0, zIndex: 100,
            background: "rgba(79,70,229,0.12)", border: "3px dashed var(--brand-600)",
            display: "grid", placeItems: "center", pointerEvents: "none",
          }}
        >
          <div
            style={{
              background: "#fff", padding: "20px 36px", borderRadius: 16,
              boxShadow: "var(--shadow-modal)", fontSize: 18, fontWeight: 600,
              color: "var(--brand-600)",
            }}
          >
            松手即可上传素材
          </div>
        </div>
      )}

      {/* 批量对话框 */}
      <Modal
        title={batchModal === "category" ? "批量修改分类" : batchModal === "tagAdd" ? "批量加标签" : "批量去标签"}
        open={batchModal !== null}
        onCancel={() => setBatchModal(null)}
        onOk={() => {
          if (batchModal === "category") void runBatch("recategorize", { category_id: batchValue });
          else if (batchModal === "tagAdd") void runBatch("tag_add", { tag: batchValue });
          else void runBatch("tag_remove", { tag: batchValue });
        }}
        okText="确定"
        cancelText="取消"
        width={420}
      >
        {batchModal === "category" ? (
          <Select
            style={{ width: "100%" }}
            placeholder="选择分类"
            value={batchValue || undefined}
            options={categoryOptions}
            onChange={setBatchValue}
          />
        ) : (
          <Select
            mode="tags"
            style={{ width: "100%" }}
            placeholder="输入标签后回车"
            value={batchValue ? [batchValue] : []}
            options={tagOptions}
            onChange={(v) => setBatchValue(v[v.length - 1] ?? "")}
          />
        )}
        <Typography.Paragraph className="caption" type="secondary" style={{ marginTop: 12 }}>
          将应用到已选的 {selected.size} 个素材。
        </Typography.Paragraph>
      </Modal>

      {/* 预览/编辑抽屉 */}
      <MediaPreviewDrawer
        assetId={drawer.id}
        open={drawer.open}
        mode={drawer.mode}
        onClose={closeDrawer}
        onDeleted={() => queryClient.invalidateQueries({ queryKey: ["assets"] })}
      />

      <style>{`
        .asset-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
          gap: 16px;
        }
        @media (min-width: 1440px) {
          .asset-grid { grid-template-columns: repeat(5, 1fr); }
        }
      `}</style>
    </div>
  );
}

// ---------------- 分页（PRD 6.5：24/48/96 + 居右）

function Pager({
  page, pageSize, total, onPage, onPageSize, fetching,
}: {
  page: number; pageSize: number; total: number;
  onPage: (p: number) => void; onPageSize: (s: number) => void; fetching?: boolean;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div
      style={{
        display: "flex", justifyContent: "flex-end", alignItems: "center",
        gap: 8, marginTop: 20,
      }}
    >
      {fetching && <Spin size="small" />}
      <Select
        size="small"
        value={pageSize}
        style={{ width: 110 }}
        options={[24, 48, 96].map((n) => ({ value: n, label: `每页 ${n} 条` }))}
        onChange={onPageSize}
      />
      <Button size="small" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        上一页
      </Button>
      <span className="caption tabular" style={{ color: "var(--text-2)" }}>
        {page} / {pages}
      </span>
      <Button size="small" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        下一页
      </Button>
    </div>
  );
}

// ---------------- 表格视图

function TableView({
  items, selected, onToggle, onPreview, onEdit,
  page, pageSize, total, onPage, onPageSize,
}: {
  items: Asset[];
  selected: Set<string>;
  onToggle: (id: string) => void;
  onPreview: (a: Asset) => void;
  onEdit: (a: Asset) => void;
  page: number; pageSize: number; total: number;
  onPage: (p: number) => void; onPageSize: (s: number) => void;
}) {
  return (
    <div style={{ background: "var(--fill-2)", borderRadius: "var(--radius-card)", padding: 4 }}>
      <Table<Asset>
        rowKey="id"
        size="middle"
        dataSource={items}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          pageSizeOptions: [24, 48, 96],
          showTotal: (t) => `共 ${t} 条`,
          onChange: (p, ps) => {
            if (ps !== pageSize) onPageSize(ps);
            else onPage(p);
          },
        }}
        rowSelection={{
          selectedRowKeys: Array.from(selected),
          onSelect: (record, selectRow) => {
            // 逐行切换：selected 与 antd selectedRowKeys 保持同步
            if (selectRow === selected.has(record.id)) onToggle(record.id);
          },
        }}
        columns={[
          {
            title: "素材",
            dataIndex: "name",
            render: (_, a) => (
              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <div style={{ width: 56, height: 42, borderRadius: 6, overflow: "hidden", background: "var(--fill-1)", flexShrink: 0 }}>
                  {a.thumb_url && a.status !== "processing" ? (
                    <img src={a.thumb_url} alt="" loading="lazy"
                      style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                  ) : null}
                </div>
                <span className="body-strong" style={{ maxWidth: 240, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {a.name}
                </span>
              </div>
            ),
          },
          {
            title: "类型",
            width: 90,
            render: (_, a) => (
              <Tag color={a.kind === "video" ? "blue" : "cyan"}>
                {a.kind === "video" ? "视频" : "图片"}
              </Tag>
            ),
          },
          {
            title: "时长",
            width: 90,
            render: (_, a) =>
              a.duration != null ? `${Math.floor(a.duration / 60)}:${String(Math.floor(a.duration % 60)).padStart(2, "0")}` : "—",
          },
          {
            title: "标签",
            render: (_, a) => (
              <Space size={4} wrap>
                {a.tags.slice(0, 3).map((t) => <Tag key={t}>{t}</Tag>)}
                {a.tags.length > 3 ? <span className="caption-2">+{a.tags.length - 3}</span> : null}
              </Space>
            ),
          },
          {
            title: "状态",
            width: 90,
            render: (_, a) => (
              <Tag color={a.status === "active" ? "green" : a.status === "processing" ? "orange" : "default"}>
                {{ active: "可用", processing: "处理中", disabled: "停用" }[a.status]}
              </Tag>
            ),
          },
          {
            title: "上传时间",
            width: 160,
            render: (_, a) =>
              a.created_at ? new Date(a.created_at + "Z").toLocaleString("zh-CN", { hour12: false }) : "—",
          },
          {
            title: "",
            width: 120,
            align: "right",
            render: (_, a) => (
              <Space size={4}>
                <Button type="link" size="small" onClick={() => onPreview(a)}>预览</Button>
                <Button type="link" size="small" onClick={() => onEdit(a)}>编辑</Button>
              </Space>
            ),
          },
        ]}
      />
    </div>
  );
}

function flattenCats(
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
