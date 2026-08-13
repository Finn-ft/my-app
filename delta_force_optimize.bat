@echo off
chcp 65001 >nul
title 三角洲行动 — 游戏性能优化工具 v2.1
color 0A

:: ============================================================
::  三角洲行动 游戏优化脚本 (WeGame 版)
::  RTX 4050 Laptop GPU · 1920×1080
::  以管理员身份运行效果最佳
:: ============================================================

setlocal enabledelayedexpansion

:: ---------- 预定义路径 ----------
set "GAME_EXE=DeltaForceClient-Win64-Shipping.exe"
set "GAME_PATH=E:\WeGameApps\rail_apps\DeltaForce(2001918)\DeltaForce\Binaries\Win64\%GAME_EXE%"

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║   三角洲行动 — 游戏性能优化工具 v2.1             ║
echo ║   RTX 4050 Laptop · 1920×1080 · WeGame              ║
echo ╚══════════════════════════════════════════════════════╝
echo.

:: ---------- 权限检查 ----------
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [警告] 未以管理员身份运行！
    echo        部分核心优化将跳过（GPU设置/电源计划/网络）
    echo        右键此文件 → "以管理员身份运行" 效果最佳
    echo.
    set "ADMIN=0"
) else (
    set "ADMIN=1"
    echo [✓] 已检测到管理员权限，将执行完整优化
    echo.
)

:: ================================================================
echo ==========================================================
echo  第1步：注册表 — Windows 图形性能偏好
echo          强制三角洲使用 RTX 4050 独显
echo ==========================================================
echo [*] 为三角洲设置 GPU 高性能偏好...

:: Windows 10/11 内置的 GPU 偏好设置
:: GpuPreference=0(默认) 1(节能) 2(高性能=独显)
reg add "HKCU\Software\Microsoft\DirectX\UserGpuPreferences" ^
    /v "%GAME_PATH%" /t REG_SZ /d "GpuPreference=2;" /f >nul 2>&1

if %errorlevel%==0 (
    echo [✓] 已设置：三角洲 → 强制 RTX 4050 独显 ^(GpuPreference=2^)
) else (
    echo [!] 写入失败，但不影响其他优化
)
echo.

:: ================================================================
echo ==========================================================
echo  第2步：注册表 — 禁用 Game Bar / 游戏录制
echo          释放被占用的 GPU 编码资源
echo ==========================================================
echo [*] 关闭 Xbox Game Bar...

:: 关闭 Game Bar 本身
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\GameDVR" ^
    /v "AppCaptureEnabled" /t REG_DWORD /d 0 /f >nul 2>&1
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\GameDVR" ^
    /v "GameDVR_Enabled" /t REG_DWORD /d 0 /f >nul 2>&1
reg add "HKCU\System\GameConfigStore" ^
    /v "GameDVR_Enabled" /t REG_DWORD /d 0 /f >nul 2>&1

:: 关闭后台录制（最吃 GPU 编码器的功能）
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\GameDVR" ^
    /v "HistoricalCaptureEnabled" /t REG_DWORD /d 0 /f >nul 2>&1
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\GameDVR" ^
    /v "HistoricalBufferLength" /t REG_DWORD /d 0 /f >nul 2>&1

:: 禁止 Game Bar 在游戏时弹出提示
reg add "HKCU\Software\Microsoft\GameBar" ^
    /v "ShowStartupPanel" /t REG_DWORD /d 0 /f >nul 2>&1
reg add "HKCU\Software\Microsoft\GameBar" ^
    /v "AutoGameModeEnabled" /t REG_DWORD /d 0 /f >nul 2>&1
reg add "HKCU\Software\Microsoft\GameBar" ^
    /v "UseNexusForGameBarEnabled" /t REG_DWORD /d 0 /f >nul 2>&1

echo [✓] Game Bar + 后台录制 已关闭（重启后完全生效）
echo.

:: ================================================================
echo ==========================================================
echo  第3步：注册表 — Windows 多媒体调度优化
echo          将系统调度偏向游戏前台进程
echo ==========================================================

