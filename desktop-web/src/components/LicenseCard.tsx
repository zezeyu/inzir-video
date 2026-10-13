import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Ticket } from "lucide-react";
import { Card, CardBody } from "./ui/card";
import { Button } from "./ui/button";
import { get, post } from "../lib/api";

interface LicenseStatus {
  activated: boolean;
  package_name?: string;
  dubbing_hours_total?: number;
  activated_at?: string;
}

export function LicenseCard() {
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [error, setError] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["license-status"],
    queryFn: async () => {
      const res: any = await get("/api/license/status");
      return res.data as LicenseStatus;
    },
  });

  const redeemMutation = useMutation({
    mutationFn: async (c: string) => {
      const res: any = await post("/api/license/redeem", { code: c });
      return res;
    },
    onSuccess: (res: any) => {
      setError("");
      setCode("");
      queryClient.invalidateQueries({ queryKey: ["license-status"] });
      alert(res.message || "开通成功");
    },
    onError: (e: any) => {
      setError(e?.response?.data?.detail || e?.response?.data?.message || e.message || "兑换失败");
    },
  });

  if (isLoading) {
    return <Card><CardBody className="flex items-center gap-2"><Loader2 className="animate-spin" /> 加载中…</CardBody></Card>;
  }

  return (
    <Card>
      <CardBody>
        <h3 className="text-lg font-semibold mb-4">软件授权</h3>

        {data?.activated ? (
          <div className="flex items-center gap-2 text-green-600 mb-4">
            <CheckCircle2 size={18} />
            <span>
              已激活：{data.package_name}
              {data.dubbing_hours_total != null && (
                <span className="text-gray-500 ml-2">（配音时长 {data.dubbing_hours_total} 小时）</span>
              )}
            </span>
          </div>
        ) : (
          <p className="text-sm text-gray-500 mb-4">未激活，输入兑换码开通</p>
        )}

        <div className="flex gap-2">
          <input
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="输入兑换码，如 INZIR-XXXX-XXXX-XXXX"
            className="flex-1 p-2 border rounded font-mono uppercase"
          />
          <Button
            disabled={!code.trim() || redeemMutation.isPending}
            onClick={() => redeemMutation.mutate(code.trim())}
            className="flex items-center gap-1"
          >
            {redeemMutation.isPending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Ticket size={14} />
            )}
            兑换
          </Button>
        </div>
        {error && <p className="text-sm text-red-600 mt-2">{error}</p>}
      </CardBody>
    </Card>
  );
}
