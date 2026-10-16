/**
 * 外链统一入口：Electron 下走主进程 shell.openExternal（系统默认浏览器），
 * 非 Electron 环境（浏览器直接访问）回退 window.open。
 * 禁止各处直接 window.open 外链，避免 Electron 内开新窗口白屏/劫持。
 */
export async function openExternalUrl(url: string): Promise<void> {
  const u = String(url || "").trim();
  if (!u) return;
  try {
    const inzir = (window as any)?.inzir;
    if (inzir?.shell?.openExternal) {
      const r = await inzir.shell.openExternal(u);
      if (r?.ok) return;
    }
  } catch {
    /* 掉到回退 */
  }
  window.open(u, "_blank", "noopener");
}
