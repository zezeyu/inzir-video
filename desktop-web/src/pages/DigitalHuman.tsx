import { useState, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Upload, Trash2, User } from "lucide-react";
import { Card, CardBody } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { get, post, del } from "../lib/api";
import { openExternalUrl } from "../lib/openExternal";
import { PageHeader } from "../components/PageHeader";

interface Avatar {
  id: string;
  name: string;
  status: string;
  created_at: string;
  error?: string;
}

export default function DigitalHuman() {
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [uploadError, setUploadError] = useState("");

  const { data: avatars, isLoading } = useQuery({
    queryKey: ["dh-avatars"],
    queryFn: () => get<Avatar[]>("/api/digital-human/avatars"),
    // S7a：有克隆中任务时每3秒轮询
    refetchInterval: (query) => {
      const data = query.state.data as Avatar[] | undefined;
      return data?.some((a) => a.status === "cloning" || a.status === "pending") ? 3000 : false;
    },
  });

  const { data: dhStatus } = useQuery({
    queryKey: ["dh-status"],
    queryFn: () => get<{ api_configured: boolean; provider: string; api_key_masked?: string; api_base?: string; api_key_url?: string }>("/api/digital-human/status"),
  });
  const [showConfig, setShowConfig] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [apiBase, setApiBase] = useState("");

  const saveConfigMutation = useMutation({
    mutationFn: () => post("/api/digital-human/config", { api_key: apiKey, api_base: apiBase }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dh-status"] });
      setShowConfig(false);
      setApiKey("");
      setApiBase("");
    },
  });

  const uploadMutation = useMutation({
    mutationFn: async (formData: FormData) => {
      const res = await fetch("/api/digital-human/avatars/upload", {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (data.code !== 0) throw new Error(data.message || "上传失败");
      return data;
    },
    onSuccess: () => {
      setUploadError("");
      setName("");
      if (fileRef.current) fileRef.current.value = "";
      queryClient.invalidateQueries({ queryKey: ["dh-avatars"] });
    },
    onError: (e: any) => {
      setUploadError(e.message || "上传失败");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => del(`/api/digital-human/avatars/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dh-avatars"] }),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => post(`/api/digital-human/avatars/${id}/cancel`, {}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dh-avatars"] }),
  });

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    // 前端校验：MP4/MOV，<50MB
    if (!/\.(mp4|mov)$/i.test(file.name)) {
      setUploadError("只支持 MP4/MOV 格式");
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      setUploadError("视频太大，请控制在50MB内");
      return;
    }
    setUploadError("");
    const fd = new FormData();
    fd.append("file", file);
    fd.append("name", name);
    uploadMutation.mutate(fd);
  };

  return (
    <div className="p-6">
      <PageHeader title="数字人" sub="上传10秒真人视频，克隆你的数字形象" />

      {!dhStatus?.api_configured && (
        <div className="mb-4 p-3 bg-yellow-50 border border-yellow-200 rounded text-sm text-yellow-800">
          <div className="flex items-center justify-between">
            <span>Duix 云API（口播视频克隆 · 批量出片）未配置（需实名申请），当前仅保存视频，配置后可发起克隆。</span>
            <Button size="sm" variant="outline" onClick={() => setShowConfig(!showConfig)}>
              {showConfig ? "收起" : "去配置"}
            </Button>
          </div>
          {showConfig && (
            <div className="mt-3 pt-3 border-t border-yellow-200 space-y-3">
              <div>
                <label className="text-xs font-medium">
                  API Key
                  {dhStatus?.api_key_url && (
                    <button
                      type="button"
                      onClick={() => openExternalUrl(dhStatus.api_key_url ?? "")}
                      className="ml-2 text-xs font-normal text-primary hover:underline"
                    >
                      去官网申请 ↗
                    </button>
                  )}
                </label>
                <input
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="实名申请后获得的 API Key"
                  className="w-full mt-1 p-2 border rounded text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium">API 地址（可选）</label>
                <input
                  value={apiBase}
                  onChange={(e) => setApiBase(e.target.value)}
                  placeholder="https://api.duix.com（留空用默认）"
                  className="w-full mt-1 p-2 border rounded text-sm"
                />
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  disabled={!apiKey.trim() || saveConfigMutation.isPending}
                  onClick={() => saveConfigMutation.mutate()}
                >
                  {saveConfigMutation.isPending ? "保存中…" : "保存"}
                </Button>
                <span className="text-xs text-yellow-700 self-center">
                  Key 仅存本机 600 权限文件，不上传
                </span>
              </div>
            </div>
          )}
        </div>
      )}
      {dhStatus?.api_configured && (
        <div className="mb-4 p-3 bg-green-50 border border-green-200 rounded text-sm text-green-800 flex items-center justify-between">
          <span>Duix 云API（口播视频克隆 · 批量出片）已配置（{dhStatus.api_key_masked}）</span>
          <Button size="sm" variant="outline" onClick={() => setShowConfig(!showConfig)}>
            {showConfig ? "收起" : "修改"}
          </Button>
        </div>
      )}
      {showConfig && dhStatus?.api_configured && (
        <div className="mb-4 p-3 bg-white border rounded text-sm space-y-3">
          <div>
            <label className="text-xs font-medium">API Key（留空不改）</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="不改请留空"
              className="w-full mt-1 p-2 border rounded text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-medium">API 地址</label>
            <input
              value={apiBase}
              onChange={(e) => setApiBase(e.target.value)}
              placeholder={dhStatus.api_base || "https://api.duix.com"}
              className="w-full mt-1 p-2 border rounded text-sm"
            />
          </div>
          <Button
            size="sm"
            disabled={saveConfigMutation.isPending}
            onClick={() => saveConfigMutation.mutate()}
          >
            {saveConfigMutation.isPending ? "保存中…" : "保存"}
          </Button>
        </div>
      )}

      <Card>
        <CardBody>
          <h3 className="text-lg font-semibold mb-4">上传形象视频</h3>
          <div className="flex gap-2 mb-2">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="形象名称（可选）"
              className="p-2 border rounded w-48"
            />
            <input
              ref={fileRef}
              type="file"
              accept=".mp4,.mov"
              onChange={handleFile}
              className="hidden"
            />
            <Button
              onClick={() => fileRef.current?.click()}
              disabled={uploadMutation.isPending}
              className="flex items-center gap-1"
            >
              {uploadMutation.isPending ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Upload size={14} />
              )}
              选择10秒视频
            </Button>
          </div>
          {uploadError && <p className="text-sm text-red-600">{uploadError}</p>}
          <p className="text-xs text-gray-500 mt-2">要求：真人出镜、10秒左右、MP4/MOV、50MB内</p>
        </CardBody>
      </Card>

      <Card>
        <CardBody>
          <h3 className="text-lg font-semibold mb-4">我的形象</h3>
          {isLoading ? (
            <div className="flex items-center gap-2"><Loader2 className="animate-spin" /> 加载中…</div>
          ) : !avatars?.length ? (
            <p className="text-sm text-gray-500">还没有形象，上传视频开始克隆</p>
          ) : (
            <div className="grid grid-cols-3 gap-4">
              {avatars.map((a) => (
                <div key={a.id} className="border rounded p-3">
                  <div className="flex items-center gap-2 mb-2">
                    <User size={20} className="text-gray-400" />
                    <span className="font-medium truncate">{a.name}</span>
                  </div>
                  <div className="text-xs text-gray-500 mb-2">
                    {a.status === "available" && <span className="text-green-600">可用 ✓</span>}
                    {a.status === "cloning" && <span className="text-blue-600">克隆中…</span>}
                    {a.status === "pending" && <span className="text-gray-500">等待中</span>}
                    {a.status === "failed" && <span className="text-red-600">失败</span>}
                  </div>
                  {a.error && <p className="text-xs text-red-500 mb-2">{a.error}</p>}
                  <div className="flex gap-2">
                    {(a.status === "cloning" || a.status === "pending") && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => cancelMutation.mutate(a.id)}
                      >
                        取消
                      </Button>
                    )}
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => deleteMutation.mutate(a.id)}
                      className="flex items-center gap-1"
                    >
                      <Trash2 size={12} /> 删除
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
