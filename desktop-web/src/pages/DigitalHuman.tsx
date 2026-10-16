import { useState, useRef, useEffect } from "react";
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

      <SynthesizePanel avatars={avatars ?? []} />
    </div>
  );
}

/* ---------------- 供应商配置表单（Duix / 腾讯智影） ---------------- */
function VendorConfigForm({ vendorId, onSaved }: { vendorId: string; onSaved: () => void }) {
  const [apiKey, setApiKey] = useState("");
  const [apiBase, setApiBase] = useState("");
  const [secretId, setSecretId] = useState("");
  const [secretKey, setSecretKey] = useState("");
  const [region, setRegion] = useState("");

  const saveMutation = useMutation({
    mutationFn: () => {
      if (vendorId === "tencent") {
        return post("/api/digital-human/config/tencent", {
          secret_id: secretId,
          secret_key: secretKey,
          region,
        });
      }
      return post("/api/digital-human/config", { api_key: apiKey, api_base: apiBase });
    },
    onSuccess: () => {
      setApiKey(""); setApiBase(""); setSecretId(""); setSecretKey(""); setRegion("");
      onSaved();
    },
  });

  if (vendorId === "tencent") {
    return (
      <div className="space-y-2">
        <p className="text-xs text-gray-600">
          腾讯云控制台搜索「智影」开通 → 访问管理 → API 密钥管理获取 SecretId/SecretKey。
          Key 仅存本机 600 权限文件。
        </p>
        <input
          value={secretId}
          onChange={(e) => setSecretId(e.target.value)}
          placeholder="SecretId"
          className="w-full p-2 border rounded text-sm"
        />
        <input
          type="password"
          value={secretKey}
          onChange={(e) => setSecretKey(e.target.value)}
          placeholder="SecretKey"
          className="w-full p-2 border rounded text-sm"
        />
        <input
          value={region}
          onChange={(e) => setRegion(e.target.value)}
          placeholder="地域（可选，如 ap-guangzhou，留空用默认）"
          className="w-full p-2 border rounded text-sm"
        />
        <Button
          size="sm"
          disabled={(!secretId.trim() || !secretKey.trim()) || saveMutation.isPending}
          onClick={() => saveMutation.mutate()}
        >
          {saveMutation.isPending ? "保存中…" : "保存配置"}
        </Button>
        {saveMutation.isError && (
          <p className="text-xs text-red-500">{(saveMutation.error as any)?.message}</p>
        )}
      </div>
    );
  }

  // Duix
  return (
    <div className="space-y-2">
      <p className="text-xs text-gray-600">实名申请后获得 API Key。Key 仅存本机 600 权限文件，不上传。</p>
      <input
        type="password"
        value={apiKey}
        onChange={(e) => setApiKey(e.target.value)}
        placeholder="API Key"
        className="w-full p-2 border rounded text-sm"
      />
      <input
        value={apiBase}
        onChange={(e) => setApiBase(e.target.value)}
        placeholder="API 地址（可选，留空用默认）"
        className="w-full p-2 border rounded text-sm"
      />
      <Button
        size="sm"
        disabled={!apiKey.trim() || saveMutation.isPending}
        onClick={() => saveMutation.mutate()}
      >
        {saveMutation.isPending ? "保存中…" : "保存配置"}
      </Button>
      {saveMutation.isError && (
        <p className="text-xs text-red-500">{(saveMutation.error as any)?.message}</p>
      )}
    </div>
  );
}

