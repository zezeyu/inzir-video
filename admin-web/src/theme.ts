// AntD 主题定制：全部 token 覆盖集中在这一处（DEV 6.4）。

import type { ThemeConfig } from "antd";

export const adminTheme: ThemeConfig = {
  token: {
    colorPrimary: "#4F46E5",
    colorSuccess: "#10B981",
    colorWarning: "#F59E0B",
    colorError: "#EF4444",
    colorInfo: "#3B82F6",
    colorText: "#1F2329",
    colorTextSecondary: "#4E5761",
    colorTextTertiary: "#8F959E",
    colorBorder: "#E5E6EB",
    colorBgLayout: "#F5F6F8",
    colorBgContainer: "#FFFFFF",
    borderRadius: 8,
    fontFamily:
      '-apple-system, BlinkMacSystemFont, "PingFang SC", "HarmonyOS Sans SC", "MiSans", "Microsoft YaHei", sans-serif',
    fontSize: 14,
    motionDurationFast: "0.15s",
    motionDurationMid: "0.24s",
    boxShadow: "0 1px 2px rgba(31,35,41,0.06)",
    boxShadowSecondary: "0 8px 24px rgba(31,35,41,0.12)",
  },
  components: {
    Button: { controlHeight: 32, primaryShadow: "none" },
    Input: { controlHeight: 32 },
    Select: { controlHeight: 32 },
    Card: { borderRadiusLG: 12 },
    Modal: { borderRadiusLG: 16 },
    Drawer: { borderRadiusLG: 16 },
    Table: { headerBg: "#F5F6F8", rowHoverBg: "#FAFBFC" },
    Tag: { borderRadiusSM: 6 },
  },
};
