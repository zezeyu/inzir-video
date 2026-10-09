// BGM 曲库（C-02）：分类/状态筛选 + 卡片列表 + 上传 + 编辑 + 上架/下架。
// 下架仅管理员可见；试听用后端 audio_url 直播流。

import { useEffect, useRef, useState } from "react";
import {
  Button, Card, Col, Empty, Form, Input, Modal, Popconfirm,
  Row, Select, Space, Tag, Typography, message,
} from "antd";
import { Plus, Play, Pause, Pencil, BadgeCheck, Music2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { bgmApi } from "../api/resources";
import type { BgmTrack } from "../api/types";
import { useAuth } from "../auth";

function formatDuration(sec: number | null): string {
  if (sec == null) return "—";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / 1024 ** 3).toFixed(1)}GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 ** 2).toFixed(1)}MB`;
  return `${Math.max(1, Math.round(bytes / 1024))}KB`;
}

const STATUS_OPTIONS = [
  { value: "", label: "全部状态" },
  { value: "active", label: "上架中" },
  { value: "offline", label: "已下架" },
];

export default function BgmPage() {
  const { me } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = me?.role === "admin";

  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<BgmTrack | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [uploadForm] = Form.useForm();
  const [editForm] = Form.useForm();

  // 试听：单例 audio，点别的自动停
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);
  useEffect(() => {
    const audio = new Audio();
    audioRef.current = audio;
    const onEnd = () => setPlayingId(null);
    audio.addEventListener("ended", onEnd);
    audio.addEventListener("pause", onEnd);
    return () => {
      audio.removeEventListener("ended", onEnd);
      audio.removeEventListener("pause", onEnd);
      audio.pause();
    };
  }, []);

  const togglePlay = (track: BgmTrack) => {
    const audio = audioRef.current;
    if (!audio) return;
    if (playingId === track.id) {
      audio.pause();
      return;
    }
    audio.src = track.audio_url;
    void audio.play().catch(() => {
      message.error("这首暂时播不了，稍后再试");
      setPlayingId(null);
    });
    setPlayingId(track.id);
  };

  const q = useQuery({
    queryKey: ["bgm", category, status],
    queryFn: () =>
      bgmApi.list({
        ...(category ? { category } : {}),
        ...(status ? { status } : {}),
      }),
  });

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["bgm"] });

  const uploadMut = useMutation({
    mutationFn: (v: { file: File; name: string; category: string; license_note: string }) =>
      bgmApi.upload(v.file, { name: v.name, category: v.category, license_note: v.license_note }),
    onSuccess: () => {
      message.success("配乐已上传");
      setUploadOpen(false);
      setFile(null);
      uploadForm.resetFields();
      invalidate();
    },
  });

  const updateMut = useMutation({
    mutationFn: (v: { id: string; name: string; category: string; license_note: string }) =>
      bgmApi.update(v.id, {
        name: v.name,
        category: v.category,
        license_note: v.license_note,
      }),
    onSuccess: () => {
      message.success("已保存");
      setEditTarget(null);
      editForm.resetFields();
      invalidate();
    },
  });

  const statusMut = useMutation({
    mutationFn: (v: { id: string; action: "publish" | "offline" }) =>
      bgmApi.setStatus(v.id, v.action),
    onSuccess: (_d, v) => {
      message.success(v.action === "offline" ? "已下架" : "已上架");
      invalidate();
    },
  });

  const items = q.data?.items ?? [];
  const categories = q.data?.categories ?? [];

  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 16,
          gap: 12,
          flexWrap: "wrap",
        }}
      >
        <Typography.Title level={4} style={{ margin: 0 }}>
          BGM 曲库
        </Typography.Title>
        <Space wrap>
          <Select
            style={{ width: 160 }}
            placeholder="全部分类"
            allowClear
            value={category || undefined}
            onChange={(v) => setCategory(v ?? "")}
            options={categories.map((c) => ({ value: c, label: c }))}
          />
          <Select
            style={{ width: 130 }}
            value={status}
            onChange={setStatus}
            options={STATUS_OPTIONS}
          />
          <Button
            type="primary"
            icon={<Plus size={16} />}
            onClick={() => {
              setFile(null);
              uploadForm.resetFields();
              setUploadOpen(true);
            }}
          >
            上传配乐
          </Button>
        </Space>
      </div>

      {q.isLoading ? null : items.length === 0 ? (
        <Card>
          <Empty description="还没有配乐，点右上角上传第一首吧" />
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {items.map((t) => {
            const active = t.status === "active";
            const playing = playingId === t.id;
            const hasLicense = !!t.license_note?.trim();
            return (
              <Col key={t.id} xs={24} sm={12} lg={8} xl={6}>
                <Card
                  size="small"
                  style={{
                    borderRadius: 12,
                    opacity: active ? 1 : 0.72,
                  }}
                  bodyStyle={{ padding: 14 }}
                >
                  <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
                    <Button
                      shape="circle"
                      type={playing ? "primary" : "default"}
                      icon={playing ? <Pause size={16} /> : <Play size={16} />}
                      onClick={() => togglePlay(t)}
                      aria-label={playing ? "暂停试听" : "试听"}
                    />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <Typography.Text strong ellipsis style={{ display: "block" }}>
                        {t.name}
                      </Typography.Text>
                      <div
                        style={{
                          marginTop: 4,
                          color: "var(--text-3)",
                          fontSize: 12,
                        }}
                      >
                        {formatDuration(t.duration)} · {formatSize(t.file_size)}
                      </div>
                      <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {t.category && <Tag>{t.category}</Tag>}
                        <Tag color={active ? "green" : "default"}>{t.status_name}</Tag>
                        {hasLicense && (
                          <Tag color="blue" icon={<BadgeCheck size={12} />}>
                            有授权
                          </Tag>
                        )}
                      </div>
                    </div>
                  </div>
                  <div
                    style={{
                      marginTop: 12,
                      paddingTop: 10,
                      borderTop: "1px solid var(--border-1)",
                      display: "flex",
                      justifyContent: "flex-end",
                      gap: 4,
                    }}
                  >
                    <Button
                      type="link"
                      size="small"
                      icon={<Pencil size={14} />}
                      onClick={() => {
                        setEditTarget(t);
                        editForm.setFieldsValue({
                          name: t.name,
                          category: t.category,
                          license_note: t.license_note,
                        });
                      }}
                    >
                      编辑
                    </Button>
                    {active ? (
                      isAdmin ? (
                        <Popconfirm
                          title="确定下架这首配乐？客户端将不再能选到它。"
                          okText="下架"
                          cancelText="取消"
                          onConfirm={() => statusMut.mutate({ id: t.id, action: "offline" })}
                        >
                          <Button type="link" size="small" danger>
                            下架
                          </Button>
                        </Popconfirm>
                      ) : null
                    ) : (
                      <Button
                        type="link"
                        size="small"
                        onClick={() => statusMut.mutate({ id: t.id, action: "publish" })}
                      >
                        上架
                      </Button>
                    )}
                  </div>
                </Card>
              </Col>
            );
          })}
        </Row>
      )}

      {/* 上传配乐 */}
      <Modal
        title="上传配乐"
        open={uploadOpen}
        onCancel={() => setUploadOpen(false)}
        onOk={() => uploadForm.submit()}
        okText="上传"
        cancelText="取消"
        confirmLoading={uploadMut.isPending}
        destroyOnClose
      >
        <Form
          form={uploadForm}
          layout="vertical"
          onFinish={(v) => {
            if (!file) {
              message.warning("请先选一个音频文件");
              return;
            }
            uploadMut.mutate({
              file,
              name: (v.name as string).trim(),
              category: (v.category as string).trim(),
              license_note: (v.license_note as string)?.trim() ?? "",
            });
          }}
        >
          <Form.Item label="音频文件" required>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <Button
                icon={<Music2 size={16} />}
                onClick={() => fileInputRef.current?.click()}
              >
                选择文件
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                accept="audio/mpeg,audio/mp4,audio/x-m4a,audio/wav,audio/x-wav,.mp3,.m4a,.wav"
                style={{ display: "none" }}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <Typography.Text type="secondary" ellipsis style={{ flex: 1 }}>
                {file ? `${file.name}（${formatSize(file.size)}）` : "支持 mp3 / m4a / wav"}
              </Typography.Text>
            </div>
          </Form.Item>
          <Form.Item
            name="name"
            label="名称"
            rules={[{ required: true, message: "给这首配乐起个名字" }]}
          >
            <Input placeholder="例如：轻快开场" maxLength={60} />
          </Form.Item>
          <Form.Item
            name="category"
            label="分类"
            rules={[{ required: true, message: "选个分类，方便以后找" }]}
          >
            <Input placeholder="例如：轻快 / 抒情 / 紧张" maxLength={20} list="bgm-categories" />
          </Form.Item>
          <datalist id="bgm-categories">
            {categories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
          <Form.Item name="license_note" label="授权凭证">
            <Input.TextArea
              rows={3}
              placeholder="粘贴授权来源/凭证（选填，有就填上）"
              maxLength={1000}
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* 编辑配乐 */}
      <Modal
        title={`编辑（${editTarget?.name ?? ""}）`}
        open={!!editTarget}
        onCancel={() => setEditTarget(null)}
        onOk={() => editForm.submit()}
        okText="保存"
        cancelText="取消"
        confirmLoading={updateMut.isPending}
        destroyOnClose
      >
        <Form
          form={editForm}
          layout="vertical"
          onFinish={(v) =>
            editTarget &&
            updateMut.mutate({
              id: editTarget.id,
              name: (v.name as string).trim(),
              category: (v.category as string).trim(),
              license_note: (v.license_note as string)?.trim() ?? "",
            })
          }
        >
          <Form.Item
            name="name"
            label="名称"
            rules={[{ required: true, message: "名字不能为空" }]}
          >
            <Input maxLength={60} />
          </Form.Item>
          <Form.Item
            name="category"
            label="分类"
            rules={[{ required: true, message: "分类不能为空" }]}
          >
            <Input maxLength={20} list="bgm-categories-edit" />
          </Form.Item>
          <datalist id="bgm-categories-edit">
            {categories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
          <Form.Item name="license_note" label="授权凭证">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
