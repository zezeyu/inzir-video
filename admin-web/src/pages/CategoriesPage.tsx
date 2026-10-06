// 分类管理（F-05）：左树右表，最多两级，拖拽排序（P0 先做上下移动）。

import { useState } from "react";
import {
  Button, Card, Input, Modal, Select, Tree, Typography, message, Popconfirm, Empty,
} from "antd";
import { FolderTree, Plus, Pencil, Trash2, ChevronUp, ChevronDown } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { taxonomyApi } from "../api/resources";
import type { Category } from "../api/types";
import { BizHttpError } from "../api/client";

export default function CategoriesPage() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["categories"],
    queryFn: taxonomyApi.categories,
  });
  const categories = data?.items ?? [];

  const [modal, setModal] = useState<null | { mode: "create" | "edit"; parent?: Category; target?: Category }>(null);
  const [name, setName] = useState("");
  const [scope, setScope] = useState<"video" | "image" | "all">("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["categories"] });
  const onError = (err: unknown) =>
    message.error(err instanceof BizHttpError ? err.message : "操作失败，请重试");

  const create = useMutation({
    mutationFn: () =>
      taxonomyApi.createCategory({
        name: name.trim(),
        parent_id: modal?.parent?.id ?? null,
        kind_scope: modal?.parent ? null : scope,
      }),
    onSuccess: () => { message.success("已创建"); setModal(null); setName(""); invalidate(); },
    onError,
  });
  const update = useMutation({
    mutationFn: () => taxonomyApi.updateCategory(modal!.target!.id, { name: name.trim() }),
    onSuccess: () => { message.success("已保存"); setModal(null); invalidate(); },
    onError,
  });
  const remove = useMutation({
    mutationFn: (id: string) => taxonomyApi.deleteCategory(id),
    onSuccess: (data_) => {
      message.success(
        data_.asset_count > 0
          ? `已删除，${data_.asset_count} 个素材移入「未分类」`
          : "已删除"
      );
      invalidate();
    },
    onError,
  });

  // 同级排序：↑ ↓ 交换 sort_order（拖拽排序为 P1）

  const treeData = categories.map((c, i) => ({
    key: c.id,
    title: `${c.name}（${c.asset_count}）`,
    children: (c.children ?? []).map((ch) => ({
      key: ch.id,
      title: `${ch.name}（${ch.asset_count}）`,
    })),
    index: i,
  }));

  const selected = findCategory(categories, selectedKey);

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <div>
          <Typography.Title level={3} className="h1" style={{ margin: 0 }}>分类管理</Typography.Title>
          <Typography.Text className="caption" type="secondary">
            最多两级 · 共 {data?.total ?? 0} 个分类
          </Typography.Text>
        </div>
        <Button
          type="primary"
          icon={<Plus size={16} />}
          onClick={() => { setModal({ mode: "create" }); setName(""); setScope("all"); }}
        >
          新建分类
        </Button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "300px 1fr", gap: 16 }}>
        <Card title={<span><FolderTree size={15} style={{ verticalAlign: -2 }} /> 分类树</span>} styles={{ body: { padding: 8 } }}>
          {categories.length === 0 && !isLoading ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有分类" style={{ padding: "24px 0" }} />
          ) : (
            <Tree
              treeData={treeData}
              selectedKeys={selectedKey ? [selectedKey] : []}
              onSelect={(keys) => setSelectedKey((keys[0] as string) ?? null)}
              defaultExpandAll
            />
          )}
        </Card>

        <Card>
          {selected ? (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <Typography.Title level={4} style={{ margin: 0 }}>{selected.name}</Typography.Title>
                  <Typography.Text className="caption" type="secondary">
                    {selected.asset_count} 个素材
                    {selected.parent_id ? " · 二级分类" : " · 一级分类"}
                  </Typography.Text>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <Button
                    size="small"
                    icon={<Pencil size={14} />}
                    onClick={() => {
                      setModal({ mode: "edit", target: selected });
                      setName(selected.name);
                    }}
                  >
                    改名
                  </Button>
                  {!selected.parent_id && (
                    <Button
                      size="small"
                      icon={<Plus size={14} />}
                      onClick={() => {
                        setModal({ mode: "create", parent: selected });
                        setName("");
                      }}
                    >
                      加子分类
                    </Button>
                  )}
                  <Popconfirm
                    title={`删除「${selected.name}」？`}
                    description={
                      selected.asset_count > 0
                        ? `${selected.asset_count} 个素材将移入「未分类」。`
                        : "该分类下没有素材。"
                    }
                    okText="删除"
                    cancelText="取消"
                    okButtonProps={{ danger: true }}
                    onConfirm={() => remove.mutate(selected.id)}
                  >
                    <Button size="small" danger icon={<Trash2 size={14} />}>删除</Button>
                  </Popconfirm>
                </div>
              </div>
              <div className="caption" style={{ color: "var(--text-3)", marginTop: 12 }}>
                提示：同级排序可在列表里用 ↑ ↓ 调整（拖拽排序为二期功能）。
              </div>
            </div>
          ) : (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description="从左侧选择一个分类查看详情"
              style={{ padding: "48px 0" }}
            />
          )}
        </Card>
      </div>

      {/* 同级排序列表（右侧卡片下方） */}
      {selected && !selected.parent_id && (
        <Card title="同级排序" style={{ marginTop: 16 }} styles={{ body: { padding: 8 } }}>
          {categories.map((c, i) => (
            <div
              key={c.id}
              style={{
                display: "flex", alignItems: "center", gap: 8,
                padding: "8px 12px", borderRadius: 8,
                background: c.id === selected.id ? "var(--brand-50)" : "transparent",
              }}
            >
              <span style={{ flex: 1 }}>{c.name}</span>
              <span className="caption-2" style={{ color: "var(--text-3)" }}>{c.asset_count} 个素材</span>
              <Button
                size="small"
                type="text"
                icon={<ChevronUp size={14} />}
                disabled={i === 0}
                onClick={() => swapOrder(categories, i, i - 1).then(invalidate).catch(onError)}
              />
              <Button
                size="small"
                type="text"
                icon={<ChevronDown size={14} />}
                disabled={i === categories.length - 1}
                onClick={() => swapOrder(categories, i, i + 1).then(invalidate).catch(onError)}
              />
            </div>
          ))}
        </Card>
      )}

      <Modal
        title={modal?.mode === "edit" ? "重命名分类" : modal?.parent ? `在「${modal.parent.name}」下新建子分类` : "新建分类"}
        open={modal !== null}
        onCancel={() => setModal(null)}
        onOk={() => {
          if (!name.trim()) { message.warning("请输入分类名称"); return; }
          if (modal?.mode === "edit") update.mutate();
          else create.mutate();
        }}
        confirmLoading={create.isPending || update.isPending}
        okText="确定"
        cancelText="取消"
        width={400}
      >
        <Input
          value={name}
          maxLength={50}
          placeholder="分类名称，如：产品实拍"
          onChange={(e) => setName(e.target.value)}
          onPressEnter={() => {
            if (!name.trim()) return;
            if (modal?.mode === "edit") update.mutate();
            else create.mutate();
          }}
        />
        {!modal?.parent && modal?.mode === "create" && (
          <div style={{ marginTop: 12 }}>
            <div className="caption" style={{ color: "var(--text-2)", marginBottom: 6 }}>适用素材</div>
            <Select
              style={{ width: "100%" }}
              value={scope}
              onChange={(v) => setScope(v)}
              options={[
                { value: "all", label: "全部素材" },
                { value: "video", label: "仅视频" },
                { value: "image", label: "仅图片" },
              ]}
            />
          </div>
        )}
      </Modal>
    </div>
  );
}

function findCategory(items: Category[], id: string | null): Category | null {
  if (!id) return null;
  for (const item of items) {
    if (item.id === id) return item;
    const hit = (item.children ?? []).find((c) => c.id === id);
    if (hit) return hit;
  }
  return null;
}

async function swapOrder(list: Category[], i: number, j: number) {
  const a = list[i], b = list[j];
  if (!a || !b) return;
  // sort_order 对调：先给 a 一个临时大值，避免唯一性冲突（服务端无唯一约束，直接交换）
  await taxonomyApi.updateCategory(a.id, { sort_order: b.sort_order });
  await taxonomyApi.updateCategory(b.id, { sort_order: a.sort_order });
}
