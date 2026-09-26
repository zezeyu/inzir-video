-- 引知智影 macOS 启动入口（编译为 .app）
-- 只做一件事：后台调用 launcher.sh。不显示终端窗口，服务就绪后由
-- launcher.sh 负责打开浏览器窗口。
set appDir to POSIX path of (path to me)
set launcherPath to appDir & "Contents/Resources/launcher.sh"
do shell script "nohup /bin/bash " & quoted form of launcherPath & " >/dev/null 2>&1 &"