/* ---------------- S7b：合成面板（双供应商） ---------------- */
function SynthesizePanel({ avatars }: { avatars: Avatar[] }) {
  const queryClient = useQueryClient();
  const [avatarId, setAvatarId] = useState("");
  const [vendorId, setVendorId] = useState("duix");
  const [text, setText] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [confirming, setConfirming] = useState(false);

  const { data: vendors } = useQuery({
    queryKey: ["dh-vendors"],
    queryFn: () => get<Array<{ id: string; label: string; api_key_url: string; configured: boolean; masked_key: string }>>("/api/digital-human/vendors"),
  });
  const { data: tasks, refetch: refetchTasks } = useQuery({
    queryKey: ["dh-tasks"],
    queryFn: () => get<any[]>("/api/digital-human/tasks"),
  });
  // 合成中轮询
  const { data: live } = useQuery({
    queryKey: ["dh-task", sessionId],
    queryFn: () => get<any>(`/api/digital-human/tasks/${sessionId}`),
    enabled: !!sessionId,
    refetchInterval: (q) => {
      const s = (q.state.data as any)?.status;
      return s === "processing" || s === "pending" ? 3000 : false;
    },
  });
  useEffect(() => {
    if (live && (live.status === "done" || live.status === "failed" || live.status === "cancelled")) {
      refetchTasks();
    }
  }, [live?.status]);

  const synthMutation = useMutation({
    mutationFn: () => post<{ session_id: string }>("/api/digital-human/synthesize", {
      avatar_id: avatarId,
      avatar_name: avatars.find((a) => a.id === avatarId)?.name ?? "",
      vendor_id: vendorId,
      text,
    }),
    onSuccess: (res) => {
      setSessionId(res.session_id);
      setConfirming(false);
      refetchTasks();
    },
  });

  const cancelSynth = useMutation({
    mutationFn: () => post(`/api/digital-human/tasks/${sessionId}/cancel`, {}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dh-task", sessionId] }),
  });

  const vendor = vendors?.find((v) => v.id === vendorId);
  const availableAvatars = avatars.filter((a) => a.status === "available");
  // 字数↔时长联动：约 3.3 字/秒
  const estSec = text.trim() ? Math.round((text.trim().length / 3.3) * 10) / 10 : 0;
  const overLimit = text.trim().length > 150;
  const canSubmit = avatarId && text.trim() && !overLimit && vendor?.configured && !synthMutation.isPending;

  // 界面明示：声音来源
  return (
    <Card className="mt-6">
      <CardBody>
        <h3 className="text-lg font-semibold mb-1">生成口播视频</h3>
        <p className="text-xs text-gray-500 mb-4">
          数字人声音来自上传视频原声，暂不支持"我的声音"音色（S7b1 拆解②查证结论）。
        </p>

        {/* 供应商选择 */}
        <div className="mb-4">
          <label className="text-sm font-medium">供应商</label>
          <div className="flex gap-2 mt-2">
            {vendors?.map((v) => (
              <button
                key={v.id}
                onClick={() => setVendorId(v.id)}
                className={`px-4 py-2 rounded-lg border text-sm transition-all ${
                  vendorId === v.id
                    ? "border-primary bg-primary-tint font-bold"
                    : "border-line hover:border-primary/50"
                }`}
              >
                {v.label}
                {!v.configured && <span className="ml-1 text-xs text-orange-500">(未配置)</span>}
              </button>
            ))}
          </div>
          {vendor && !vendor.configured && (
            <div className="mt-2 p-3 bg-orange-50 border border-orange-200 rounded">
              <p className="text-xs text-orange-700 mb-2">
                {vendor.label} 未配置
                {vendor.api_key_url && (
                  <button
                    className="ml-1 text-primary underline"
                    onClick={() => openExternalUrl(vendor.api_key_url)}
                  >
                    去官网申请 ↗
                  </button>
                )}
              </p>
              <VendorConfigForm
                vendorId={vendor.id}
                onSaved={() => queryClient.invalidateQueries({ queryKey: ["dh-vendors"] })}
              />
            </div>
          )}
        </div>

        {/* 选形象 */}
        <div className="mb-4">
          <label className="text-sm font-medium">选择形象</label>
          <select
            value={avatarId}
            onChange={(e) => setAvatarId(e.target.value)}
            className="w-full mt-2 p-2 border rounded"
          >
            <option value="">请选择…</option>
            {availableAvatars.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
          {!availableAvatars.length && (
            <p className="text-xs text-gray-500 mt-1">暂无可用形象，请先上传并等待克隆完成</p>
          )}
        </div>

        {/* 文案 */}
        <div className="mb-4">
          <label className="text-sm font-medium">
            口播文案
            <span className="ml-2 text-xs font-normal text-gray-500">
              {text.trim().length}/150 字 · 约 {estSec} 秒
            </span>
          </label>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={4}
            placeholder="输入口播文案，150字内，约45秒"
            className="w-full mt-2 p-2 border rounded text-sm"
          />
          {overLimit && (
            <p className="text-xs text-red-500 mt-1">超 {text.trim().length - 150} 字，请精简到150字内</p>
          )}
        </div>

        {/* 确认生成（红线） */}
        {!confirming ? (
          <Button disabled={!canSubmit} onClick={() => setConfirming(true)}>
            确认生成
          </Button>
        ) : (
          <div className="p-3 bg-gray-50 rounded border">
            <p className="text-sm mb-2">
              确认用 <b>{vendor?.label}</b> 为 <b>{availableAvatars.find((a) => a.id === avatarId)?.name}</b> 生成约 {estSec} 秒口播？
            </p>
            <p className="text-xs text-gray-500 mb-3">点确认后才调用合成接口，费用按实际合成时长结算。</p>
            <div className="flex gap-2">
              <Button
                disabled={synthMutation.isPending}
                onClick={() => synthMutation.mutate()}
              >
                {synthMutation.isPending ? "提交中…" : "确认，开始合成"}
              </Button>
              <Button variant="outline" onClick={() => setConfirming(false)}>返回修改</Button>
            </div>
            {synthMutation.isError && (
              <p className="text-xs text-red-500 mt-2">{(synthMutation.error as any)?.message}</p>
            )}
          </div>
        )}

        {/* 进度 */}
        {live && (live.status === "processing" || live.status === "pending") && (
          <div className="mt-4 p-3 border rounded">
            <div className="flex items-center gap-2 text-sm">
              <Loader2 size={16} className="animate-spin" />
              合成中… {Math.round(live.progress ?? 0)}%
            </div>
            <div className="w-full bg-gray-200 rounded-full h-2 mt-2">
              <div
                className="bg-primary h-2 rounded-full transition-all"
                style={{ width: `${live.progress ?? 0}%` }}
              />
            </div>
            <Button variant="outline" size="sm" className="mt-2" onClick={() => cancelSynth.mutate()}>
              取消
            </Button>
          </div>
        )}
        {live?.status === "done" && live.takes?.length > 0 && (
          <div className="mt-4 p-3 border rounded bg-green-50">
            <p className="text-sm text-green-700 mb-2">合成完成 ✓</p>
            {live.takes[live.takes.length - 1]?.video_path && (
              <video
                src={live.takes[live.takes.length - 1].video_path}
                controls
                className="w-full max-w-md rounded"
              />
            )}
          </div>
        )}
        {live?.status === "failed" && (
          <div className="mt-4 p-3 border rounded bg-red-50">
            <p className="text-sm text-red-600">合成失败：{live.error || "未知错误"}</p>
          </div>
        )}

        {/* 任务历史 */}
        {tasks && tasks.length > 0 && (
          <div className="mt-6 pt-4 border-t">
            <h4 className="text-sm font-semibold mb-2">历史任务</h4>
            <div className="space-y-2">
              {tasks.map((t: any) => (
                <div key={t.id} className="text-sm p-2 border rounded flex items-center gap-2">
                  <span className="font-medium">{t.avatar_name || "—"}</span>
                  <span className="text-gray-500 truncate max-w-[200px]">{t.text_preview}</span>
                  <span className="text-gray-500">{t.vendor_label}</span>
                  <span className={
                    t.status === "done" ? "text-green-600"
                    : t.status === "failed" ? "text-red-600"
                    : "text-blue-600"
                  }>
                    {t.status === "done" ? "完成 ✓" : t.status === "failed" ? "失败" : t.status === "cancelled" ? "已取消" : "进行中"}
                  </span>
                  <span className="text-gray-400 text-xs ml-auto">{t.created_at?.slice(5, 16)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
