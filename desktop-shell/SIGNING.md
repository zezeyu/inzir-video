# macOS 安装包签名/公证指南

目标：客户 Mac 双击打开不弹"已损坏"，可直接运行。

## 前置（用户在 Mac 上做一次）

1. **Apple Developer 账号**：需付费开发者账号（$99/年），在
   [developer.apple.com](https://developer.apple.com) 注册。
2. **证书**：Xcode → Settings → Accounts → Manage Certificates → 点 `+`
   添加 **Developer ID Application** 证书（用于分发签名）。
   确认钥匙串里有 `Developer ID Application: xxx (TEAMID)`。
3. **公证密钥**：在 [appleid.apple.com](https://appleid.apple.com) 生成
   **App 专用密码**（App-Specific Password），记下。
4. **Team ID**：在 [developer.apple.com/account](https://developer.apple.com/account)
   Membership 页面找到 Team ID（10位字母数字）。

## 打包步骤（用户 Mac 终端）

```bash
cd /Users/heze/github/inzir-video
git pull

# 1. 填 Team ID（只需做一次）
# 编辑 desktop-shell/package.json，把 "teamId": "TEAM_ID_PLACEHOLDER" 换成真实 Team ID

# 2. 设置公证环境变量（每次打包前）
export APPLE_ID="你的Apple ID邮箱"
export APPLE_APP_SPECIFIC_PASSWORD="xxxx-xxxx-xxxx-xxxx"
export APPLE_TEAM_ID="你的Team ID"

# 3. 构建前端 + 预检 + 打包
bash scripts/refresh.sh          # 构建前端
cd desktop-shell
npm run predist                  # 15项预检（含签名配置检查）
npm run dist                     # 出 dmg（自动签名+公证）
```

产物在 `desktop-shell/release/` 下的 `.dmg` 文件。

## 验证

在另一台干净 Mac 上双击 dmg → 拖到应用程序 → 打开，
不应出现"已损坏"提示。如仍提示，检查：
- `spctl -a -vv 引知智影.app` 应显示 `accepted` + `Developer ID`
- 公证日志：electron-builder 输出里找 `notarizing` 是否成功

## 云端能做的

- `npm run predist` 的签名配置检查（teamId 非占位符、entitlements 存在）
- 真出包必须在 Mac 上跑（需要钥匙串里的证书），云端 Linux 出不了签名的 mac 包。
