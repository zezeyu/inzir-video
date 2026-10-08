import { ArrowLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useI18n } from "../lib/i18n";

/** 子页面返回栏（任何子页面必须能返回上一页）。 */
export function PageHeader({
  title,
  sub,
  backTo,
}: {
  title: string;
  sub?: string;
  backTo?: string;
}) {
  const nav = useNavigate();
  const { t } = useI18n();
  return (
    <div>
      <button className="backbar" onClick={() => (backTo ? nav(backTo) : nav(-1))}>
        <ArrowLeft size={16} />
        {t("common.back")}
      </button>
      <div className="page-title">{title}</div>
      {sub && <div className="page-sub">{sub}</div>}
    </div>
  );
}
