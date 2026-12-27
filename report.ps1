param([string]$Folder, [switch]$AllSessions)
$ErrorActionPreference = 'Stop'
if ($Folder) {
    $folders = @(Get-Item -LiteralPath $Folder)
} else {
    $base = Join-Path ([Environment]::GetFolderPath('MyDocuments')) '坦克世界战绩'
    $folders = @(Get-ChildItem -LiteralPath $base -Directory | ForEach-Object {
        $dir = Join-Path $_.FullName 'consumables\logs'
        if (Test-Path -LiteralPath $dir) { Get-Item -LiteralPath $dir }
    })
}
if (!$folders.Count) { Write-Output '暂未找到给养日志。' }
foreach ($dir in $folders) {
    $groups = Get-ChildItem -LiteralPath $dir.FullName -Filter '*.jsonl' -File |
        Group-Object { $_.BaseName -replace '-\d{6,}$','' } | Sort-Object Name -Descending
    if (!$AllSessions) { $groups = $groups | Select-Object -First 1 }
    foreach ($group in $groups) {
        $events = @(foreach ($file in $group.Group | Sort-Object Name) {
            Get-Content -LiteralPath $file.FullName -Encoding UTF8 | ForEach-Object {
                try { ConvertFrom-Json -InputObject $_ -ErrorAction Stop }
                catch { Write-Warning "无法解析 $($file.Name) 中的一条记录" }
            }
        })
        $samples = @($events | Where-Object event -eq 'snapshot')
        $lost = ($events | Measure-Object -Property dropped -Sum).Sum
        Write-Output "会话 $($group.Name)  事件 $($events.Count)  快照 $($samples.Count)  队列丢弃 $lost"
        foreach ($row in $events) {
            $label = "$([datetimeoffset]::FromUnixTimeMilliseconds([long]($row.ts*1000)).LocalDateTime.ToString('HH:mm:ss.fff')) #$($row.seq) $($row.event)"
            switch -Regex ($row.event) {
                '^(layout|directive|ammo|cycle|update|panel\.close)\.' { Write-Output "$label $($row | ConvertTo-Json -Compress -Depth 8)" }
                '^share\.ready$' { Write-Output "$label $($row.action) 离线=$($row.offline) 草稿=$($row.draft) 规则=$($row.rule_count) 复制=$($row.copied) 耗时=$($row.ms)ms" }
                '^panel\.entry$' { Write-Output "$label $($row.stage) $($row.detail)" }
                '^garage\.random$' { Write-Output "$label 普通车库已加载" }
                '^roster\.ready$' { Write-Output "$label 车辆=$($row.count)" }
                '^rule\.skip$' { Write-Output "$label $($row.cause) 已加载=$($row.loaded) 忙=$($row.pending) 车辆就绪=$($row.vehicle_ready)" }
                '^rule\.(plan|preview)$' { Write-Output "$label $($row.cause) 自动=$($row.auto) 版本=$($row.revision) $($row.plan.info.title) 当前=$($row.plan.before) 目标=$($row.plan.target) 来源=$($row.plan.sources) $($row.plan.reason)" }
                '^purchase\.|^notice\.adjusted$' { Write-Output "$label 流水=$($row.seq_id) 报价=$($row.cost) 预计=$($row.estimated) 实付=$($row.paid) $($row.reason)" }
                '^equip\.' { Write-Output "$label 流水=$($row.seq_id) 手动=$($row.manual) 模式=$($row.mode) 已确认=$($row.approved) 金额=$($row.cost) 提交=$($row.payload) 返回=$($row.code) 回读=$($row.actual) 其他配置一致=$($row.stable) $($row.result) $($row.reason)" }
                '^panel\.ui_error$' { Write-Output "$label $($row.stage) $($row.detail)" }
                '^panel\.handshake$|^panel\.open_timeout$' { Write-Output "$label 已连接=$($row.connected)" }
                '^panel\.sync$' { Write-Output "$label 状态=$($row.status) 版本=$($row.revision) 序号=$($row.serial)" }
                '^config\.' { Write-Output "$label $($row.action) 任务=$($row.op) $($row.transfer) 版本=$($row.revision) 耗时=$($row.ms)ms 规则=$($row.rule_count) 自动=$($row.auto) 购买=$($row.purchase) $($row.slots)" }
                '^option$' { Write-Output "$label $($row.source) -> $($row.option)" }
                '^panel.registered$' { Write-Output "$label 给养界面模块已注册" }
                '^panel.command$' { Write-Output "$label 操作=$($row.action) 来源=$($row.origin) 选择=$($row.slots) 有效=$($row.valid)" }
                '^snapshot$' {
                    $slots = foreach ($item in $row.vehicle.consumables.installed) {
                        if ($null -eq $item) { '空' }
                        elseif ($item.userName -is [string]) { "$($item.userName) ×$($item.inventoryCount)" }
                        else { '待核实' }
                    }
                    Write-Output "$label $($row.vehicle.name)  $($slots -join ' / ')  $($row.ms) ms"
                }
                '^catalog.end$' { Write-Output "$label 目录条目=$($row.count)" }
                '^capabilities$' { Write-Output "$label equipEquipments=$($row.equipEquipments) setAndFillLayouts=$($row.setAndFillLayouts)" }
                '\.error$' { Write-Output "$label $($row.error) $($row.signal) $($row.frames)" }
            }
        }
    }
}
