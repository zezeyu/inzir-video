import {
  Clapperboard,
  Cog,
  Flame,
  Home,
  Image,
  LayoutGrid,
  Mic,
  Store,
  User,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { cn } from "../lib/utils";
import { get } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useWizard } from "../lib/wizard";

const groups = [
  {
    label: "nav.create",
    items: [
      { to: "/", icon: Home, key: "nav.home" },
      { to: "/create", icon: Clapperboard, key: "nav.createVideo" },
      { to: "/viral", icon: Flame, key: "nav.viral" },
      { to: "/digital-human", icon: User, key: "nav.digitalHuman" },
    ],
  },
  {
    label: "nav.assets",
    items: [
      { to: "/works", icon: LayoutGrid, key: "nav.works" },
      { to: "/materials", icon: Image, key: "nav.materials" },
      { to: "/shops", icon: Store, key: "nav.shops" },
    ],
  },
  {
    label: "nav.prefs",
    items: [
      { to: "/voice", icon: Mic, key: "nav.voice" },
      { to: "/settings", icon: Cog, key: "nav.settings" },
    ],
  },
] as const;

export function Sidebar() {
  const { t } = useI18n();
  const resetWizard = useWizard((s) => s.reset);
  const licenseQ = useQuery({
    queryKey: ["license-status"],
    queryFn: () => get<{ activated: boolean; package_name?: string }>("/api/license/status"),
  });
  return (
    <aside className="w-60 shrink-0 bg-[#FBFCFE] border-r border-line px-4 pt-6 pb-4 flex flex-col min-h-screen sticky top-0">
      <div className="flex items-center gap-2.5 px-2 pb-5">
        <div className="w-[34px] h-[34px] rounded-[10px] bg-gradient-to-br from-primary to-[#4F86F7] flex items-center justify-center shadow-primary">
          <svg width="18" height="18" viewBox="0 0 24 24">
            <path d="M9 7.5v9l8-4.5-8-4.5z" fill="#fff" />
          </svg>
        </div>
        <div className="text-[17px] font-extrabold tracking-wide">
          {t("app.name")}
        </div>
      </div>

      {groups.map((g) => (
        <div key={g.label}>
          <div className="text-[11px] text-ink-mute tracking-[0.12em] px-2.5 pt-3.5 pb-1.5">
            {t(g.label as never)}
          </div>
          {g.items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={() => {
                // 点"做视频"开新任务时清空向导残留（避免上次文案串台）
                // 从一键追爆款带文案过来时走 Trending.tsx 的 setWizard，不走这里
                if (item.to === "/create") resetWizard();
              }}
              className={({ isActive }) =>
                cn(
                  "w-full flex items-center gap-2.5 px-3 py-[11px] rounded-xl text-[14.5px] text-ink-soft transition-colors hover:bg-canvas",
                  isActive && "bg-primary-tint text-primary font-bold",
                )
              }
            >
              <item.icon size={19} strokeWidth={1.8} />
              {t(item.key as never)}
            </NavLink>
          ))}
        </div>
      ))}

      <div className="mt-auto px-2.5 pt-4 text-[12.5px] text-ink-mute leading-7">
        {licenseQ.data?.activated ? (
          <div>{t("license.current")}: <span className="text-primary font-bold">{licenseQ.data.package_name || t("license.active")}</span></div>
        ) : licenseQ.data ? (
          <div>{t("license.inactive")}</div>
        ) : licenseQ.isError ? (
          <div>{t("license.unavailable")}</div>
        ) : null}
      </div>
    </aside>
  );
}