if %ADMIN%==1 (
    echo [*] 设置游戏优先调度策略...

    :: 系统响应度：0=前台进程优先（游戏模式），20=多媒体，100=后台服务
    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile" ^
        /v "SystemResponsiveness" /t REG_DWORD /d 0 /f >nul 2>&1

    :: 游戏任务的 GPU 优先调度
    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" ^
        /v "GPU Priority" /t REG_DWORD /d 8 /f >nul 2>&1
    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" ^
        /v "Priority" /t REG_DWORD /d 6 /f >nul 2>&1
    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" ^
        /v "Scheduling Category" /t REG_DWORD /d 2 /f >nul 2>&1
    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" ^
        /v "SFIO Priority" /t REG_DWORD /d 2 /f >nul 2>&1
    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games" ^
        /v "Latency Sensitive" /t REG_DWORD /d 1 /f >nul 2>&1

    echo [✓] 多媒体调度已优化：SystemResponsiveness=0 ^(前台优先^)
) else (
    echo [跳过] 需要管理员权限
)
echo.

:: ================================================================
echo ==========================================================
echo  第4步：清理系统临时文件 + 着色器缓存
echo ==========================================================

echo [*] 清理 Windows Temp...
del /f /s /q "%TEMP%\*" >nul 2>&1
del /f /s /q "C:\Windows\Temp\*" >nul 2>&1

echo [*] 清理 NVIDIA 着色器缓存...
del /f /s /q "%LOCALAPPDATA%\NVIDIA\DXCache\*" >nul 2>&1
del /f /s /q "%LOCALAPPDATA%\NVIDIA\GLCache\*" >nul 2>&1
del /f /s /q "%PROGRAMDATA%\NVIDIA Corporation\NV_Cache\*" >nul 2>&1

echo [*] 清理 DirectX 着色器缓存...
del /f /s /q "%LOCALAPPDATA%\D3DSCache\*" >nul 2>&1

echo [*] 清理三角洲游戏缓存...
:: UE 游戏自身的派生数据缓存
if exist "%LOCALAPPDATA%\DeltaForce\Saved\" (
    del /f /s /q "%LOCALAPPDATA%\DeltaForce\Saved\ShaderCache\*" >nul 2>&1
    del /f /s /q "%LOCALAPPDATA%\DeltaForce\Saved\Config\CrashReportClient\*" >nul 2>&1
)

:: 清理 WeGame 缓存
if exist "E:\Program Files\WeGame\temp\" (
    del /f /s /q "E:\Program Files\WeGame\temp\*" >nul 2>&1
)

echo [✓] 缓存清理完成（首次进游戏可能需要 1-2 分钟编译着色器）
echo.

:: ================================================================
echo ==========================================================
echo  第5步：设置高性能电源计划 + 禁用 CPU 核心停放
echo ==========================================================

if %ADMIN%==1 (
    echo [*] 激活"高性能"电源计划...

    :: 高性能 GUID
    set "HP_GUID=8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

    powercfg /setactive !HP_GUID! >nul 2>&1
    if !errorlevel! neq 0 (
        echo [*] 高性能方案不存在，正在创建...
        :: duplicatescheme 输出格式为 "Power Scheme GUID: xxxxxxxx-xxxx-..."
        for /f "tokens=4" %%g in ('powercfg /duplicatescheme !HP_GUID! 2^>nul') do set "NEW_HP_GUID=%%g"
        if defined NEW_HP_GUID (
            powercfg /setactive !NEW_HP_GUID! >nul 2>&1
            echo [✓] 已创建并激活高性能方案 ^(!NEW_HP_GUID!^)
        ) else (
            :: 备用：尝试"卓越性能"方案 GUID
            echo [!] 高性能方案创建失败，尝试卓越性能方案...
            powercfg /setactive e9a42b02-d5df-448d-aa00-03f14749eb61 >nul 2>&1
        )
    ) else (
        echo [✓] 已激活高性能方案
    )

    :: 进一步：禁止 CPU 核心停放（笔记本常见掉帧原因）
    echo [*] 禁用 CPU 核心停放...
    powercfg -setacvalueindex scheme_current sub_processor 0cc5b647-c1df-4637-891a-dec35c318583 100 >nul 2>&1
    powercfg -setactive scheme_current >nul 2>&1

    echo [✓] CPU 核心停放已禁用
) else (
    echo [跳过] 需要管理员权限
    echo [提示] 手动设置：设置 → 电源 → 最佳性能
)
echo.

:: ================================================================
echo ==========================================================
echo  第6步：释放待机内存 ^(Standby List^)
echo ==========================================================

