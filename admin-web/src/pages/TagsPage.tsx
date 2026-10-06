// 标签管理（F-06）：联想、重命名、合并、删除（提示影响素材数）。

import { useState } from "react";
import { Button, Card, Input, Modal, Select, Table, Typography, message, Popconfirm, Tag } from "antd";
import { Plus, Pencil, Trash2, GitMerge, Search } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { taxonomyApi } from "../api/resources";
import type { Tag as TagItem } from "../api/types";
import { BizHttpError } from "../api/client";

export default function TagsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [modal, setModal] = useState<null | { mode: "create" | "rename" | "merge"; target?: TagItem }>(null);
  const [value, setValue] = useState("");
  const [mergeTarget, setMergeTarget] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["tags", search],
    queryFn: () => taxonomyApi.tags(search || undefined),
  });
  const tags = data?.items ?? [];
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["tags"] });
  const onError = (err: unknown) =>
    message.error(err instanceof BizHttpError ? err.message : "操作失败，请重试");

  const create = useMutation({
    mutationFn: () => taxonomyApi.createTag(value.trim()),
    onSuccess: () => { message.success("已创建"); setModal(null); setValue(""); invalidate(); },
    onError,
  });
  const rename = useMutation({
    mutationFn: () => taxonomyApi.renameTag(modal!.target!.id, value.trim()),
    onSuccess: () => { message.success("已重命名，引用该标签的素材已同步"); setModal(null); invalidate(); },
    onError,
  });
  const merge = useMutation({
    mutationFn: () => taxonomyApi.mergeTag(modal!.target!.id, mergeTarget),
    onSuccess: (d) => {
      message.success(`已合并，${d.moved_assets} 个素材改用了目标标签`);
      setModal(null); setMergeTarget(""); invalidate();
      queryClient.invalidateQueries({ queryKey: ["assets"] });
    },
    onError,
  });
  const remove = useMutation({
    mutationFn: (id: string) => taxonomyApi.deleteTag(id),
    onSuccess: (d) => {
      message.success(`已删除，${d.affected_assets} 个素材移除了该标签`);
      invalidate();
      queryClient.invalidateQueries({ queryKey: ["assets"] });
    },
    onError,
  });

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <div>
          <Typography.Title level={3} className="h1" style={{ margin: 0 }}>标签管理</Typography.Title>
          <Typography.Text className="caption" type="secondary">共 {data?.total ?? 0} 个标签</Typography.Text>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <Input
            allowClear
            prefix={<Search size={14} color="var(--text-3)" />}
            placeholder="搜索标签"
            style={{ width: 200 }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Button type="primary" icon={<Plus size={16} />} onClick={() => { setModal({ mode: "create" }); setValue(""); }}>
            新建标签
          </Button>
        </div>
      </div>

      <Card styles={{ body: { padding: 8 } }}>
        <Table<TagItem>
          rowKey="id"
          loading={isLoading}
          dataSource={tags}
          pagination={{ pageSize: 20, hideOnSinglePage: true }}
          columns={[
            {
              title: "标签",
              render: (_, t) => <Tag style={{ marginRight: 0 }}>{t.name}</Tag>,
            },
            {
              title: "使用素材数",
              width: 140,
              render: (_, t) => <span className="tabular">{t.usage_count}</span>,
            },
            {
              title: "创建时间",
              width: 170,
              render: (_, t) =>
                t.created_at
                  ? new Date(t.created_at + "Z").toLocaleDateString("zh-CN")
                  : "—",
            },
            {
              title: "",
              width: 240,
              align: "right",
              render: (_, t) => (
                <div style={{ display: "flex", gap: 6, justifyContent: "flex-end" }}>
                  <Button
                    size="small"
                    icon={<Pencil size={14} />}
                    onClick={() => { setModal({ mode: "rename", target: t }); setValue(t.name); }}
                  >
                    重命名
                  </Button>
                  <Button
                    size="small"
                    icon={<GitMerge size={14} />}
                    onClick={() => { setModal({ mode: "merge", target: t }); setMergeTarget(""); }}
                  >
                    合并
                  </Button>
                  <Popconfirm
                    title={`删除标签「${t.name}」？`}
                    description={
                      t.usage_count > 0
                        ? `${t.usage_count} 个素材将移除该标签（素材本身保留）。`
                        : "该标签没有素材在用。"
                    }
                    okText="删除"
                    cancelText="取消"
                    okButtonProps={{ danger: true }}
                    onConfirm={() => remove.mutate(t.id)}
                  >
                    <Button size="small" danger icon={<Trash2 size={14} />}>删除</Button>
                  </Popconfirm>
                </div>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title={
          modal?.mode === "create" ? "新建标签" :
          modal?.mode === "rename" ? `重命名「${modal.target?.name}」` :
          modal ? `把「${modal.target?.name}」合并到…` : ""
        }
        open={modal !== null}
        onCancel={() => setModal(null)}
        onOk={() => {
          if (modal?.mode === "create") {
            if (!value.trim()) { message.warning("请输入标签名称"); return; }
            create.mutate();
          } else if (modal?.mode === "rename") {
            if (!value.trim()) { message.warning("请输入标签名称"); return; }
            rename.mutate();
          } else if (modal?.mode === "merge") {
            if (!mergeTarget) { message.warning("请选择目标标签"); return; }
            merge.mutate();
          }
        }}
        confirmLoading={create.isPending || rename.isPending || merge.isPending}
        okText="确定"
        cancelText="取消"
        width={420}
      >
        {modal?.mode === "merge" ? (
          <div>
            <Select
              showSearch
              style={{ width: "100%" }}
              placeholder="选择要并入的标签"
              value={mergeTarget || undefined}
              options={tags
                .filter((t) => t.id !== modal.target?.id)
                .map((t) => ({ value: t.id, label: `${t.name}（${t.usage_count}）` }))}
              onChange={setMergeTarget}
              optionFilterProp="label"
            />
            <Typography.Paragraph className="caption" type="secondary" style={{ marginTop: 12 }}>
              合并后：所有使用「{modal.target?.name}」的素材会改用目标标签，原标签删除。
            </Typography.Paragraph>
          </div>
        ) : (
          <Input
            value={value}
            maxLength={50}
            placeholder="标签名称"
            onChange={(e) => setValue(e.target.value)}
          />
        )}
      </Modal>
    </div>
  );
}
