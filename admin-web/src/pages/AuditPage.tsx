// 操作日志（C-03）：时间线 + 筛选，管理员可查。

import { useState } from "react";
import { Card, Select, Table, Tag, Typography, DatePicker } from "antd";
import type { Dayjs } from "dayjs";
import { useQuery } from "@tanstack/react-query";
import { auditApi } from "../api/resources";
import type { AuditEntry } from "../api/types";

const ACTION_LABELS: Record<string, { text: string; color: string }> = {
  login: { text: "登录", color: "blue" },
  logout: { text: "退出登录", color: "default" },
  "login.locked": { text: "账号锁定", color: "red" },
  "asset.create": { text: "上传素材", color: "green" },
  "asset.update": { text: "编辑素材", color: "blue" },
  "asset.delete": { text: "删除素材", color: "red" },
  "asset.batch.delete": { text: "批量删除素材", color: "red" },
  "asset.batch.recategorize": { text: "批量改分类", color: "purple" },
  "asset.batch.tag_add": { text: "批量加标签", color: "purple" },
  "asset.batch.tag_remove": { text: "批量去标签", color: "purple" },
  "asset.batch.disable": { text: "批量停用", color: "orange" },
  "asset.batch.enable": { text: "批量启用", color: "green" },
  "asset.enable": { text: "启用素材", color: "green" },
  "asset.disable": { text: "停用素材", color: "orange" },
  "asset.cover": { text: "重选封面", color: "blue" },
  "category.create": { text: "新建分类", color: "cyan" },
  "category.update": { text: "编辑分类", color: "cyan" },
  "category.delete": { text: "删除分类", color: "red" },
  "tag.rename": { text: "重命名标签", color: "cyan" },
  "tag.merge": { text: "合并标签", color: "cyan" },
  "tag.delete": { text: "删除标签", color: "red" },
  "template.create": { text: "新建模板", color: "green" },
  "template.update": { text: "保存模板", color: "blue" },
  "template.edit_draft": { text: "编辑上架模板", color: "blue" },
  "template.publish": { text: "发布模板", color: "green" },
  "template.offline": { text: "下架模板", color: "orange" },
  "template.duplicate": { text: "复制模板", color: "purple" },
  "template.delete": { text: "删除模板", color: "red" },
  "template.cover": { text: "更换模板封面", color: "blue" },
};

function describeDetail(entry: AuditEntry): string {
  const d = entry.detail as Record<string, unknown>;
  if (entry.action === "asset.update" && d) {
    return "修改了 " + Object.keys(d).join("、");
  }
  if (entry.action === "template.publish" && d.version) {
    return `发布 v${d.version}`;
  }
  if (typeof d.count === "number") return `影响 ${d.count} 条`;
  if (typeof d.asset_count === "number") return `影响 ${d.asset_count} 个素材`;
  if (typeof d.affected_assets === "number") return `影响 ${d.affected_assets} 个素材`;
  if (typeof d.moved_assets === "number") return `迁移 ${d.moved_assets} 个素材`;
  if (typeof d.name === "string") return d.name;
  if (typeof d.from === "string" && typeof d.to === "string") return `${d.from} → ${d.to}`;
  return "";
}

export default function AuditPage() {
  const [action, setAction] = useState<string>("");
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null);
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["audit", action, page],
    queryFn: () =>
      auditApi.list({
        action: action || undefined,
        page,
        page_size: 30,
      }),
  });

  const actionGroup = Array.from(new Set(Object.keys(ACTION_LABELS).map((k) => k.split(".")[0])));

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16, gap: 12, flexWrap: "wrap" }}>
        <div>
          <Typography.Title level={3} className="h1" style={{ margin: 0 }}>操作日志</Typography.Title>
          <Typography.Text className="caption" type="secondary">
            谁、何时、对什么、做了什么 · 共 {data?.total ?? 0} 条
          </Typography.Text>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <Select
            allowClear
            style={{ width: 160 }}
            placeholder="操作类型"
            value={action || undefined}
            options={[
              { value: "login", label: "登录相关" },
              { value: "asset", label: "素材相关" },
              { value: "category", label: "分类相关" },
              { value: "tag", label: "标签相关" },
              { value: "template", label: "模板相关" },
            ].filter((o) => actionGroup.includes(String(o.value)))}
            onChange={(v) => { setAction(v ?? ""); setPage(1); }}
          />
          <DatePicker.RangePicker
            value={range}
            onChange={(v) => setRange(v)}
            placeholder={["开始日期", "结束日期"]}
          />
        </div>
      </div>

      <Card styles={{ body: { padding: 8 } }}>
        <Table<AuditEntry>
          rowKey="id"
          loading={isLoading}
          dataSource={data?.items ?? []}
          pagination={{
            current: page,
            pageSize: 30,
            total: data?.total ?? 0,
            showTotal: (t) => `共 ${t} 条`,
            onChange: setPage,
          }}
          columns={[
            {
              title: "时间",
              width: 175,
              render: (_, e) =>
                e.created_at
                  ? new Date(e.created_at + "Z").toLocaleString("zh-CN", { hour12: false })
                  : "—",
            },
            { title: "操作人", width: 120, dataIndex: "username" },
            {
              title: "动作",
              width: 150,
              render: (_, e) => {
                const meta = ACTION_LABELS[e.action] ?? { text: e.action, color: "default" };
                return <Tag color={meta.color}>{meta.text}</Tag>;
              },
            },
            { title: "详情", render: (_, e) => describeDetail(e) || "—" },
            { title: "IP", width: 140, dataIndex: "ip", render: (v) => v || "—" },
          ]}
        />
      </Card>
    </div>
  );
}