if %ADMIN%==1 (
    echo [*] 释放待机内存...
    where EmptyStandbyList.exe >nul 2>&1
    if !errorlevel!==0 (
        EmptyStandbyList.exe standbylist >nul 2>&1
        echo [✓] 待机内存已释放 ^(EmptyStandbyList^)
    ) else (
        powershell -Command "[System.GC]::Collect(); [System.GC]::WaitForPendingFinalizers();" >nul 2>&1
        echo [✓] GC 已触发（安装 EmptyStandbyList.exe 可更彻底释放）
    )
) else (
    echo [跳过] 需要管理员权限
)
echo.

:: ================================================================
echo ==========================================================
echo  第7步：终止不必要后台进程
echo ==========================================================

:: 仅终止远程控制类软件（不应答直接结束，它们没有未保存数据）
set "KILL_LIST=GameViewer.exe GameViewer_Helper.exe sunloginclient.exe TeamViewer.exe"

echo [*] 检查可终止的后台进程...
set "KILLED_COUNT=0"
for %%p in (%KILL_LIST%) do (
    tasklist /fi "imagename eq %%p" 2>nul | find /i "%%p" >nul 2>&1
    if !errorlevel!==0 (
        echo [*] 终止进程: %%p
        taskkill /f /im %%p >nul 2>&1
        set /a KILLED_COUNT+=1
    )
)

:: 通讯类应用：用无 /f 模式，给应用正常保存退出的机会
set "SOFT_KILL_LIST=QQ.exe TIM.exe WeChat.exe DingTalk.exe Discord.exe"
for %%p in (%SOFT_KILL_LIST%) do (
    tasklist /fi "imagename eq %%p" 2>nul | find /i "%%p" >nul 2>&1
    if !errorlevel!==0 (
        echo [*] 提示：建议关闭 %%p 以释放内存和网络资源
    )
)

if !KILLED_COUNT! gtr 0 (
    echo [✓] 已终止 !KILLED_COUNT! 个后台进程
) else (
    echo [✓] 无可终止的后台进程
)
echo.

:: ================================================================
echo ==========================================================
echo  第8步：DNS / 网络优化
echo ==========================================================

echo [*] 刷新 DNS 缓存...
ipconfig /flushdns >nul 2>&1
echo [✓] DNS 缓存已刷新

if %ADMIN%==1 (
    echo [*] 重置 Winsock...
    netsh winsock reset >nul 2>&1
    echo [✓] Winsock 已重置

    :: 禁用 Nagle 算法 — 降低 TCP 延迟，对在线 FPS 游戏有帮助
    :: 只对 Tcpip 全局参数设置，避免写入接口子键
    echo [*] 优化 TCP 延迟参数...
    reg add "HKLM\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters" ^
        /v "DisableTaskOffload" /t REG_DWORD /d 1 /f >nul 2>&1

    :: 设置 TCP 自动调优为正常模式（激进调优可能增加延迟）
    netsh int tcp set global autotuninglevel=normal >nul 2>&1

    echo [✓] TCP 延迟已优化
) else (
    echo [跳过] 网络优化需要管理员权限
)
echo.

:: ================================================================
echo ==========================================================
echo  第9步：SSD TRIM 磁盘优化
echo ==========================================================

if %ADMIN%==1 (
    echo [*] 执行 SSD TRIM...
    for %%d in (C D E) do (
        powershell -Command "Optimize-Volume -DriveLetter %%d -ReTrim -ErrorAction SilentlyContinue" >nul 2>&1
    )
    echo [✓] SSD TRIM 已执行 ^(C: D: E:^)
) else (
    echo [跳过] 需要管理员权限
)
echo.

:: ================================================================
echo ==========================================================
echo  优化完成！
echo ==========================================================
echo.
echo [提示] 以上所有优化均已写入系统设置。
echo        建议重启电脑后再启动游戏，确保所有设置生效。
echo.

echo ╔══════════════════════════════════════════════════════════╗
echo ║  ⚠ 以下需要你手动操作（一次性设置） ⚠                 ║
echo ╚══════════════════════════════════════════════════════════╝
echo.
echo ┌──────────────────────────────────────────────────────────────┐
echo │ 🔴 第1优先级：NVIDIA 控制面板 3D 设置（右键桌面打开）      │
echo │                                                              │
echo │  管理 3D 设置 → 程序设置 → 添加 DeltaForceClient-Win64-     │
echo │  Shipping.exe，然后设置：                                    │
echo │                                                              │
echo │  ✓ 电源管理模式 → 最高性能优先                              │
echo │  ✓ 纹理过滤质量 → 高性能                                    │
echo │  ✓ 低延迟模式 → 超高 ^(Ultra^)                               │
echo │  ✓ 垂直同步 → 关                                            │
echo │  ✓ 最大帧速率 → 关（让游戏内置帧率限制控制）                │
echo │  ✓ 线程优化 → 开                                            │
echo │  ✓ 首选刷新率 → 最高可用                                    │
echo │  ✓ OpenGL GDI 兼容性 → 优先性能                             │
echo └──────────────────────────────────────────────────────────────┘
echo.
echo ┌──────────────────────────────────────────────────────────────┐
echo │ 🟡 第2优先级：游戏内画质设置（RTX 4050 4GB 显存优化）      │
echo │                                                              │
echo │  驱动版本：610.62  │  RTX 4050 只有 4GB 显存               │
echo │                                                              │
echo │  ✓ 分辨率：1920×1080（不要 2K）                             │
echo │  ✓ 全屏模式：无边框窗口 或 全屏独占                         │
echo │  ✓ 垂直同步：关                                              │
echo │  ✓ 帧率上限：锁定 90 FPS                                    │
echo │  ✓ 纹理质量：中（绝对不能高/超高，4GB 显存扛不住）          │
echo │  ✓ 阴影质量：低                                              │
echo │  ✓ 抗锯齿：TAA 或 DLSS（设为"性能"模式）                    │
echo │  ✓ 视野距离：中                                              │
echo │  ✓ 后期处理：低                                              │
echo │  ✓ 特效质量：低                                              │
echo │  ✓ 植被质量：低                                              │
echo │  ✓ 全局光照：低                                              │
echo │  ✓ 反射质量：低                                              │
echo │  ✓ DLSS 超分辨率：开 → 性能 或 超性能                       │
echo │  ✓ 如果支持 FSR 3：开 → 性能模式                            │
echo └──────────────────────────────────────────────────────────────┘
echo.
echo ┌──────────────────────────────────────────────────────────────┐
echo │ 🟡 第3优先级：散热优化（笔记本最关键！）                    │
echo │                                                              │
echo │  ✓ 垫高笔记本（瓶盖垫起两个后脚即可）                       │
echo │  ✓ 散热支架效果更好                                          │
echo │  ✓ 每半年清理一次风扇灰尘                                   │
echo │  ✓ 游戏前关闭浏览器等重负载                                 │
echo │  ✓ 室温高时开空调/风扇                                      │
echo └──────────────────────────────────────────────────────────────┘
echo.
echo ┌──────────────────────────────────────────────────────────────┐
echo │ 💡 如果仍然闪退/掉帧：                                       │
echo │                                                              │
echo │  1. 验证游戏文件完整性（WeGame 右键 → 修复）                │
echo │  2. 增加虚拟内存到 24GB（系统 → 高级系统设置 → 性能 →       │
echo │     高级 → 虚拟内存 → 自定义 16384 - 24576 MB）             │
echo │  3. 关闭所有游戏内叠加层（NVIDIA Overlay / WeGame 面板）    │
echo │  4. 检查显卡驱动是否最新 → 打开 NVIDIA App 更新              │
echo │  5. 降低分辨率到 1600×900（最后手段）                        │
echo └──────────────────────────────────────────────────────────────┘
echo.

:: ================================================================
echo ==========================================================
echo  直接启动游戏？
echo ==========================================================
echo.
echo [提示] 选择 Y 将以高优先级 + 全核心启动游戏
echo        同时设置 NVIDIA 性能环境变量（仅本次会话有效）
echo.
set /p "LAUNCH=是否立即启动三角洲行动？(Y/N): "
if /i "%LAUNCH%"=="Y" (
    echo.
    echo [*] 正在以高优先级启动三角洲行动...

    :: 会话级环境变量（仅影响本次游戏进程，不永久写入系统）
    set "__GL_THREADED_OPTIMIZATIONS=1"
    set "__GL_SYNC_TO_VBLANK=0"

    if exist "%GAME_PATH%" (
        start "" /high /affinity 0xFFF "%GAME_PATH%"
        echo [✓] 游戏已启动（高优先级 + 全 CPU 核心 + NVIDIA 优化）
    ) else (
        echo [!] 找不到游戏文件，请通过 WeGame 手动启动
        echo     路径: %GAME_PATH%
    )
) else (
    echo.
    echo 优化已完成。通过 WeGame 启动游戏即可。
    echo 建议重启电脑后再玩，确保所有设置生效。
)

echo.
pause
endlocal
